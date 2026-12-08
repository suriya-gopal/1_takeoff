"""Pages for the AI helpers. Only the trip's owner can use them."""

from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404, redirect, render
from django.conf import settings

from ..models import ItineraryItem, PackingTick, Traveler, Trip
from ..views import visible_trips
from . import answer_cache, ask, guardrails, itinerary, model, pick_notes, remote, retrieval, suggestions, telemetry, verify

SESSION_KEY = "day_draft_{}"
SLOT_LABELS = {"morning": "Morning", "afternoon": "Afternoon", "evening": "Evening"}


class DayPlanForm(forms.Form):
    interests = forms.CharField(
        required=False, max_length=guardrails.MAX_INTERESTS_LENGTH * 2,
        label="What are you into?",
        widget=forms.TextInput(attrs={"placeholder": "e.g. food, architecture, easy hikes"}),
    )
    with_kids = forms.BooleanField(required=False, label="Traveling with kids")

    def clean_interests(self):
        try:
            return guardrails.check_interests(self.cleaned_data["interests"])
        except guardrails.InvalidRequest as exc:
            raise forms.ValidationError(str(exc))


def owned_trip(request, pk):
    """The trip, if the signed-in member owns or co-owns it (accepted companion); anyone else gets a 404."""
    trip = get_object_or_404(Trip, pk=pk)
    if not trip.can_plan(Traveler.for_user(request.user)):
        raise Http404
    return trip


def days_for_display(drafts):
    """Shape drafts for the template: one block per stop, one row per day, each slot with its notes."""
    def slots(draft, i, day):
        city = draft.stop.destination
        date = draft.stop.trip.start_date + timedelta(days=draft.first_day + i - 1)
        return [(SLOT_LABELS[s], day[s], draft.notes.get((i, s), ""),
                 *pick_notes.pick_notes(day[s], city.name, city.country, date)) for s in guardrails.SLOTS]

    return [
        {
            "city": d.stop.destination.name,
            "days": [
                {
                    "number": d.first_day + i,
                    "slots": slots(d, i, day),
                }
                for i, day in enumerate(d.days)
            ],
        }
        for d in drafts
    ]


@login_required
def day_plan(request, pk):
    """Ask for a day-by-day draft of the trip, review it, and save it as itinerary items."""
    trip = owned_trip(request, pk)
    key = SESSION_KEY.format(trip.pk)
    form = DayPlanForm(request.POST or None) if request.POST.get("action") == "draft" else DayPlanForm()
    error, status = "", 200

    if request.method == "POST" and request.POST.get("action") == "save":
        drafts = itinerary.from_session(trip, request.session.get(key))
        if drafts:
            itinerary.save_drafts(drafts)
            request.session.pop(key, None)
            messages.success(request, "Days saved to your trip.")
            return redirect(trip.get_absolute_url() + "?tab=days#days")
        error, status = "That draft has expired. Please create a new one.", 400

    elif request.method == "POST" and form.is_valid():
        if not guardrails.allow_request(request.user.pk, settings.AI_DRAFTS_PER_HOUR):
            telemetry.record(request, "day_plan", status="rate_limited", trip=trip)
            error, status = "You have reached the hourly limit for drafts. Please try again later.", 429
        else:
            try:
                with model.slot(), telemetry.track(request, "day_plan", text=form.cleaned_data["interests"],
                                                   trip=trip) as call:
                    try:
                        drafts = itinerary.draft_trip(
                            trip, form.cleaned_data["interests"], form.cleaned_data["with_kids"],
                        )
                    except model.ModelUnavailable:
                        call.status = "unavailable"
                        raise
                drafts, place_check = refine_drafts(request, drafts, trip)
                request.session[key] = itinerary.to_session(drafts)
                request.session[key + "_check"] = place_check
            except (model.ModelUnavailable, model.ModelBusy) as exc:
                error, status = str(exc), 503
            except itinerary.DraftFailed:
                error, status = "The assistant could not put a plan together this time. Please try again.", 502

    elif request.method == "POST":
        status = 400

    drafts = itinerary.from_session(trip, request.session.get(key))
    return render(
        request,
        "trips/day_plan.html",
        {
            "trip": trip, "form": form, "plan": days_for_display(drafts), "error": error,
            "drafted": sum(len(d.days) for d in drafts), "nights": sum(max(s.nights, 1) for s in trip.stops.all()),
            "place_check": request.session.get(key + "_check", "") if drafts else "",
        },
        status=status,
    )


def refine_drafts(request, drafts, trip=None):
    """
    Have the hosted assistant check the places in a fresh draft, when it is set up.

    Returns (drafts, outcome) where outcome is "checked", "unchecked" (the check could not run) or "" (no
    hosted assistant on this server).
    """
    if not remote.configured():
        return drafts, ""
    if not guardrails.allow_request(request.user.pk, settings.AI_API_REQUESTS_PER_HOUR, scope="api"):
        telemetry.record(request, "place_check", status="rate_limited", runtime="hosted", trip=trip)
        return drafts, "unchecked"
    with telemetry.track(request, "place_check", runtime="hosted", trip=trip) as call:
        checked = verify.verify_drafts(drafts)
        call.status = "ok" if checked else "failed"
    return drafts, "checked" if checked else "unchecked"


