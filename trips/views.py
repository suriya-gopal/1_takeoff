"""Page views, the community hub, search, the plan-a-trip form and the JSON API for the trips app."""

import json
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO

import matplotlib
matplotlib.use("Agg")  # draw to memory only; a server has no display
import matplotlib.pyplot as plt
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template import loader
from django.urls import reverse
from django.utils.dateparse import parse_date
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, ListView
from matplotlib.ticker import MaxNLocator

from . import discover
from .access import api_login_required
from .forms import DUPLICATE_TRIP, JoinRequestForm, TripForm
from .itinerary import TABS, trip_days
from .models import Block, Destination, ItineraryItem, JoinRequest, Traveler, Trip, TripLike, TripRating
from .paging import paginate, url_with
from .safety import hidden_ids, without_blocked


def visible_trips(user):
    """
    Trips a signed-in user may open: every public trip, their own private ones, and private trips
    they co-own because the owner accepted their request to join.

    Private trips belong to their owner, so another traveler gets a 404 for them, the same answer
    as for a trip that does not exist.
    """
    return Trip.objects.filter(
        (Q(visibility=Trip.PUBLIC) & ~Q(owner_id__in=hidden_ids(user)))
        | Q(owner__user=user)
        # Accepted companions are co-owners and can open the trip even if it is private.
        | Q(join_requests__requester__user=user, join_requests__status=JoinRequest.ACCEPTED)
    ).distinct()


def destination_popularity(user=None):
    """
    Destinations ranked by how many trips visit them.

    Shared by the home page, the search summaries, the insights charts and the API so
    their numbers always agree. Counts follow the same rule as the trip lists:
    n_public counts public trips; n_trips counts the trips `user` can open (public trips plus
    their own private ones), which is n_public again when no one is signed in. Other members'
    private trips are never counted, so no page reveals that they exist.
    """
    can_see = Q(stops__trip__visibility=Trip.PUBLIC)
    if user is not None and user.is_authenticated:
        can_see |= Q(stops__trip__owner__user=user)
        can_see |= Q(stops__trip__join_requests__requester__user=user,
                     stops__trip__join_requests__status=JoinRequest.ACCEPTED)
    return (
        Destination.objects
        # Destination <- TripStop <- Trip: 'stops__trip' spans two relationships. distinct=True
        # because the join can repeat a trip and each trip should be counted once.
        .annotate(
            n_trips=Count("stops__trip", filter=can_see, distinct=True),
            n_public=Count("stops__trip", filter=Q(stops__trip__visibility=Trip.PUBLIC), distinct=True),
        )
        .filter(n_trips__gt=0)  # hide cities nobody has planned to visit
        .order_by("-n_trips", "name")
    )


# ---------------------------------------------------------------------------
# Home and trip pages
# ---------------------------------------------------------------------------
def card_trips(queryset):
    """Trips ready for cards: owner, route and number of likes loaded together, not one query per card."""
    return (
        queryset.select_related("owner")
        .prefetch_related("stops__destination")
        .annotate(n_likes=Count("likes", distinct=True), n_ratings=Count("ratings", distinct=True),
                  # Joining likes repeats every rating the same number of times, so the average is unchanged.
                  avg_stars=Avg("ratings__stars"))
        .order_by("start_date", "title")  # soonest first (counting likes would otherwise leave the order open)
    )


def liked_ids(user):
    """The ids of the trips this member has liked (empty for a visitor), so cards can show a filled heart."""
    if not user.is_authenticated:
        return set()
    return set(TripLike.objects.filter(traveler__user=user).values_list("trip_id", flat=True))


def route_for(trip):
    """
    The stops drawn on Home's next-trip ticket, as {code, name, nights}, and how many were left out.
    The ticket has room for three, so a longer route keeps its first two cities and its last.
    """
    stops = [
        {"code": (s.destination.iata_code or s.destination.name[:3]).upper(), "name": s.destination.name,
         "nights": s.nights}
        for s in sorted(trip.stops.all(), key=lambda s: s.position)
    ]
    if len(stops) <= 3:
        return stops, 0
    return stops[:2] + stops[-1:], len(stops) - 3


