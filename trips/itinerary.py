"""
Editing a trip's itinerary: change an item, remove it, mark the trip completed, leave a trip, redo a day,
export a calendar file, plus the helpers the trip page uses to lay out its days.

Only the owner and co-owners may change anything (Trip.can_plan). Everyone else gets a 404, the same answer
as for a trip that does not exist. Every change is a POST with a CSRF token, then a redirect back to the page.
"""

import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus, urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import F
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import swap
from .ai import guardrails, itinerary as ai_plan, model, pick_notes, retrieval, telemetry
from .models import ItineraryItem, JoinRequest, Traveler, Trip

TABS = [("overview", "Overview"), ("days", "Days"), ("places", "Places"), ("packing", "Packing"),
        ("budget", "Budget"), ("ask", "Ask"), ("people", "People")]
MAPS_STOPS = 3   # a phone browser may only accept a few stops in one Maps link, so a day is cut to three


# ---------------------------------------------------------------------------
# Helpers for laying out the trip page
# ---------------------------------------------------------------------------
def slot_label(start_time):
    """Morning, Afternoon or Evening for a time. An item with no time yet says so instead of hiding."""
    if start_time is None:
        return "Any time"
    if start_time.hour < 12:
        return "Morning"
    return "Afternoon" if start_time.hour < 17 else "Evening"


def day_count(trip):
    """Days on the trip: the departure day plus one more for every night."""
    return trip.duration_nights + 1


def stop_for_day(stops, day):
    """The city stop a trip day belongs to (stops in route order; days past the last stop stay with it)."""
    last_day = 0
    for stop in stops:
        last_day += max(stop.nights, 1)
        if day <= last_day:
            return stop
    return stops[-1] if stops else None


def book_link(trip, item):
    """
    (label, url) of a search the member can open to book this item elsewhere, or None.

    These are plain search pages on Google Flights and Booking.com for the city and date. TakeOff takes no
    payment and does not know a price or a flight number.
    """
    city = item.stop.destination.name
    day = trip.start_date + timedelta(days=item.day_number - 1)
    if item.category == ItineraryItem.TRANSPORT:
        query = urlencode({"q": f"Flights to {city} on {day.isoformat()}"})
        return "Search flights", f"https://www.google.com/travel/flights?{query}"
    if item.category == ItineraryItem.HOTEL:
        query = urlencode({"ss": city, "checkin": day.isoformat(), "checkout": (day + timedelta(days=1)).isoformat()})
        return "Search stays", f"https://www.booking.com/searchresults.html?{query}"
    return None


def maps_url(items):
    """A Google Maps directions link through the first three places of a day, searched by name. Empty if none."""
    places = [quote_plus(f"{item.title} {item.stop.destination.name}") for item in items[:MAPS_STOPS]]
    return "https://www.google.com/maps/dir/" + "/".join(places) if places else ""


def trip_days(trip, stops, items):
    """
    Every day of the trip for the Days tab, in order: a dict per day with its date, city, its items in time
    order (each carrying `slot`, `book` and `edit_form` values for the template) and a Maps link.
    """
    by_day, guides = {}, {}
    titles = [item.title for item in items]
    told = set()   # cities already explained: "nothing to swap in" is said once, not under every item
    for item in items:
        item.day_date = trip.start_date + timedelta(days=item.day_number - 1)
        item.can_swap = item.ai_planned and item.booking_status == ItineraryItem.NOT_BOOKED
        item.alternatives = swap.alternatives(item, titles) if item.can_swap else []
        item.no_swap_note = item.can_swap and not item.alternatives and item.stop_id not in told
        if item.no_swap_note:
            told.add(item.stop_id)
        item.why = item.watch_out = ""
        if item.ai_planned:   # only drafted picks are explained; what a member added is their own choice
            city = item.stop.destination
            if city.pk not in guides:
                guides[city.pk] = pick_notes.city_sentences(city.name, city.country)
            item.why, item.watch_out = pick_notes.pick_notes(
                item.title, city.name, city.country, trip.start_date + timedelta(days=item.day_number - 1), guides[city.pk])
        item.slot = slot_label(item.start_time)
        item.book = book_link(trip, item)
        by_day.setdefault(item.day_number, []).append(item)
    days = []
    for number in range(1, max(day_count(trip), max(by_day, default=0)) + 1):
        stop = stop_for_day(stops, number)
        day_items = by_day.get(number, [])
        days.append({
            "number": number,
            "date": trip.start_date + timedelta(days=number - 1),
            "city": stop.destination.name if stop else "",
            "items": day_items,
            "maps_url": maps_url(day_items),
            "cost": sum(item.estimated_cost_usd for item in day_items),
        })
    return days


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------
def planning_trip(request, pk):
    """The trip, if the signed-in member owns or co-owns it; anyone else gets a 404."""
    trip = get_object_or_404(Trip, pk=pk)
    if not trip.can_plan(Traveler.for_user(request.user)):
        raise Http404
    return trip


