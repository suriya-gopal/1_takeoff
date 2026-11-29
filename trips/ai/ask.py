"""
"Ask about this trip": answer a traveler's question from TakeOff's destination guides.

Flow: clean the question → stop if it names something the city's guide never mentions → find the matching guide
paragraphs for the trip's own cities (retrieval.py) → build one prompt with the paragraphs as numbered sources →
generate with the on-device model that already writes day-by-day drafts (model.py) → remove every sentence the
guide does not back up → return what is left together with its sources.

When generation fails or times out, the sources are still returned, so the member gets the relevant guide text
instead of an error page.
"""

import re
import time

from django.conf import settings

from . import guardrails, model, remote, retrieval

MAX_QUESTION_LENGTH = 300
MAX_ANSWER_LENGTH = 700

# The grounded prompt from A8 round 2: forbid added facts, keep the model on the question's city.
SYSTEM_PROMPT = (
    "You are {site}'s travel assistant. Answer the traveler's question using only facts stated in the numbered "
    "context below. Do not add prices, times, places or tips that are not in the context. "
    "Each passage starts with the city it is about; use only passages about the city in the question. "
    "If the context does not contain the answer, say that you do not know. "
    "Answer in two or three sentences."
)

_DONT_KNOW = re.compile(r"(do not|don't) know|not (mentioned|provided|available|in the context)", re.I)
_ECHO = re.compile(r"^\s*(context|question|sources?)\s*:", re.I | re.M)


class AskFailed(Exception):
    """Nothing useful could be produced for this question."""


def check_question(value):
    """Return the cleaned question, or raise guardrails.InvalidRequest with a message for the member."""
    raw = value or ""
    if len(raw) > MAX_QUESTION_LENGTH * 2:
        raise guardrails.InvalidRequest("Please keep your question under 300 characters.")
    text = guardrails.clean_text(raw, MAX_QUESTION_LENGTH)
    if len(re.findall(r"[A-Za-z]", text)) < 3:
        raise guardrails.InvalidRequest("Please type a question, for example: what should I eat in Lisbon?")
    if any(phrase in text.lower() for phrase in guardrails.BLOCKED_PHRASES):
        raise guardrails.InvalidRequest("Please ask a travel question in plain words.")
    return text


def trip_cities(trip):
    """'City, Country' names of the trip's stops, in route order and without repeats."""
    return list(dict.fromkeys(
        f"{s.destination.name}, {s.destination.country}" for s in trip.stops.select_related("destination")
    ))


def build_messages(question, sources):
    """Best passage last, directly before the question: small models weigh the most recent text most (A8)."""
    context = "\n\n".join(f"[{i + 1}] {s['text']}" for i, s in enumerate(reversed(sources)))
    return [
        {"role": "system", "content": SYSTEM_PROMPT.format(site=settings.SITE_NAME)},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
    ]


def numbers(text):
    return set(re.findall(r"\d+(?:[.,]\d+)?", text))


# Capitalised words that start sentences or phrases but are not names.
_NOT_NAMES = frozenset("""a an and are as at but by can consider do for from head however if in is it its many most
    near no not of on one or our so some the their then there these they this those to try visit walk we when where
    while with yes you your also another enjoy take eat see go i will would should could does did how what which who
    why has have may might shall must am was were been tell please let any if
    explore relax stroll discover spend tour start end head check dine sample wander climb browse admire shop dinner
    lunch breakfast morning afternoon evening free early late catch ride picnic hike italian american european
    japanese portuguese icelandic""".split())
# Capitalised words, allowing apostrophes, hyphens, accents and short joiners ("Campo de' Fiori").
_CAPITALISED = r"[A-ZÀ-Þ][\w'’-]*"
_NAME_RUN = re.compile(rf"{_CAPITALISED}(?: (?:(?:de|da|di|del|la|le)['’]? )?{_CAPITALISED})*")


def _words(text):
    return {w.removesuffix("'s").strip("'-") for w in re.findall(r"[\w'-]+", text.lower().replace("’", "'"))}