def todays_plan(trip, today):
    """What Home's "Today" panel shows for a trip in progress. Day 1 is the start date."""
    day = (today - trip.start_date).days + 1
    items = list(ItineraryItem.objects.filter(stop__trip=trip, day_number=day)
                 .select_related("stop__destination").order_by("start_time", "item_id"))
    if items:
        city = items[0].stop.destination.name
    else:
        # Nothing planned: walk the route's nights to find the city for this day.
        stops = sorted(trip.stops.all(), key=lambda s: s.position)
        nights, city = 0, stops[-1].destination.name if stops else ""
        for stop in stops:
            nights += stop.nights
            if day <= nights:
                city = stop.destination.name
                break
    return {"trip": trip, "day": day, "days": (trip.end_date - trip.start_date).days + 1, "city": city,
            "items": items}


def joinable_trips(me, user, like, limit=3):
    """Public trips `me` could ask to join: not theirs, not full, not closed. Trips like their next one come first."""
    open_trips = without_blocked(
        Trip.objects.filter(visibility=Trip.PUBLIC, status=Trip.PLANNED, seats_open__gte=1,
                            end_date__gte=date.today())
        .exclude(owner=me)
        .exclude(pk__in=JoinRequest.objects.filter(requester=me, status=JoinRequest.ACCEPTED).values("trip_id")),
        user,
    )
    first = list(card_trips(open_trips.filter(pk__in=[t.pk for t in like]))[:limit])
    rest = card_trips(open_trips.exclude(pk__in=[t.pk for t in first]))[:limit - len(first)]
    return first + list(rest)


def home(request):
    """
    Home. A signed-in member sees their next trip as a route ticket with a countdown, today's plan for a trip in
    progress, trips they could join and what recommended cities cost a day. A visitor sees only the demo clip
    and the log-in form: nothing from inside the app is shown without signing in.
    """
    user = request.user
    today = date.today()
    Trip.complete_finished()
    ctx = {"next_trip": None, "like_yours": [], "today": None, "joinable": [], "route": [], "today_date": today}
    destinations = destination_popularity(user)

    if user.is_authenticated:
        me = Traveler.for_user(user)
        mine = list(me.trips.filter(end_date__gte=today).prefetch_related("stops__destination"))  # soonest first
        current = next((t for t in mine if t.start_date <= today), None)
        next_trip = next((t for t in mine if t.start_date > today), current)
        ctx.update(traveler=me, next_trip=next_trip)
        ctx["to_rate"] = (Trip.objects.filter(status=Trip.COMPLETED, end_date__lte=today,
                                              join_requests__requester=me, join_requests__status=JoinRequest.ACCEPTED)
                          .exclude(ratings__traveler=me).order_by("-end_date").first())
        if next_trip:
            ctx["days_to_go"] = max((next_trip.start_date - today).days, 0)
            ctx["route"], ctx["more_stops"] = route_for(next_trip)
            ctx["like_yours"] = card_trips(without_blocked(discover.trips_like(next_trip), user))[:6]
        if current:
            ctx["today"] = todays_plan(current, today)
        ctx["joinable"] = joinable_trips(me, user, ctx["like_yours"])
        # Recommended: popular cities, leaving out the ones already in this member's trips or their home city.
        # (TakeOff does not keep past searches, so trips and home city are the only signals.)
        known = list(Destination.objects.filter(stops__trip__owner=me).values_list("pk", flat=True))
        if me.home_city_id:
            known.append(me.home_city_id)
        destinations = destinations.exclude(pk__in=known) or destinations
    else:
        ctx["login_form"] = AuthenticationForm()  # posts to the log-in page, which also shows any mistake
        ctx["login_form"].fields["username"].widget.attrs.pop("autofocus", None)
    ctx["recommended"] = list(destinations[:6])
    ctx["top_cost"] = max((d.avg_daily_cost_usd for d in ctx["recommended"][:4]), default=0)
    return render(request, "trips/home.html", ctx)