def back_to_days(trip, item_id=None):
    """Redirect to the Days tab (on the item that was just changed, when there is one)."""
    anchor = f"#item-{item_id}" if item_id else ""
    return redirect(f"{trip.get_absolute_url()}?tab=days{anchor}")


# ---------------------------------------------------------------------------
# Change one item
# ---------------------------------------------------------------------------
class ItemEditForm(forms.Form):
    booking_status = forms.ChoiceField(choices=ItineraryItem.BOOKING_STATUS_CHOICES)
    day_number = forms.IntegerField(min_value=1)
    start_time = forms.TimeField(required=False)
    notes = forms.CharField(required=False, max_length=200)

    def __init__(self, *args, trip, **kwargs):
        super().__init__(*args, **kwargs)
        self.trip = trip

    def clean_day_number(self):
        day = self.cleaned_data["day_number"]
        if day > day_count(self.trip):
            raise forms.ValidationError("That day is outside the trip.")
        return day


@login_required
@require_POST
def item_edit(request, pk, item_id):
    """Save a new booking status, day, time and note for one item."""
    trip = planning_trip(request, pk)
    item = get_object_or_404(ItineraryItem.objects.select_related("stop__destination"), pk=item_id, stop__trip=trip)
    form = ItemEditForm(request.POST, trip=trip)
    if not form.is_valid():
        messages.error(request, "Could not save: " + "; ".join(e for errs in form.errors.values() for e in errs))
        return back_to_days(trip, item.pk)
    data = form.cleaned_data
    if data["day_number"] != item.day_number:
        # A different day can belong to a different city, so the item moves to that day's stop too.
        item.stop = stop_for_day(list(trip.stops.select_related("destination")), data["day_number"]) or item.stop
    item.booking_status = data["booking_status"]
    item.day_number = data["day_number"]
    item.start_time = data["start_time"]
    item.notes = data["notes"].strip()
    try:
        with transaction.atomic():
            item.save()
    except IntegrityError:
        messages.error(request, f"Day {data['day_number']} already has an item called \"{item.title}\".")
        return back_to_days(trip, item.pk)
    messages.success(request, f"Saved \"{item.title}\".")
    return back_to_days(trip, item.pk)


@login_required
@require_POST
def item_remove(request, pk, item_id):
    """Remove one item from the itinerary."""
    trip = planning_trip(request, pk)
    item = get_object_or_404(ItineraryItem, pk=item_id, stop__trip=trip)
    title = item.title
    item.delete()
    messages.success(request, f"Removed \"{title}\".")
    return back_to_days(trip)


@login_required
@require_POST
def item_swap(request, pk, item_id):
    """Replace a drafted, unbooked pick with another place from the city's list. Day, time and cost stay."""
    trip = planning_trip(request, pk)
    item = get_object_or_404(ItineraryItem.objects.select_related("stop__destination"), pk=item_id, stop__trip=trip,
                             ai_planned=True, booking_status=ItineraryItem.NOT_BOOKED)
    city = item.stop.destination
    used = list(ItineraryItem.objects.filter(stop__trip=trip).values_list("title", flat=True))
    choice = request.POST.get("choice", "")
    if choice not in swap.unused_titles(city.name, city.country, used):   # only real places from the list
        messages.error(request, "That place is no longer available. Pick one of the choices shown.")
    else:
        item.title = choice
        item.save(update_fields=["title"])
        messages.success(request, f"Swapped to \"{choice}\".")
    return back_to_days(trip, item.pk)


# ---------------------------------------------------------------------------
# The trip itself
# ---------------------------------------------------------------------------
@login_required
@require_POST
def trip_complete(request, pk):
    """Mark the trip as completed."""
    trip = planning_trip(request, pk)
    trip.status = Trip.COMPLETED
    trip.save(update_fields=["status"])
    messages.success(request, "Marked as completed.")
    return redirect(trip.get_absolute_url())