SUGGESTION_KEY = "place_suggestions_{}"
RATE_LIMITED_MESSAGE = "The assistant is busy right now. Please try again in a minute."   # the provider's own 429


class SuggestionForm(forms.Form):
    stop = forms.IntegerField(widget=forms.HiddenInput)
    category = forms.ChoiceField(choices=list(suggestions.CATEGORIES.items()))
    interests = forms.CharField(required=False, max_length=guardrails.MAX_INTERESTS_LENGTH * 2, label="What are you into?")

    def clean_interests(self):
        try:
            return guardrails.check_interests(self.cleaned_data["interests"])
        except guardrails.InvalidRequest as exc:
            raise forms.ValidationError(str(exc))


@login_required
def place_suggestions(request, pk):
    """Browse suggested places and things to do for one city of the trip and add the ones you like."""
    trip = owned_trip(request, pk)
    stops = list(trip.stops.select_related("destination"))
    key = SUGGESTION_KEY.format(trip.pk)
    saved = request.session.get(key) or {}
    stop = next((s for s in stops if s.pk == saved.get("stop_id")), stops[0] if stops else None)
    category = saved.get("category") if saved.get("category") in suggestions.CATEGORIES else "activity"
    error, notice, status = "", "", 200

    if not remote.configured():
        error, status = "Place suggestions are not set up on this server.", 503
    elif request.method == "POST" and request.POST.get("action") == "add":
        places = saved.get("places") or []
        index = request.POST.get("index", "")
        if stop is None or not index.isdigit() or int(index) >= len(places):
            error, status = "That suggestion is no longer available.", 400
        else:
            _, created = suggestions.add_place(stop, category, places[int(index)])
            notice = "Added to your itinerary." if created else "Already in your itinerary."
    elif request.method == "POST":
        form = SuggestionForm(request.POST)
        chosen = next((s for s in stops if form.is_valid() and s.pk == form.cleaned_data["stop"]), None)
        if not form.is_valid() or chosen is None:
            error, status = "; ".join(e for errs in form.errors.values() for e in errs) or "Choose a city.", 400
        elif (suggestions.cached_places(chosen, form.cleaned_data["category"], form.cleaned_data["interests"], trip) is None
              and not guardrails.allow_request(request.user.pk, settings.AI_API_REQUESTS_PER_HOUR, scope="api")):
            # Only a real call to the hosted service counts against the limit; a saved answer is free.
            telemetry.record(request, "places", status="rate_limited", runtime="hosted", trip=trip)
            error, status = "You have reached the hourly limit. Please try again later.", 429
        else:
            stop, category = chosen, form.cleaned_data["category"]
            try:
                with telemetry.track(request, "places", runtime="hosted", text=form.cleaned_data["interests"],
                                     trip=trip) as call:
                    call.city = stop.destination.name
                    places = suggestions.suggest_places(stop, category, form.cleaned_data["interests"], trip)
                request.session[key] = {"stop_id": stop.pk, "category": category, "places": places}
                saved = request.session[key]
            except remote.RateLimited:
                error, status = RATE_LIMITED_MESSAGE, 429
            except remote.ApiFailed:
                error, status = "The assistant could not come up with suggestions this time. Please try again.", 502

    places = saved.get("places") or []
    # Suggestions already on the itinerary are not offered again, so "+ Add" makes a card disappear.
    added = set(
        ItineraryItem.objects.filter(stop=stop, category=category).values_list("title", flat=True)
    ) if stop is not None else set()
    shown = [
        (i, p) for i, p in enumerate(places)
        if p["name"][: guardrails.MAX_ITEM_LENGTH] not in added
        and (request.GET.get("free") != "1" or p["free"]) and (request.GET.get("gems") != "1" or p["hidden_gem"])
    ] if stop is not None and saved.get("stop_id") == stop.pk else []
    return render(request, "trips/place_suggestions.html", {
        "trip": trip, "stops": stops, "stop": stop, "category": category, "categories": suggestions.CATEGORIES,
        "shown": shown, "error": error, "notice": notice, "form": SuggestionForm(),
        "only_free": request.GET.get("free") == "1", "only_gems": request.GET.get("gems") == "1",
    }, status=status)