@login_required
def trip_manual_view(request):
    """Quick feed of public trips, rendered through the template loader."""
    template = loader.get_template("trips/trip_list_manual.html")
    trips = without_blocked(Trip.objects.filter(visibility=Trip.PUBLIC), request.user)
    return HttpResponse(template.render({"trips": trips}, request))


@login_required
def trip_list_view(request):
    """Public trips plus the traveler's private ones that have not ended, soonest departure first, 12 per page.

    Ended trips a member took part in stay in Profile (see Trip.is_over for what "ended" means).
    """
    Trip.complete_finished()
    current = visible_trips(request.user).exclude(status=Trip.COMPLETED).filter(end_date__gte=date.today())
    page = paginate(request, card_trips(current))
    return render(request, "trips/trip_list.html", {"trips": page, "page_obj": page, "liked_ids": liked_ids(request.user)})


class TripListView(LoginRequiredMixin, ListView):
    """
    The Community hub: public trips that have not ended, 12 per page.
    Chips narrow the list to confirmed (verified) travelers, trips with seats open, or a lower budget.
    """

    model = Trip
    template_name = "trips/community.html"
    context_object_name = "trips"
    FILTERS = [("verified", "Confirmed travelers only"), ("seats", "Seats open"), ("under", "Under $1,500")]
    # Sort choices: key in the address, label, and the order. "soon" is the default.
    SORTS = [("soon", "Soonest", None), ("cheap", "Cheapest", ("budget_min_usd", "start_date")),
             ("seats", "Most seats", ("-seats_open", "start_date"))]

    def get_queryset(self):
        Trip.complete_finished()
        params = self.request.GET
        trips = card_trips(without_blocked(Trip.objects.filter(visibility=Trip.PUBLIC, status=Trip.PLANNED), self.request.user))
        if params.get("verified"):
            trips = trips.filter(owner__is_domain_verified=True)
        if params.get("seats"):
            trips = trips.filter(seats_open__gte=1)
        if params.get("under"):
            trips = trips.filter(budget_min_usd__lte=1500)
        self.sort = params.get("sort") if params.get("sort") in {key for key, _, _ in self.SORTS} else "soon"
        order = {key: fields for key, _, fields in self.SORTS}[self.sort]
        return trips.order_by(*(order or ("start_date",)))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        request = self.request
        page = paginate(request, ctx["object_list"])
        ctx.update(
            trips=page, page_obj=page, liked_ids=liked_ids(request.user),
            sorts=[
                {"label": label, "on": key == self.sort, "url": url_with(request, sort=None if key == "soon" else key)}
                for key, label, _ in self.SORTS
            ],
            chips=[
                {"label": label, "on": bool(request.GET.get(key)),
                 "url": url_with(request, **{key: None if request.GET.get(key) else "1"})}
                for key, label in self.FILTERS
            ],
        )
        return ctx


@login_required
@require_POST
def like_trip(request, pk):
    """Like a public trip, or take the like back if it is already there. Then return to the page it came from."""
    trip = get_object_or_404(without_blocked(Trip.objects.filter(visibility=Trip.PUBLIC), request.user), pk=pk)
    like, created = TripLike.objects.get_or_create(trip=trip, traveler=Traveler.for_user(request.user))
    if not created:
        like.delete()
    messages.success(request, "Added to your likes." if created else "Removed from your likes.")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = reverse("trips:trip-list-generic")
    return redirect(target)


MIN_RATINGS = 2        # one person's score alone neither ranks a trip nor shows (it would also say who gave it)
HIGHLY_RATED_FROM = 4  # average stars


def in_city(trips, city):
    """Only trips with a stop in this city or country. Filtering by id keeps the like and rating counts intact."""
    return trips.filter(pk__in=Trip.objects.filter(
        Q(stops__destination__name__icontains=city) | Q(stops__destination__country__icontains=city)).values("pk"))


def highly_rated_trips(user, city=""):
    """Finished public trips that travellers who went rated well: best average first, then most ratings."""
    trips = card_trips(without_blocked(Trip.objects.filter(visibility=Trip.PUBLIC, status=Trip.COMPLETED), user))
    trips = trips.filter(n_ratings__gte=MIN_RATINGS, avg_stars__gte=HIGHLY_RATED_FROM)
    if city:
        trips = in_city(trips, city)
    return trips.order_by("-avg_stars", "-n_ratings", "title")