@login_required
@require_POST
def trip_leave(request, pk):
    """A co-owner leaves the trip. Their seat opens up again. The owner cannot leave their own trip."""
    me = Traveler.for_user(request.user)
    with transaction.atomic():
        trip = get_object_or_404(Trip.objects.select_for_update(), pk=pk)
        join = JoinRequest.objects.filter(trip=trip, requester=me, status=JoinRequest.ACCEPTED).first()
        if join is None:
            raise Http404
        join.delete()
        trip.seats_open += 1
        trip.save(update_fields=["seats_open"])
    messages.success(request, "You left the trip. Your seat is open again.")
    return redirect("trips:trip-list")


# ---------------------------------------------------------------------------
# Reorder the cities
# ---------------------------------------------------------------------------
PARKED = 1000   # added to day numbers while they move, so two items never collide half way


def first_days(stops):
    """{stop pk: the trip day that stop begins on}, for stops in route order."""
    starts, day = {}, 1
    for stop in stops:
        starts[stop.pk] = day
        day += max(stop.nights, 1)
    return starts


def swap_stops(trip, stops, index, other):
    """Swap two neighbouring stops and move every item to the same place within its city's new dates."""
    before = first_days(stops)
    a, b = stops[index], stops[other]
    stops[index], stops[other] = b, a
    after = first_days(stops)
    a_position, b_position = a.position, b.position
    # Positions are unique per trip, so one stop waits in an unused position during the swap.
    for stop, position in ((a, max(s.position for s in stops) + 1), (b, a_position), (a, b_position)):
        stop.position = position
        stop.save(update_fields=["position"])

    items = list(ItineraryItem.objects.filter(stop__trip=trip))
    ItineraryItem.objects.filter(stop__trip=trip).update(day_number=F("day_number") + PARKED)
    by_pk = {stop.pk: stop for stop in stops}
    for item in items:
        stop = by_pk[item.stop_id]
        longest = max(stop.nights, 1) - 1
        if stop is stops[-1]:   # the departure day belongs to whichever city is last
            longest = max(longest, day_count(trip) - after[stop.pk])
        offset = min(max(item.day_number - before[stop.pk], 0), longest)
        ItineraryItem.objects.filter(pk=item.pk).update(day_number=after[stop.pk] + offset)


@login_required
@require_POST
def stop_move(request, pk, stop_id):
    """Move one city a place earlier or later in the route."""
    trip = planning_trip(request, pk)
    stops = list(trip.stops.select_related("destination"))
    index = next((i for i, stop in enumerate(stops) if stop.pk == stop_id), None)
    if index is None:
        raise Http404
    other = index + {"up": -1, "down": 1}.get(request.POST.get("direction"), 0)
    if other != index and 0 <= other < len(stops):
        name = stops[index].destination.name
        try:
            with transaction.atomic():
                swap_stops(trip, stops, index, other)
        except IntegrityError:
            messages.error(request, "Could not reorder: two items with the same name would land on one day. Remove one first.")
        else:
            messages.success(request, f"Moved {name}. Its planned items moved with it.")
    return redirect(f"{trip.get_absolute_url()}?tab=overview")


# ---------------------------------------------------------------------------
# Redo one day
# ---------------------------------------------------------------------------
@login_required
@require_POST
def day_redo(request, pk, day):
    """
    Draft one day again and replace that day's draft items with it.

    Only items the day-by-day draft created (ai_planned) and nobody has booked are replaced: anything the
    member added or booked stays. The new draft is made first, so a failed attempt changes nothing.
    """
    trip = planning_trip(request, pk)
    stops = list(trip.stops.select_related("destination"))
    stop = stop_for_day(stops, day)
    if stop is None or not 1 <= day <= day_count(trip):
        raise Http404
    try:
        interests = guardrails.check_interests(request.POST.get("interests", ""))
    except guardrails.InvalidRequest as exc:
        messages.error(request, str(exc))
        return back_to_days(trip)
    if not guardrails.allow_request(request.user.pk, settings.AI_DRAFTS_PER_HOUR):
        telemetry.record(request, "day_plan", status="rate_limited", trip=trip)
        messages.error(request, "You have reached the hourly limit for drafts. Please try again later.")
        return back_to_days(trip)
    try:
        with telemetry.track(request, "day_plan", text=interests, trip=trip) as call:
            try:
                plan = ai_plan.draft_city(stop.destination.name, 1, ai_plan.interests_text(interests, False),
                                          ai_plan.budget_band(trip),
                                          notes=retrieval.guide_notes(stop.destination.name, stop.destination.country))
            except model.ModelUnavailable:
                call.status = "unavailable"
                raise
    except model.ModelUnavailable as exc:
        messages.error(request, str(exc))
        return back_to_days(trip)
    except ai_plan.DraftFailed:
        messages.error(request, "The assistant could not redraft that day this time. The day is unchanged.")
        return back_to_days(trip)
    kept = ItineraryItem.objects.filter(stop__trip=trip).exclude(day_number=day).values_list("title", flat=True)
    swap.keep_to_guide(plan, stop.destination, list(kept))
    with transaction.atomic():
        ItineraryItem.objects.filter(stop__trip=trip, day_number=day, ai_planned=True,
                                     booking_status=ItineraryItem.NOT_BOOKED).delete()
        ai_plan.save_drafts([ai_plan.StopDraft(stop=stop, first_day=day, days=plan)])
    messages.success(request, f"Day {day} was drafted again.")
    return back_to_days(trip)


