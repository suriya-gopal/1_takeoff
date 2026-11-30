"""
Day-by-day drafts for a trip, built stop by stop with the on-device model.

A draft is only a suggestion: nothing is stored until the member saves it, and then each morning,
afternoon and evening becomes an ordinary itinerary item they can book or change like any other.
"""

from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal

from django.db import transaction

from .. import swap
from ..models import ItineraryItem
from . import guardrails, model, prompts, retrieval

MAX_DRAFT_DAYS = 15            # per trip: about two minutes of drafting on a laptop
DAYS_PER_REQUEST = 5           # keeps one request small enough for a small model
ATTEMPTS = 3
# The second and third requests for a long stay. With the same interests the model writes the same days again.
LATER_THEMES = ("neighbourhoods, markets, parks and day trips outside the centre",
                "museums, architecture, viewpoints and local food")
SLOT_TIMES = {"morning": time(9, 0), "afternoon": time(14, 0), "evening": time(19, 0)}
# Share of the destination's typical daily spend that one slot is priced at. A day also pays for a bed and
# transport, so the three slots add up to 75%, not 100%. A rough rule, not a quote.
SLOT_COST_SHARE = Decimal("0.25")


class DraftFailed(Exception):
    """The model did not return a usable plan, even after retries."""


@dataclass
class StopDraft:
    stop: object
    first_day: int                       # trip day number of this stop's first day
    days: list = field(default_factory=list)   # [{"morning": ..., "afternoon": ..., "evening": ...}]
    notes: dict = field(default_factory=dict)  # {(day_index, slot): text}, set by optional checks


def budget_band(trip):
    """low / moderate / high, from the trip's maximum budget per person per night."""
    per_night = trip.budget_max_usd / max(trip.duration_nights, 1)
    if per_night < Decimal("100"):
        return "low"
    return "moderate" if per_night < Decimal("250") else "high"


def interests_text(interests, with_kids):
    parts = [interests] if interests else ["sights and local food"]
    if with_kids:
        parts.append("traveling with kids")
    return "; ".join(parts)


def share_days(nights):
    """
    How many days to draft in each city: one per night, at most MAX_DRAFT_DAYS for the whole trip. When the trip is
    longer, the days are handed out one city at a time, so short stays are drafted in full and long ones share the rest.
    """
    wanted = [max(n, 1) for n in nights]
    shares, left = [0] * len(wanted), min(MAX_DRAFT_DAYS, sum(wanted))
    while left:
        for i, most in enumerate(wanted):
            if left and shares[i] < most:
                shares[i] += 1
                left -= 1
    return shares


def draft_city(city, days, interests, budget, generate=None, notes="", vary=False):
    """
    Ask the model for `days` days in one city; retry, then give up with DraftFailed. The model sometimes closes its
    reply part-way through a day, so the whole days before that are returned (fewer than asked for).
    """
    generate = generate or model.generate_text
    messages = prompts.build_messages(city, days, interests, budget, notes)
    for attempt in range(ATTEMPTS):
        reply = generate(messages, max_new_tokens=90 * days + 310, sample=vary or attempt > 0)
        data = guardrails.extract_json(reply)
        for count in range(days, 0, -1):   # the longest run of whole days from the start
            plan = guardrails.validate_days(data, count)
            if plan:
                return plan
    raise DraftFailed(f"No usable plan for {city}.")


def draft_trip(trip, interests, with_kids, generate=None):
    """Draft every stop of the trip, in route order. Returns a list of StopDraft."""
    budget = budget_band(trip)
    text = interests_text(interests, with_kids)
    if trip.moods:
        text += f"; mood: {trip.moods}"  # the moods picked on the plan-a-trip form
    drafts, day_offset, failure = [], 0, None
    stops = list(trip.stops.select_related("destination"))
    for stop, wanted in zip(stops, share_days([s.nights for s in stops])):
        draft = StopDraft(stop=stop, first_day=day_offset + 1)
        notes = retrieval.guide_notes(stop.destination.name, stop.destination.country)
        # A long stay is asked for a few days at a time. If one request fails, the days before it are kept.
        block = 0
        while len(draft.days) < wanted:
            theme = f"; {LATER_THEMES[(block - 1) % len(LATER_THEMES)]}" if block else ""
            try:
                days = draft_city(stop.destination.name, min(DAYS_PER_REQUEST, wanted - len(draft.days)),
                                  text + theme, budget, generate, notes, vary=bool(block))
            except DraftFailed as exc:
                failure = exc
                break
            if not days:
                break
            draft.days += days
            block += 1
        earlier = [day[slot] for d in drafts for day in d.days for slot in day]
        draft.notes = {key: swap.REPLACED for key in swap.keep_to_guide(draft.days, stop.destination, earlier)}
        draft.notes.update({key: swap.REPEATED for key in swap.drop_repeats(draft.days, stop.destination)})
        drafts.append(draft)
        day_offset += max(stop.nights, 1)
    if failure and not any(d.days for d in drafts):
        raise failure
    return drafts


@transaction.atomic
def save_drafts(drafts):
    """Store a draft as itinerary items; returns how many were new (repeat saves add nothing twice)."""
    created = 0
    for draft in drafts:
        for index, day in enumerate(draft.days):
            titles = set()
            for slot, start in SLOT_TIMES.items():
                title = day[slot][: guardrails.MAX_ITEM_LENGTH]
                if title in titles:   # the model can repeat a line; one day cannot hold the same item twice
                    continue
                titles.add(title)
                _, was_new = ItineraryItem.objects.get_or_create(
                    stop=draft.stop,
                    day_number=draft.first_day + index,
                    start_time=start,
                    defaults={
                        "category": ItineraryItem.ACTIVITY,
                        "title": title,
                        "estimated_cost_usd": (draft.stop.destination.avg_daily_cost_usd * SLOT_COST_SHARE).quantize(Decimal("0.01")),
                        "ai_planned": True,
                    },
                )
                created += was_new
    return created


def to_session(drafts):
    """Plain data for the session (stop ids instead of model objects)."""
    return [{"stop_id": d.stop.pk, "first_day": d.first_day, "days": d.days, "notes": {f"{i}:{s}": t for (i, s), t in d.notes.items()}} for d in drafts]


def from_session(trip, data):
    """Rebuild drafts from session data, re-checking every field against the trip and the output rules."""
    stops, starts, day = {}, {}, 1
    for s in trip.stops.select_related("destination"):   # route order
        stops[s.pk], starts[s.pk] = s, day
        day += max(s.nights, 1)
    drafts = []
    for entry in data or []:
        stop = stops.get(entry.get("stop_id"))
        days = guardrails.validate_days({"days": entry.get("days")}, len(entry.get("days") or []))
        if stop is None or not days:
            continue
        notes = {}
        for key, text in (entry.get("notes") or {}).items():
            i, _, slot = key.partition(":")
            if i.isdigit() and slot in SLOT_TIMES:
                notes[(int(i), slot)] = str(text)[:200]
        # The first day comes from the route as it is now: cities may have been reordered since drafting.
        drafts.append(StopDraft(stop=stop, first_day=starts[stop.pk], days=days, notes=notes))
    return drafts