@login_required
def highly_rated(request):
    """Every highly rated finished trip, optionally for one city or country."""
    Trip.complete_finished()
    city = request.GET.get("city", "").strip()
    page = paginate(request, highly_rated_trips(request.user, city))
    return render(request, "trips/highly_rated.html", {
        "trips": page, "page_obj": page, "city": city, "liked_ids": liked_ids(request.user),
        "cities": Destination.objects.order_by("name").values_list("name", flat=True).distinct(),
    })


@login_required
@require_POST
def rate_trip(request, pk):
    """Save or change this traveller's 1 to 5 stars for a finished trip they went on."""
    me = Traveler.for_user(request.user)
    Trip.complete_finished()
    trip = get_object_or_404(Trip, pk=pk)
    if not trip.can_rate(me):
        raise Http404("Only people who went can rate a finished trip.")
    stars = request.POST.get("stars", "")
    if stars not in {"1", "2", "3", "4", "5"}:
        return HttpResponseBadRequest("Choose 1 to 5 stars.")
    TripRating.objects.update_or_create(trip=trip, traveler=me, defaults={"stars": int(stars)})
    messages.success(request, "Thanks for rating this trip.")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = trip.get_absolute_url()
    return redirect(target)


RECENT_TRIPS = 3   # on the profile; the rest are on "My trips"


@login_required
def my_trips(request):
    """Every trip the signed-in member planned, soonest first."""
    trips = card_trips(Traveler.for_user(request.user).trips)
    return render(request, "trips/my_trips.html", {
        "trips_page": paginate(request, trips), "liked_ids": liked_ids(request.user),
    })


@login_required
def my_profile(request):
    """The signed-in member's own page: profile details, their trips and their join requests both ways."""
    me = Traveler.for_user(request.user)
    trips = card_trips(me.trips)
    co_owned = card_trips(Trip.objects.filter(join_requests__requester=me, join_requests__status=JoinRequest.ACCEPTED))
    sent = JoinRequest.objects.filter(requester=me).select_related("trip").order_by("-requested_at")
    received = (
        JoinRequest.objects.filter(trip__owner=me).select_related("trip", "requester").order_by("-requested_at")
    )
    return render(request, "trips/traveler_profile.html", {
        "blocks": Block.objects.filter(blocker=me).select_related("blocked"),
        "traveler": me, "trips": trips, "co_owned": co_owned, "sent": sent, "received": received,
        "recent_trips": trips.order_by("-created_at", "-pk")[:RECENT_TRIPS],
        "trips_count": trips.count(),
        # Each long list has its own page number in the address, so turning one page leaves the others alone.
        "received_page": paginate(request, received, "p_in"),
        "sent_page": paginate(request, sent, "p_out"),
        "liked_ids": liked_ids(request.user),
        "pending_count": sum(1 for r in received if r.status == JoinRequest.PENDING),
    })


@login_required
@require_POST
def decide_join_request(request, pk, request_id):
    """
    The trip owner approves or rejects one pending request.

    Approving takes one open seat and makes the requester a co-owner (they can open the trip and use
    its planning tools). The trip row is locked while seats are counted so two approvals at the same
    moment cannot both take the last seat.
    """
    me = Traveler.for_user(request.user)
    trip = get_object_or_404(Trip, pk=pk, owner=me)         # only the owner decides; anyone else gets 404
    decision = request.POST.get("decision")
    if decision not in ("approve", "reject"):
        return HttpResponseBadRequest("Unknown decision.")
    with transaction.atomic():
        trip = Trip.objects.select_for_update().get(pk=trip.pk)
        join = get_object_or_404(JoinRequest.objects.select_related("requester"), pk=request_id, trip=trip)
        name = join.requester.display_name
        if join.status != JoinRequest.PENDING:
            messages.info(request, f"{name}'s request was already {join.get_status_display().lower()}.")
        elif decision == "reject":
            join.status = JoinRequest.DECLINED
            join.decline_count += 1
            join.save(update_fields=["status", "decline_count"])
            messages.success(request, f"You rejected {name}'s request.")
        elif trip.seats_open < 1:
            messages.error(request, f"No seats left on this trip, so {name} cannot be approved. Reject the "
                                    "request or open another seat first.")
        else:
            join.status = JoinRequest.ACCEPTED
            join.save(update_fields=["status"])
            trip.seats_open -= 1
            trip.save(update_fields=["seats_open"])
            messages.success(request, f"{name} is now a co-owner of this trip. "
                                      f"{trip.seats_open} seat{'s' if trip.seats_open != 1 else ''} left.")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        target = trip.get_absolute_url()
    return redirect(target)