# ---------------------------------------------------------------------------
# Read-only share link
# ---------------------------------------------------------------------------
@login_required
@require_POST
def trip_share(request, pk):
    """The owner creates the share link, or switches it off (a new one afterwards is a different address)."""
    trip = get_object_or_404(Trip, pk=pk, owner=Traveler.for_user(request.user))
    if request.POST.get("action") == "stop":
        trip.share_token = ""
        messages.success(request, "Sharing stopped. The old link no longer works.")
    elif not trip.share_token:
        trip.share_token = secrets.token_urlsafe(24)   # long and random, so it cannot be guessed
        messages.success(request, "Share link created.")
    trip.save(update_fields=["share_token"])
    return redirect(f"{trip.get_absolute_url()}?tab=overview")


def shared_trip(request, token):
    """The route and day plan for anyone holding the link. No names, notes, bookings or budget."""
    trip = get_object_or_404(Trip.objects.exclude(share_token=""), share_token=token)
    stops = list(trip.stops.select_related("destination"))
    items = list(ItineraryItem.objects.filter(stop__trip=trip).select_related("stop__destination")
                 .order_by("day_number", "start_time", "item_id"))
    return render(request, "trips/shared_trip.html",
                  {"trip": trip, "stops": stops, "days": trip_days(trip, stops, items)})


# ---------------------------------------------------------------------------
# Calendar export
# ---------------------------------------------------------------------------
def ics_text(value):
    """Escape text for an .ics field (backslash, semicolon, comma and line breaks)."""
    return str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def ics_fold(line):
    """Lines in an .ics file are at most 75 characters; a longer one continues on the next line after a space."""
    parts = [line[:75]] + [" " + line[i:i + 74] for i in range(75, len(line), 74)]
    return "\r\n".join(parts)


def calendar_text(trip, items):
    """The itinerary as the text of an .ics calendar file, written by hand (no library)."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//TakeOff//Itinerary//EN", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{ics_text(trip.title)}"]
    for item in items:
        day = trip.start_date + timedelta(days=item.day_number - 1)
        lines += ["BEGIN:VEVENT", f"UID:item-{item.pk}@takeoff", f"DTSTAMP:{stamp}"]
        if item.start_time:
            # No time zone on purpose: the event shows at that clock time wherever the traveler is.
            start = datetime.combine(day, item.start_time)
            lines += [f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{start + timedelta(hours=1):%Y%m%dT%H%M%S}"]
        else:
            lines += [f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}"]
        lines.append(f"SUMMARY:{ics_text(item.title)}")
        lines.append(f"LOCATION:{ics_text(item.stop.destination.name)}")
        description = f"{item.get_booking_status_display()}. {item.notes}".strip()
        lines.append(f"DESCRIPTION:{ics_text(description)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "".join(ics_fold(line) + "\r\n" for line in lines)


@login_required
def trip_calendar(request, pk):
    """Download the trip's itinerary as an .ics file (anyone who can open the trip can)."""
    from .views import visible_trips   # imported here because views.py imports this module
    trip = get_object_or_404(visible_trips(request.user), pk=pk)
    items = ItineraryItem.objects.filter(stop__trip=trip).select_related("stop__destination")
    response = HttpResponse(calendar_text(trip, items), content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="takeoff-trip-{trip.pk}.ics"'
    return response
