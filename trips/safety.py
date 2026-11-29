"""
Report and block.

A report is a note for the people running TakeOff, listed in the admin. A block hides two members' public trips from
each other and ends any join request between them; the one who blocked can undo it from their profile.
"""

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Block, JoinRequest, Report, Traveler, Trip


def hidden_ids(user):
    """Ids of the travelers this user blocked, or who blocked them."""
    if not user.is_authenticated:
        return set()
    pairs = Block.objects.filter(Q(blocker__user=user) | Q(blocked__user=user)).values_list(
        "blocker__user_id", "blocker_id", "blocked_id")
    return {blocked if blocker_user == user.pk else blocker for blocker_user, blocker, blocked in pairs}


def without_blocked(trips, user):
    """`trips` minus those owned by anyone on either side of a block with `user`."""
    return trips.exclude(owner_id__in=hidden_ids(user))


def _come_across(me, other):
    """True when `me` has reason to know `other`: their public trip, or a join request between the two."""
    return other != me and (
        Trip.objects.filter(owner=other, visibility=Trip.PUBLIC).exists()
        or JoinRequest.objects.filter(Q(trip__owner=me, requester=other) | Q(trip__owner=other, requester=me)).exists()
    )


class ReportForm(forms.Form):
    who = forms.ChoiceField(label="What are you reporting?")
    reason = forms.ChoiceField(choices=Report.REASONS)
    details = forms.CharField(required=False, max_length=300, widget=forms.Textarea(attrs={"rows": 3}),
                              label="Anything that helps (optional)")

    def __init__(self, *args, people, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["who"].choices = [("trip", "This trip"), *((str(p.pk), p.display_name) for p in people)]


@login_required
def report(request, pk):
    """Report a trip you can open, its owner or, on your own trip, someone who asked to join."""
    from .views import visible_trips   # views imports this module

    me = Traveler.for_user(request.user)
    trip = get_object_or_404(visible_trips(request.user), pk=pk)
    people = [trip.owner] if trip.owner != me else [r.requester for r in trip.join_requests.select_related("requester")]
    form = ReportForm(request.POST or None, people=people,
                      initial={"who": request.GET.get("who", "trip")})
    if request.method == "POST" and form.is_valid():
        who = form.cleaned_data["who"]
        person = None if who == "trip" else get_object_or_404(Traveler, pk=int(who))
        Report.objects.get_or_create(
            reporter=me, trip=trip if person is None else None, traveler=person, status=Report.OPEN,
            defaults={"reason": form.cleaned_data["reason"], "details": form.cleaned_data["details"]},
        )
        messages.success(request, "Thank you. Your report has been sent to the people who run TakeOff.")
        return redirect(trip.get_absolute_url() + "?tab=people")
    return render(request, "trips/report.html", {"trip": trip, "form": form},
                  status=400 if request.method == "POST" else 200)


@login_required
@require_POST
def block(request, traveler_id):
    me = Traveler.for_user(request.user)
    other = get_object_or_404(Traveler, pk=traveler_id)
    if not _come_across(me, other):
        raise Http404
    with transaction.atomic():
        Block.objects.get_or_create(blocker=me, blocked=other)
        between = JoinRequest.objects.filter(Q(trip__owner=me, requester=other) | Q(trip__owner=other, requester=me))
        for accepted in between.filter(status=JoinRequest.ACCEPTED):
            Trip.objects.filter(pk=accepted.trip_id).update(seats_open=F("seats_open") + 1)
        between.update(status=JoinRequest.DECLINED)
    messages.success(request, f"{other.display_name} is blocked. You can undo this on your profile.")
    return redirect("trips:my-profile")


@login_required
@require_POST
def unblock(request, traveler_id):
    me = Traveler.for_user(request.user)
    get_object_or_404(Block, blocker=me, blocked_id=traveler_id).delete()
    messages.success(request, "Unblocked.")
    return redirect("trips:my-profile")
