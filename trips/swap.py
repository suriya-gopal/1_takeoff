"""
Swap a drafted pick for one of two other places, and keep drafts to places the guide knows. No model is asked.
"""

import re

from .ai import ask, pick_notes
from .places_data import PLACES

REPLACED = "changed to keep to what our guide covers"
REPEATED = "changed so the same thing is not repeated"


def _plain(name):
    return re.sub(r"^the ", "", name, flags=re.IGNORECASE).lower()


def unused_titles(city, country, used_titles, evening=False):
    """Pick titles for places of this city that no title in `used_titles` already names."""
    sights, areas = PLACES.get(f"{city}, {country}", ([], []))
    used = " | ".join(used_titles).lower()
    sights = [f"Visit {n}" for n in sights if _plain(n) not in used]
    areas = [f"Explore {n}" for n in areas if _plain(n) not in used]
    return areas + sights if evening else sights + areas


def alternatives(item, used_titles, count=2):
    """Up to `count` other picks for an itinerary item, each as {title, why, watch_out}. Evenings lean to areas."""
    city = item.stop.destination
    evening = bool(item.start_time and item.start_time.hour >= 17)
    titles = unused_titles(city.name, city.country, [*used_titles, item.title], evening)
    if not titles:
        return []
    start = item.pk % len(titles)   # different items are offered different places
    chosen = (titles[start:] + titles[:start])[:count]
    day = item.day_date
    sentences = pick_notes.city_sentences(city.name, city.country)
    result = []
    for title in chosen:
        why, watch_out = pick_notes.pick_notes(title, city.name, city.country, day, sentences)
        result.append({"title": title, "why": why, "watch_out": watch_out})
    return result


def keep_to_guide(days, destination, used_titles):
    """
    Rewrite drafted picks that name something the city's guide never mentions: a pick that also names a listed place
    is trimmed to that place, otherwise it gets another one. Changes `days` in place and returns the
    (day_index, slot) pairs changed. Cities without a place list are left as drafted.
    """
    city, country = destination.name, destination.country
    sentences = pick_notes.city_sentences(city, country)
    if f"{city}, {country}" not in PLACES or not sentences:
        return []
    known = " ".join([*sentences, city, country])
    taken = [*used_titles, *(day[slot] for day in days for slot in day if not ask.unsupported_names(day[slot], known))]
    replaced = []
    for index, day in enumerate(days):
        for slot, text in day.items():
            if not ask.unsupported_names(text, known):
                continue
            spare = unused_titles(city, country, taken, evening=slot == "evening")
            named = [title for title in spare if _plain(title.split(" ", 1)[1]) in text.lower()]
            spare = named or spare
            if spare:
                day[slot] = spare[0]
                taken.append(spare[0])
                replaced.append((index, slot))
    return replaced


def drop_repeats(days, destination):
    """
    Replace a line the stay already has with a listed place it does not use yet, or with free time when none is
    left. Two lines count as the same when their first 40 characters match. Changes `days` in place and returns the
    (day_index, slot) pairs changed.
    """
    seen, changed = set(), []
    for index, day in enumerate(days):
        for slot, text in day.items():
            if text.lower()[:40] in seen:
                taken = [other for each in days for other in each.values()]
                spare = unused_titles(destination.name, destination.country, taken, evening=slot == "evening")
                day[slot] = spare[0] if spare else f"Free time in {destination.name}"
                changed.append((index, slot))
            seen.add(day[slot].lower()[:40])
    return changed