def itinerary_by_day(trip):
    """The trip's itinerary items grouped by day, each day in time order: [(day_number, [items])]."""
    items = ItineraryItem.objects.filter(stop__trip=trip).select_related("stop__destination")
    days = {}
    for item in items.order_by("day_number", "start_time", "item_id"):
        days.setdefault(item.day_number, []).append(item)
    return sorted(days.items())


class TripDetailView(LoginRequiredMixin, View):
    """
    One trip: its route, its join requests and the "Request to join" form.

    GET shows the page with an empty form. POST validates the form, saves a join request from the
    signed-in traveler and redirects back to the trip. Requires login.
    """

    def _render(self, request, trip, form, status=200, tab="overview"):
        me = Traveler.for_user(request.user)
        is_owner = trip.owner == me
        co_owners = list(trip.co_owners())
        is_co_owner = me in co_owners
        stops = list(trip.stops.select_related("destination"))
        items = list(ItineraryItem.objects.filter(stop__trip=trip).select_related("stop__destination")
                     .order_by("day_number", "start_time", "item_id"))
        planned = sum(item.estimated_cost_usd for item in items)
        route, more_stops = route_for(trip)
        my_request = None if is_owner else trip.join_requests.filter(requester=me).first()
        return render(
            request,
            "trips/trip_detail.html",
            {
                "route": route,
                "more_stops": more_stops,
                "days_to_go": max((trip.start_date - date.today()).days, 0),
                "can_request": (not is_owner and not is_co_owner and not my_request and trip.visibility == Trip.PUBLIC
                                and trip.status == Trip.PLANNED and trip.seats_open > 0 and not trip.is_over),
                "trip": trip,
                "stops": trip.stops.all(),
                "is_owner": is_owner,
                "share_url": request.build_absolute_uri(reverse("trips:shared-trip", args=[trip.share_token]))
                if is_owner and trip.share_token else "",
                "is_co_owner": is_co_owner,
                "can_plan": is_owner or is_co_owner,
                "can_rate": trip.can_rate(me),
                "my_stars": TripRating.objects.filter(trip=trip, traveler=me).values_list("stars", flat=True).first(),
                "co_owners": co_owners,
                "item_days": itinerary_by_day(trip),
                # Tabs: ?tab= picks one (Overview when missing or unknown). All panels are in the page so
                # the small script in trip.js can switch without a reload.
                "tab": tab if tab in dict(TABS) else "overview",
                "tabs": TABS,
                "days": trip_days(trip, stops, items),
                "booked_count": sum(1 for i in items if i.booking_status == ItineraryItem.BOOKED),
                "item_count": len(items),
                "planned_total": planned,
                "planned_pct": min(100, round(planned / trip.budget_max_usd * 100)) if trip.budget_max_usd else 0,
                "place_items": [i for i in items if i.category in (ItineraryItem.ACTIVITY, ItineraryItem.FOOD)],
                "status_choices": ItineraryItem.BOOKING_STATUS_CHOICES,
                # Who asked to join is the owner's business only; other members just see the form.
                "join_requests": trip.join_requests.select_related("requester") if is_owner or is_co_owner else [],
                "my_request": my_request,
                "form": form,
            },
            status=status,
        )

    def get(self, request, pk):
        trip = get_object_or_404(visible_trips(request.user), pk=pk)
        return self._render(request, trip, JoinRequestForm(trip=trip), tab=request.GET.get("tab", ""))

    def post(self, request, pk):
        trip = get_object_or_404(visible_trips(request.user), pk=pk)
        form = JoinRequestForm(request.POST, trip=trip, requester=Traveler.for_user(request.user))
        if form.is_valid():
            form.save()
            messages.success(request, "Request sent.")
            return redirect(trip.get_absolute_url())  # redirect so a refresh cannot re-submit the form
        messages.error(request, "Request not sent. See the note below.")
        return self._render(request, trip, form, status=400, tab="people")