def unsupported_names(reply, known):
    """
    Names in `reply` that `known` (the guide passages, the question and the city names) never mentions.

    A rough check by capital letters, not real name recognition: a single capitalised word that opens a sentence
    is skipped (it is usually ordinary English), and a name written in lower case is missed.
    """
    seen, found = _words(known), []
    reply = re.sub(r"\b(?:[A-Z]\.){2,}", "", reply or "")   # "D.C.", "U.S.": initials, not names
    for match in _NAME_RUN.finditer(reply):
        words = match.group().split(" ")
        before = reply[:match.start()].rstrip()
        opens_sentence = not before or before[-1] in ".!?:"
        while words and words[0].lower() in _NOT_NAMES:
            words = words[1:]
        if not words or (opens_sentence and match.group() == words[0]):  # one ordinary-looking opening word
            continue
        name = " ".join(words).removesuffix("'s").removesuffix("’s").rstrip("'’-")
        if _words(name) - seen - _NOT_NAMES and name not in found:
            found.append(name)
    return found


_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), 1)}
_CALENDAR = frozenset("""january february march april may june july august september october november december
    monday tuesday wednesday thursday friday saturday sunday mondays tuesdays wednesdays thursdays fridays saturdays
    sundays christmas easter""".split())
# A sentence starting like this talks about the one before it, so it goes when that one is removed.
_REFERS_BACK = re.compile(r"^(it|its|they|these|this|those|both|there|another|alternatively|also|each|here)\b", re.I)


# Adding city names lifts every question's score, off-topic ones too (the highest tried reached 0.51), so the second
# search needs more than the first one's 0.50.
RETRY_MIN_SCORE = 0.55


def guide_text(cities):
    """Everything the guides say about `cities` ('City, Country' strings)."""
    return " ".join(c["text"] for c in retrieval.load_chunks(max_words=0) if c["city"] in set(cities))


def unknown_in_question(question, known):
    """Names the traveler asks about that the guide never mentions (months and weekdays aside)."""
    return [n for n in unsupported_names(question, known) if _words(n) - _CALENDAR - _words(known)]


# Where a second claim with its own subject begins: ", or they can ...", "; you can also ...".
_SECOND_CLAIM = re.compile(r"(?:[,;] (?:or|and|while|whereas|alternatively,?)|;) (?=(?:they|you|travell?ers|visitors)\b)")


def first_claim(sentence, unsupported):
    """
    The part of `sentence` before a second claim, when that part is long enough and `unsupported(part)` finds nothing
    in it; otherwise ''. "either" is dropped because its "or" has gone.
    """
    for match in _SECOND_CLAIM.finditer(sentence):
        head = re.sub(r"\beither ", "", sentence[:match.start()]).rstrip(" ,;")
        if len(head.split()) >= 8 and not unsupported(head):
            return head + "."
    return ""


def grounded(reply, known):
    """
    (kept text, removed names and numbers): drop each sentence holding a name or number that `known` lacks, and any
    sentence straight after it that only points back at it. When the first sentence goes, nothing is kept: it
    carries the answer, and what follows can say the opposite without it. A rough rail: a wrong claim made entirely of words the
    guide does use still gets through.
    """
    known_numbers = numbers(known) | {_NUMBER_WORDS[w] for w in _words(known) if w in _NUMBER_WORDS}
    kept, removed, dropped_last, lost_first = [], [], False, False
    def unsupported(text):
        return sorted(numbers(text) - known_numbers) + unsupported_names(text, known)

    for index, sentence in enumerate(retrieval.sentences(reply)):
        bad = unsupported(sentence)
        dropped_last = bool(bad) or (dropped_last and bool(_REFERS_BACK.match(sentence)))
        trimmed = first_claim(sentence, unsupported) if bad else ""
        lost_first = lost_first or (index == 0 and dropped_last and not trimmed)
        if trimmed or not dropped_last:
            kept.append(trimmed or sentence)
        removed += [item for item in bad if item not in removed]
    return "" if lost_first else " ".join(kept), removed


def clean_answer(text):
    """Keep the reply's first part, drop echoed prompt sections, trim at a sentence end. '' if unusable."""
    text = _ECHO.split(text or "")[0]
    text = " ".join(text.split())
    if len(text) > MAX_ANSWER_LENGTH:
        cut = text[:MAX_ANSWER_LENGTH]
        text = cut[:cut.rfind(". ") + 1] if ". " in cut else cut
    return text if len(re.findall(r"[A-Za-z]", text)) >= 3 else ""


