"""
"Why this" and "Watch out" for a drafted pick.

Nothing here asks a model: "Why this" is the sentence of the city's guide that mentions the place, and "Watch out"
comes from simple checks (a name the guide does not have, an outdoor plan in a cold month, a booking or closing
note in the guide). It is a rough aid: names are found by their capital letters, as in the Ask warning.
"""

import re

from . import ask, retrieval

COLD_MONTHS = {11, 12, 1, 2, 3}   # every city offered is in the northern hemisphere
_OUTDOOR = re.compile(r"\b(beach|swim\w*|hik\w+|boat|cruise|kayak\w*|picnic|ferris)\b", re.IGNORECASE)
_CAUTION = re.compile(r"\b(book|closed|closes|sell out|reservation)\b", re.IGNORECASE)


def city_sentences(name, country):
    """Every sentence of the city's guide, in order ([] when there is no guide)."""
    return [s for c in retrieval.load_chunks(max_words=0) if c["city"] == f"{name}, {country}"
            for s in retrieval.sentences(c["body"])]


def _names(title, city):
    """Capitalised names in a pick, without the ordinary words around them and without the city itself."""
    found = []
    for match in ask._NAME_RUN.finditer(title):
        words = match.group().split(" ")
        while words and words[0].lower() in ask._NOT_NAMES:
            words = words[1:]
        name = " ".join(words)
        if name and name.lower() != city.lower():
            found.append(name)
    return found


def pick_notes(title, city, country, day, sentences=None):
    """(why, watch_out) for one pick on `day`; either may be ''."""
    sentences = city_sentences(city, country) if sentences is None else sentences
    if not sentences:
        return "", ""
    why, cautions = "", []
    for name in _names(title, city):
        about = [s for s in sentences if re.search(rf"\b{re.escape(name)}\b", s, re.IGNORECASE)]
        why = why or next((s for s in about if not _CAUTION.search(s)), "")
        cautions += [s for s in about if _CAUTION.search(s) and s not in cautions]
    unknown = ask.unsupported_names(title, " ".join([*sentences, city, country]))
    if unknown:
        cautions.insert(0, f"Not in our {city} guide: {', '.join(unknown)}. Check before you go.")
    if day.month in COLD_MONTHS and _OUTDOOR.search(title):
        cautions.append(f"Outdoor plan in {day:%B}: check the weather and that it is running.")
    return why, " ".join(cautions[:2])