@login_required
def packing_list(request, pk):
    """A suggested packing checklist for a trip the member can see."""
    trip = get_object_or_404(visible_trips(request.user), pk=pk)
    items, error, status = [], "", 200
    if not remote.configured():
        error, status = "The packing list is not set up on this server.", 503
    elif (suggestions.cached_packing(trip) is None
          and not guardrails.allow_request(request.user.pk, settings.AI_API_REQUESTS_PER_HOUR, scope="api")):
        # Only a real call to the hosted service counts against the limit; a saved list is free.
        telemetry.record(request, "packing", status="rate_limited", runtime="hosted", trip=trip)
        error, status = "You have reached the hourly limit. Please try again later.", 429
    else:
        try:
            with telemetry.track(request, "packing", runtime="hosted", trip=trip):
                items = suggestions.packing_list(trip)
        except remote.RateLimited:
            error, status = RATE_LIMITED_MESSAGE, 429
        except remote.ApiFailed:
            error, status = "The assistant could not put a list together this time. Please try again.", 502
    ticked = set(PackingTick.objects.filter(trip=trip, traveler=Traveler.for_user(request.user))
                 .values_list("item", flat=True))
    items = [dict(entry, ticked=entry["item"][:PACKING_ITEM_LENGTH] in ticked) for entry in items]
    return render(request, "trips/packing_list.html", {"trip": trip, "items": items, "error": error}, status=status)


PACKING_ITEM_LENGTH = 120   # PackingTick.item


@login_required
@require_POST
def packing_tick(request, pk):
    """Save one tick or untick on the packing list (called by the checkboxes as they change)."""
    trip = get_object_or_404(visible_trips(request.user), pk=pk)
    item = guardrails.clean_text(request.POST.get("item", ""), PACKING_ITEM_LENGTH)
    if not item:
        return JsonResponse({"ok": False, "error": "No item given."}, status=400)
    traveler = Traveler.for_user(request.user)
    if request.POST.get("checked") == "1":
        PackingTick.objects.get_or_create(trip=trip, traveler=traveler, item=item)
    else:
        PackingTick.objects.filter(trip=trip, traveler=traveler, item=item).delete()
    return JsonResponse({"ok": True, "item": item, "checked": request.POST.get("checked") == "1"})


class AskForm(forms.Form):
    question = forms.CharField(
        max_length=ask.MAX_QUESTION_LENGTH * 2, label="Your question",
        widget=forms.Textarea(attrs={"rows": 2, "data-grow": True}),
    )

    def clean_question(self):
        try:
            return ask.check_question(self.cleaned_data["question"])
        except guardrails.InvalidRequest as exc:
            raise forms.ValidationError(str(exc))


ASK_MESSAGES = {
    "no_guides": "We do not have travel guides for the cities on this trip yet.",
    "no_match": "The guides for this trip's cities do not cover that question. Try asking about getting around, "
                "sights, food, seasons or costs.",
    "not_covered": "Our guides do not answer that, so we will not guess. Check an official source.",
    "sources_only": "The assistant could not write an answer this time, so here are the guide passages that match "
                    "your question.",
}


def ask_message(result):
    """The line shown above a result. A dropped reply keeps its passages, so say they are there to read."""
    if not result:
        return ""
    if result["status"] == "not_covered" and result["sources"]:
        return "We could not write an answer our guides fully back up, so read the guide passages below."
    return ASK_MESSAGES.get(result["status"], "")


@login_required
def ask_trip(request, pk):
    """Ask a question about the cities on a trip; answered from TakeOff's destination guides."""
    trip = get_object_or_404(visible_trips(request.user), pk=pk)
    form = AskForm(request.POST or None)
    result, error, status = None, "", 200
    first = trip.stops.select_related("destination").first()
    if first:   # the example in the empty box is about this trip, not some other city
        form.fields["question"].widget.attrs["placeholder"] = f"e.g. How do I get from the airport into {first.destination.name}?"

    if request.method == "POST" and not form.is_valid():
        status = 400
        telemetry.record(request, "ask", status="refused", trip=trip, input_chars=len(request.POST.get("question", "")))
    elif request.method == "POST":
        question = form.cleaned_data["question"]
        cities = ask.trip_cities(trip)
        saved = answer_cache.get(cities, question)
        if saved:   # no model runs, so it is not counted against the hourly limit
            result = saved
            with telemetry.track(request, "ask", text=question, trip=trip) as call:
                call.from_ask(result)
        elif not guardrails.allow_request(request.user.pk, settings.AI_ASK_PER_HOUR, scope="ask"):
            telemetry.record(request, "ask", status="rate_limited", trip=trip, text=question)
            error, status = "You have reached the hourly limit for questions. Please try again later.", 429
        else:
            try:
                with model.slot(), telemetry.track(request, "ask", text=question, trip=trip) as call:
                    try:
                        result = ask.answer_question(trip, question)
                        call.from_ask(result)
                        answer_cache.put(cities, question, result)
                    except retrieval.SearchUnavailable as exc:
                        error, status = str(exc), 503
                        call.status = "unavailable"
            except model.ModelBusy as exc:
                error, status = str(exc), 503

    return render(request, "trips/ask_trip.html", {
        "trip": trip, "form": form, "result": result, "error": error,
        "message": ask_message(result),
        "cities": ask.trip_cities(trip),
        "gemini_fallback": settings.AI_ASK_GEMINI_FALLBACK,
    }, status=status)