def answer_question(trip, question):
    """Answer `question` using the guides for the trip's own cities (see answer_for_cities)."""
    return answer_for_cities(trip_cities(trip), question)


def _gemini_reply(messages):
    try:
        return clean_answer(remote.chat_text(messages))
    except (remote.ApiFailed, remote.ApiNotConfigured):
        return ""


def answer_for_cities(trip_city_names, question):
    """
    Answer `question` from the guides of `trip_city_names` ('City, Country' strings). Returns a dict:

    answer: text ('' when there is nothing safe to say), sources: the guide chunks used, status: one of
    "answered", "no_match" (nothing relevant in the guides), "not_covered" (the guides do not back up an answer),
    "no_guides" (none of the trip's cities has a guide), "sources_only" (the model failed, sources still shown);
    unsupported: numbers and names in the answer that the shown passages do not contain; removed: those the whole
    guide does not contain, whose sentences were taken out; unknown: names in the question the guide never mentions;
    search_ms and generate_s for timing.
    """
    cities = [c for c in trip_city_names if c in set(retrieval.guide_cities())]
    result = {"answer": "", "sources": [], "status": "", "unsupported": [], "search_ms": 0, "generate_s": 0.0,
              "cities": cities, "said_unknown": False, "reason": "", "removed": [], "unknown": [], "runtime": "local"}
    if not cities:
        result["status"] = "no_guides"
        return result

    guide = " ".join([guide_text(cities), *cities])
    result["unknown"] = unknown_in_question(question, guide)
    if result["unknown"]:
        result["status"] = "not_covered"
        return result

    started = time.perf_counter()
    sources = retrieval.search(question, cities=cities)
    if not sources:   # "the airport into the city" names no city: search once more, saying which, with a higher bar
        sources = retrieval.search(f"{question} ({'; '.join(cities)})", cities=cities,
                                   min_score=max(settings.AI_ASK_MIN_SCORE, RETRY_MIN_SCORE))
    result.update(sources=sources, search_ms=round((time.perf_counter() - started) * 1000))
    if not sources:
        result["status"] = "no_match"
        return result

    messages = build_messages(question, sources)
    started = time.perf_counter()
    reply, reason, unavailable = "", "", False
    # Switched off unless AI_ASK_GEMINI_FALLBACK: the same prompt goes to Gemini and its reply passes the same checks.
    use_gemini = settings.AI_ASK_GEMINI_FALLBACK and remote.configured()
    if use_gemini and model.busy():
        reply = _gemini_reply(messages)
        result["runtime"] = "hosted" if reply else "local"
    for attempt in range(0 if reply else 2):   # one retry, with a little randomness, if the first reply is unusable
        try:
            reply = clean_answer(model.generate_text(messages, max_new_tokens=settings.AI_ASK_MAX_NEW_TOKENS,
                                                     sample=attempt > 0))
            reason = "" if reply else "The assistant's reply was not usable."
        except model.ModelUnavailable as exc:   # switched off or could not load: no point retrying
            reply, reason, unavailable = "", str(exc), True
            break
        except Exception:             # generation error: retry once, then fall back to the sources
            reply, reason = "", "The assistant could not write an answer this time."
        if reply:
            break
    if not reply and unavailable and use_gemini:
        reply = _gemini_reply(messages)
        result["runtime"] = "hosted" if reply else "local"
    result["generate_s"] = round(time.perf_counter() - started, 1)

    if not reply:
        result.update(status="sources_only", reason=reason)
        return result
    context = " ".join(s["text"] for s in sources)
    known = " ".join([context, question, *cities])
    said_unknown = bool(_DONT_KNOW.search(reply))
    reply, removed = ("", []) if said_unknown else grounded(reply, f"{guide} {question}")
    result.update(said_unknown=said_unknown, removed=removed)
    if not reply:
        result["status"] = "not_covered"
        return result
    result.update(
        answer=reply, status="answered",
        unsupported=sorted(numbers(reply) - numbers(context) - numbers(question)) + unsupported_names(reply, known),
    )
    return result