class TripCreateView(LoginRequiredMixin, CreateView):
    """
    "Plan your trip" form. A valid submission saves the trip, owned by the signed-in traveler, with
    its stops and redirects to the new trip's page (CreateView falls back to Trip.get_absolute_url).
    """

    model = Trip
    form_class = TripForm
    template_name = "trips/trip_form.html"

    def get_form_kwargs(self):
        # The owner is set before validation, so the form can check for a trip of theirs with the same name.
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = Trip(owner=Traveler.for_user(self.request.user))
        return kwargs

    def form_valid(self, form):
        note = form.long_stop_note()
        try:
            response = super().form_valid(form)
        except IntegrityError:   # the same form sent twice at the same moment: the other one was saved
            form.add_error("title", DUPLICATE_TRIP)
            return self.form_invalid(form)
        if note:
            messages.info(self.request, note)   # shown once on the trip page the form redirects to
        messages.success(self.request, "Trip saved.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Trip not saved. Check the fields marked below.")
        return super().form_invalid(form)


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
class TripSearchView(LoginRequiredMixin, ListView):
    """
    Search page. The one form on it uses GET, so a result link can be bookmarked or shared:

      GET /trips/search/?q=lisbon&starts_after=2026-12-01&max_budget=1200&people=2

    Only trips that have not ended are listed. POST (budget and group size, kept out of the address)
    still works for older callers, but the page no longer has a form for it.
    """

    model = Trip
    template_name = "trips/trip_search.html"
    context_object_name = "trips"

    def get_queryset(self):
        # Only public trips: a page reachable by a plain link must never expose private ones.
        Trip.complete_finished()
        upcoming = Trip.objects.filter(visibility=Trip.PUBLIC, end_date__gte=date.today()).exclude(status=Trip.COMPLETED)
        return card_trips(without_blocked(upcoming, self.request.user))

    def post(self, request, *args, **kwargs):
        self.object_list = self.get_queryset()

        budget_error = None
        budget_results = None
        budget_total = 0
        raw_min = request.POST.get("min_budget", "").strip()
        raw_budget = request.POST.get("max_budget", "").strip()
        raw_group = request.POST.get("group_size", "").strip()

        try:
            min_budget = Decimal(raw_min or 0)
            max_budget = Decimal(raw_budget)
            group_size = int(raw_group or 1)
            if min_budget < 0 or max_budget < min_budget or group_size < 1:
                raise ValueError
        except (InvalidOperation, ValueError):
            budget_error = "Enter a budget of 0 or more (the top must not be below the bottom) and a group size of at least 1."
        else:
            matches = self.get_queryset().filter(
                status=Trip.PLANNED,
                # The two price ranges overlap: the trip starts at or below your top figure and
                # reaches at least your bottom figure.
                budget_min_usd__lte=max_budget,
                budget_max_usd__gte=min_budget,
                seats_open__gte=group_size,  # enough free seats for the group
            ).order_by("budget_min_usd", "title")
            budget_total = matches.count()
            budget_results = matches[:12]  # the cheapest dozen; the page says when there are more

        context = self.get_context_data(
            budget_results=budget_results,
            budget_total=budget_total,
            budget_error=budget_error,
            budget_searched=True,
            posted_min=raw_min,
            posted_budget=raw_budget,
            posted_group=raw_group,
        )
        return self.render_to_response(context)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        params = self.request.GET

        q = params.get("q", "").strip()
        country = params.get("country", "").strip()
        def day(name):   # an impossible date simply does not filter
            try:
                return parse_date(params.get(name, "").strip())
            except ValueError:
                return None

        starts_after, ends_by = day("starts_after"), day("ends_by")

        def whole(name):   # a missing, negative or non-number value simply does not filter
            text = params.get(name, "").strip()
            return int(text) if text.isdecimal() else None

        max_budget, people = whole("max_budget"), whole("people")
        searching = bool(q or country or starts_after or ends_by or max_budget is not None or people)
        search_results = None
        if searching:
            search_results = self.get_queryset()
            if q:
                search_results = search_results.filter(
                    Q(title__icontains=q)
                    | Q(stops__destination__name__icontains=q)
                    | Q(stops__destination__country__icontains=q)
                )
            if country:
                search_results = search_results.filter(stops__destination__country=country)
            if max_budget is not None:
                search_results = search_results.filter(budget_min_usd__lte=max_budget)
            if people:
                search_results = search_results.filter(seats_open__gte=people)
            if starts_after:
                search_results = search_results.filter(start_date__gte=starts_after)
            if ends_by:
                search_results = search_results.filter(end_date__lte=ends_by)
            search_results = search_results.distinct()  # joins can repeat a trip

        ctx.update(
            q=q,
            country=country,
            max_budget=params.get("max_budget", ""),
            people=params.get("people", ""),
            starts_after=params.get("starts_after", ""),
            ends_by=params.get("ends_by", ""),
            search_results=search_results,
            searching=searching,
            countries=Destination.objects.order_by("country").values_list("country", flat=True).distinct(),
            liked_ids=liked_ids(self.request.user),
        )
        # 12 results per page (?rpage=2), and the full community list below them pages separately (?page=2).
        if searching:
            ctx["results_page"] = paginate(self.request, search_results, "rpage")
        if q:
            ctx["top_rated"] = highly_rated_trips(self.request.user, q)[:3]
        ctx["trips"] = ctx["page_obj"] = paginate(self.request, ctx["object_list"])

        # Totals and grouped summaries shown under the results. They count only what this member can
        # open (the same trips as the "All trips" page), never other members' private trips.
        user = self.request.user
        visible = visible_trips(user)
        requests = JoinRequest.objects.filter(trip__in=visible)
        ctx["total_trips"] = visible.count()
        ctx["public_trips"] = Trip.objects.filter(visibility=Trip.PUBLIC).count()
        ctx["total_requests"] = requests.count()
        ctx["trips_per_destination"] = destination_popularity(user)
        ctx["requests_per_status"] = (
            requests.values("status").annotate(n=Count("request_id")).order_by("status")
        )
        return ctx


