"""
The place named in an itinerary title, for the short day list: "Strolling through the streets of Trastevere" ->
"Trastevere". Display only; the stored title is never changed.
"""

import re

# A run of capitalised words, allowing the small joining words found inside names.
NAME = r"[A-Z][\w'’.-]*(?:\s+(?:(?:de'|de|da|di|al|of|the|&)\s+)*[A-Z0-9][\w'’.&-]*)*"
FILLER = r"(?:(?:the|a|an|beautiful|iconic|historic|charming|famous|lively)\s+)*"
# Only titles that open like an activity are shortened; anything else is already a name.
ACTIVITY = re.compile(r"^(?:A |Breakfast|Deep-dish|Dessert|Dinner|Enjoy|Explor|Favorite|Fine dining|High-end|Hiking|"
                      r"Ice cream|Lunch|Relax|Stroll|Supplì|Take|Visit)")
# Tried in this order: what is visited, then where it happens.
PATTERNS = [rf"^(?:Visit|Explore|Exploring|Relaxing in|Hiking in) {FILLER}({NAME})", rf"\b[Vv]isit {FILLER}({NAME})"]
PATTERNS += [rf"\b{word} {FILLER}({NAME})" for word in ("like", "at", "through", "in", "of")]


def place_name(title):
    if ACTIVITY.match(title):
        for pattern in PATTERNS:
            found = re.search(pattern, title)
            if found:
                return found.group(1).rstrip(".")
    name = re.split(r",\s+|\s+\(", title, maxsplit=1)[0]
    return name[:1].upper() + name[1:]
