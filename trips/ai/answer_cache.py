"""
Saved Ask answers, so the same question about the same cities is answered at once.

The key holds a fingerprint of the guides, the code that checks answers and the Ask settings. Change any of them and
the key changes, so an old answer is never shown again; it simply expires. Only a hash of the question is in the key.
Kept in Django's database cache, which the app already uses for its hourly limits.
"""

import hashlib
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.core.cache import cache

HERE = Path(__file__).resolve().parent
FILES = [HERE / "knowledge" / "destination_guides.md", HERE / "ask.py", HERE / "retrieval.py", HERE / "guardrails.py"]
SETTINGS = ["AI_ASK_TOP_K", "AI_ASK_CHUNK_WORDS", "AI_ASK_MIN_SCORE", "AI_ASK_MAX_NEW_TOKENS", "AI_LOCAL_MODEL",
            "AI_EMBEDDING_MODEL", "AI_ASK_GEMINI_FALLBACK", "AI_API_MODEL"]
KEEP_SECONDS = 30 * 24 * 3600
SAVED_STATUSES = {"answered", "not_covered", "no_match"}   # not failures: those may work next time


@lru_cache(maxsize=1)
def fingerprint():
    """One hash of the files above, read once per server start (they only change with a new release)."""
    digest = hashlib.sha256()
    for path in FILES:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def key(cities, question):
    cleaned = " ".join(question.lower().split()).rstrip(" ?!.")
    parts = [fingerprint(), *(str(getattr(settings, name)) for name in SETTINGS), *sorted(cities), cleaned]
    return "ask-answer-" + hashlib.sha256("\n".join(parts).encode()).hexdigest()


def get(cities, question):
    """The saved result, marked saved=True, or None."""
    result = cache.get(key(cities, question))
    return dict(result, saved=True, search_ms=0, generate_s=0.0) if result else None


def put(cities, question, result):
    if result["status"] in SAVED_STATUSES:
        cache.set(key(cities, question), result, KEEP_SECONDS)