# ---------------------------------------------------------------------------
# JSON API (read-only, public trips only, sign-in required)
# ---------------------------------------------------------------------------
def _trip_to_dict(trip):
    """The one place that decides which trip fields are safe to publish."""
    return {
        "trip_id": trip.pk,
        "title": trip.title,
        "status": trip.status,
        "start_date": trip.start_date.isoformat(),
        "end_date": trip.end_date.isoformat(),
        "nights": trip.duration_nights,
        "route": [stop.destination.name for stop in trip.stops.all()],
        "budget_min_usd": float(trip.budget_min_usd),
        "budget_max_usd": float(trip.budget_max_usd),
        "seats_open": trip.seats_open,
        "owner": trip.owner.display_name,
        "owner_verified": trip.owner.is_domain_verified,
        "url": trip.get_absolute_url(),
    }


@api_login_required
def api_trips(request):
    """
    GET /api/trips/ — public trips as JSON.

      ?q=lisbon         title, destination or country contains
      ?country=Italy    trip visits a city in this country
      ?status=planned   planned | completed
      ?max_budget=1500  trips whose minimum budget is at most this
      ?min_seats=2      trips with at least this many open seats
    """
    params = request.GET
    qs = (
        without_blocked(Trip.objects.filter(visibility=Trip.PUBLIC), request.user)  # never publish private trips
        .select_related("owner")
        .prefetch_related("stops__destination")
    )

    q = params.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(title__icontains=q)
            | Q(stops__destination__name__icontains=q)
            | Q(stops__destination__country__icontains=q)
        )
    country = params.get("country", "").strip()
    if country:
        qs = qs.filter(stops__destination__country__iexact=country)
    status = params.get("status", "").strip()
    if status:
        qs = qs.filter(status=status)
    try:
        if params.get("max_budget"):
            qs = qs.filter(budget_min_usd__lte=Decimal(params["max_budget"]))
        if params.get("min_seats"):
            qs = qs.filter(seats_open__gte=int(params["min_seats"]))
    except (InvalidOperation, ValueError):
        return JsonResponse({"error": "max_budget must be a number and min_seats a whole number."}, status=400)

    data = [_trip_to_dict(t) for t in qs.distinct()]
    return JsonResponse({"count": len(data), "results": data})


