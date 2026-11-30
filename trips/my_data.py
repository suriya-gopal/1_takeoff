"""/account/download/: everything TakeOff keeps about the signed-in member, as one JSON file."""

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_safe

from .models import AIRequest, Block, JoinRequest, PackingTick, Report, Traveler, TripLike, TripRating


def _trip(trip):
    return {
        "title": trip.title, "start_date": trip.start_date, "end_date": trip.end_date, "status": trip.status,
        "visibility": trip.visibility, "budget_min_usd": trip.budget_min_usd, "budget_max_usd": trip.budget_max_usd,
        "group_size": trip.group_size, "seats_open": trip.seats_open, "from": trip.origin_city, "moods": trip.moods,
        "stops": [
            {"city": s.destination.name, "nights": s.nights, "notes": s.notes,
             "items": list(s.items.values("day_number", "start_time", "category", "title", "notes",
                                          "estimated_cost_usd", "booking_status", "booking_url"))}
            for s in trip.stops.select_related("destination").order_by("position")
        ],
    }


def collect(user):
    """Only this member's own records, plus what others sent to their trips (already shown to them on the site)."""
    me = Traveler.for_user(user)
    return {
        "exported_at": timezone.localtime().isoformat(timespec="seconds"),
        "account": {"username": user.username, "email": user.email, "joined": user.date_joined},
        "profile": {"display_name": me.display_name, "bio": me.bio, "verified": me.is_domain_verified,
                    "home_city": me.home_city.name if me.home_city else ""},
        "trips": [_trip(t) for t in me.trips.all()],
        "join_requests_sent": [
            {"trip": r.trip.title, "status": r.status, "message": r.message, "at": r.requested_at}
            for r in JoinRequest.objects.filter(requester=me).select_related("trip")],
        "join_requests_received": [
            {"trip": r.trip.title, "from": r.requester.display_name, "status": r.status, "message": r.message,
             "at": r.requested_at}
            for r in JoinRequest.objects.filter(trip__owner=me).select_related("trip", "requester")],
        "likes": [like.trip.title for like in TripLike.objects.filter(traveler=me).select_related("trip")],
        "ratings": [{"trip": r.trip.title, "stars": r.stars}
                    for r in TripRating.objects.filter(traveler=me).select_related("trip")],
        "packing_ticks": list(PackingTick.objects.filter(traveler=me).values("trip__title", "item")),
        "questions": [
            {"question": r.query_text, "at": r.created_at, "marked_for_review": r.flag_reason}
            for r in AIRequest.objects.filter(traveler=me).exclude(query_text="").order_by("created_at")],
        "ai_use": list(AIRequest.objects.filter(traveler=me).order_by("created_at")
                       .values("feature", "status", "created_at")),
        "reports_made": list(Report.objects.filter(reporter=me).values("reason", "details", "status", "created_at")),
        "blocked": [b.blocked.display_name for b in Block.objects.filter(blocker=me).select_related("blocked")],
    }


@login_required
@require_safe
def download_data(request):
    response = JsonResponse(collect(request.user), json_dumps_params={"indent": 2})
    response["Content-Disposition"] = 'attachment; filename="takeoff-my-data.json"'
    response["Cache-Control"] = "no-store"
    return response