@method_decorator(api_login_required, name="dispatch")
class DestinationsAPI(View):
    """GET /api/destinations/?country=Italy&q=rom — destinations with their public trip counts."""

    def get(self, request):
        qs = Destination.objects.annotate(
            public_trips=Count("stops__trip", filter=Q(stops__trip__visibility=Trip.PUBLIC), distinct=True)
        )
        country = request.GET.get("country", "").strip()
        if country:
            qs = qs.filter(country__iexact=country)
        q = request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(name__icontains=q)

        data = [
            {
                "name": d.name,
                "country": d.country,
                "iata_code": d.iata_code,
                "avg_daily_cost_usd": float(d.avg_daily_cost_usd),
                "public_trips": d.public_trips,
            }
            for d in qs.order_by("-public_trips", "name")
        ]
        return JsonResponse({"count": len(data), "results": data})


@api_login_required
def api_popular_destinations(request):
    """GET /api/destinations/popular/ — parallel label and count arrays."""
    rows = destination_popularity()
    return JsonResponse({
        "labels": [d.name for d in rows],
        "public_trips": [d.n_public for d in rows],
    })


# ---------------------------------------------------------------------------
# Chart image
# ---------------------------------------------------------------------------
@login_required
def trips_by_destination_chart(request):
    """
    GET /charts/trips-by-destination.png — public trips and your own private trips per destination as a PNG.

    The image is drawn into an in-memory buffer, so nothing is written to disk, and the figure is
    closed afterwards to release its memory.
    """
    rows = list(destination_popularity(request.user))
    labels = [d.name for d in rows]
    public = [d.n_public for d in rows]
    private = [d.n_trips - d.n_public for d in rows]

    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=130)
    if rows:
        ax.bar(labels, public, color="#1f3a68", label="Public (community)")
        ax.bar(labels, private, bottom=public, color="#9fb6d3", label="Your private trips")
        ax.legend(frameon=False, fontsize=8)
    else:
        ax.text(0.5, 0.5, "No trips yet", ha="center", va="center", transform=ax.transAxes)

    ax.set_title("Trips per destination", fontsize=11, color="#0b2f6b", loc="left")
    ax.set_xlabel("Destination", fontsize=9)
    ax.set_ylabel("Number of trips", fontsize=9)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.tick_params(axis="x", rotation=40, labelsize=8)
    ax.tick_params(axis="y", labelsize=8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return HttpResponse(buf.getvalue(), content_type="image/png")


# ---------------------------------------------------------------------------
# Response types (assignment demo)
# ---------------------------------------------------------------------------
@api_login_required
def api_ping_jsonresponse(request):
    """Health check answered with JsonResponse (Content-Type: application/json)."""
    return JsonResponse({"ok": True})


@api_login_required
def api_ping_httpresponse_manual_json(request):
    """Health check built by hand: json.dumps plus an explicit application/json header."""
    return HttpResponse(json.dumps({"ok": True}), content_type="application/json")


@api_login_required
def api_ping_httpresponse_default(request):
    """Health check with Django's default HttpResponse type (text/html; charset=utf-8)."""
    return HttpResponse('{"ok": true}')


@api_login_required
def api_ping_httpresponse_text(request):
    """Health check as plain text (text/plain)."""
    return HttpResponse("ok", content_type="text/plain")
