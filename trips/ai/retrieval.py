"""
Semantic search over TakeOff's destination guides (the retrieval half of "Ask about this trip").

The guides live in `knowledge/destination_guides.md`, one document per city. They are split the way that worked
best in our A8 experiments: section-aware ("hybrid") chunks of at most AI_ASK_CHUNK_WORDS words (60), cut only at
sentence ends and never across paragraphs, each prefixed with its city and topic ("Kyoto, Japan / Getting there and
around: ..."), so a chunk that never names its city still carries it. Whole-paragraph chunks hid facts that sit at
the end of a mixed-topic paragraph (A8, Venice flooding), which is why the size is capped.

The embedding model loads once, the first time someone asks a question, and the chunk vectors are computed at the
same time and kept in memory (60 chunks take well under a second to search). Weights come from the Hugging Face Hub
and are cached on disk by `sentence-transformers`; nothing is written to the project folder.
"""

import hashlib
import os
import re
import threading
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from django.conf import settings

GUIDES_PATH = Path(__file__).resolve().parent / "knowledge" / "destination_guides.md"

# BGE models expect this instruction in front of short search queries (from the model card); others need none.
QUERY_PREFIXES = {"bge": "Represent this sentence for searching relevant passages: "}

# A photo is one block in the guide: the image line, then "Photo: AUTHOR, LICENSE, SOURCE URL" right under it.
_PHOTO = re.compile(r"!\[(?P<alt>[^\]]*)\]\([^)]*/(?P<file>[^/)]+)\) Photo: (?P<author>.*), (?P<license>[^,]+), (?P<source>https?://\S+)")

_ABBREV = re.compile(r"\b(St|Mt|Dr|Mr|Mrs|Ms|vs|approx|e\.g|i\.e)\.", re.I)

_lock = threading.Lock()
_index = {}


class SearchUnavailable(Exception):
    """The embedding model is switched off or could not be loaded."""


def sentences(text):
    """Split text into sentences on . ! ? followed by a capital, keeping abbreviations such as 'St.' intact."""
    protected = _ABBREV.sub(lambda m: m.group(0).replace(".", "<DOT>"), text)
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"])', protected)
    return [p.replace("<DOT>", ".").strip() for p in parts if p.strip()]


def split_paragraph(text, max_words):
    """Whole sentences grouped into pieces of at most max_words words (0 keeps the paragraph whole)."""
    if not max_words:
        return [text]
    pieces, current = [], []
    for sentence in sentences(text):
        if current and len(" ".join(current + [sentence]).split()) > max_words:
            pieces.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        pieces.append(" ".join(current))
    return pieces


def _blocks(path):
    """The guide's blank-line separated blocks, each joined onto one line."""
    return [" ".join(block.split()) for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8"))]


def load_chunks(path=GUIDES_PATH, max_words=None):
    """
    Parse the guides into hybrid chunks.

    `## City, Country` starts a document, `### Topic` a section, and each blank-line separated paragraph is cut into
    chunks of whole sentences: {"id", "city", "topic", "text", "body"}. `text` (what gets embedded) carries the
    "City, Country / Topic:" header; `body` is the chunk's own sentences, for display. Ids look like "kyoto-1.2"
    (second chunk of the first Kyoto paragraph).
    """
    max_words = settings.AI_ASK_CHUNK_WORDS if max_words is None else max_words
    chunks, city, topic, counter = [], None, None, defaultdict(int)
    for block in _blocks(path):
        if block.startswith("## "):
            city = block[3:]
            continue
        if block.startswith("### "):
            topic = block[4:]
            continue
        if not block or block.startswith(("# ", "![")) or city is None:  # "![" is a photo, not guide text
            continue
        key = re.sub(r"[^a-z]+", "-", city.split(",")[0].lower()).strip("-")
        counter[key] += 1
        for part, piece in enumerate(split_paragraph(block, max_words), 1):
            chunks.append({
                "id": f"{key}-{counter[key]}.{part}", "city": city, "topic": topic,
                "text": f"{city} / {topic}: {piece}", "body": piece,
            })
    return chunks


def guide_cities():
    """The 'City, Country' names that have a guide."""
    return sorted({c["city"] for c in load_chunks(max_words=0)})


def guide_photos(path=GUIDES_PATH):
    """Each city's photos as listed in the guide: {"City, Country": [{file, alt, author, license, source}, ...]}."""
    photos, city = {}, None
    for block in _blocks(path):
        if block.startswith("## "):
            city = block[3:]
        match = _PHOTO.fullmatch(block)
        if match and city:
            photos.setdefault(city, []).append({k: match[k] for k in ("file", "alt", "author", "license", "source")})
    return photos


@lru_cache(maxsize=1)
def city_photos():
    """guide_photos() of the real guide, read once per process (restart the server after editing the guide)."""
    return guide_photos()


def guide_notes(name, country, max_words=150):
    """
    A short extract of one city's guide for the day-plan prompt: sights first, then neighborhoods and food, whole
    sentences only, at most `max_words` words. '' when the city has no guide.
    """
    chunks = [c for c in load_chunks(max_words=0) if c["city"] == f"{name}, {country}"]
    kept, used = [], 0
    for word in ("sights", "neighborhood", "food"):
        for chunk in (c for c in chunks if word in c["topic"].lower()):
            for sentence in sentences(chunk["body"]):
                size = len(sentence.split())
                if used + size <= max_words and sentence not in kept and "TakeOff" not in sentence:
                    kept.append(sentence)
                    used += size
    return " ".join(kept)


def _pick_device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _load_embedder(name):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name, device=_pick_device())


def _encode(embedder, texts):
    vectors = embedder.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vectors, dtype=np.float32)


def _fingerprint(model_name, texts):
    """Changes when the embedding model or any guide text changes, which makes a saved file out of date."""
    return hashlib.sha1("\n".join([model_name] + texts).encode()).hexdigest()


def _saved_matrix(model_name, texts):
    """The chunk vectors saved by an earlier start, or None when there is no file or it is out of date."""
    path = settings.AI_EMBEDDINGS_FILE
    if not path or not os.path.exists(path):
        return None
    try:
        fingerprint = _fingerprint(model_name, texts)
        with np.load(path, allow_pickle=False) as saved:
            return saved["matrix"] if str(saved["fingerprint"]) == fingerprint else None
    except Exception:  # damaged or unreadable file: just embed again
        return None


def _save_matrix(model_name, texts, matrix):
    """Save the chunk vectors so the next start can skip embedding. Failing to save is not an error."""
    path = settings.AI_EMBEDDINGS_FILE
    if not path:
        return
    try:
        fingerprint = _fingerprint(model_name, texts)
        temp = path + ".tmp.npz"   # write beside the file, then swap, so a crash never leaves half a file
        np.savez(temp, fingerprint=np.array(fingerprint), matrix=matrix)
        os.replace(temp, path)
    except OSError:
        pass


def preload():
    """Load the embedding model and the guide vectors now (at server start) instead of on the first question."""
    _get_index()


def _get_index():
    """Load the embedding model and embed every chunk, once per process (and again only if the settings change)."""
    if not settings.AI_LOCAL_ENABLED:
        raise SearchUnavailable("The travel guide search is switched off on this server.")
    key = (settings.AI_EMBEDDING_MODEL, settings.AI_ASK_CHUNK_WORDS)
    with _lock:
        if _index.get("key") != key:
            try:
                embedder = _index["embedder"] if _index.get("model") == key[0] else _load_embedder(key[0])
                chunks = load_chunks()
                texts = [c["text"] for c in chunks]
                matrix = _saved_matrix(key[0], texts)
                if matrix is None:
                    matrix = _encode(embedder, texts)
                    _save_matrix(key[0], texts, matrix)
            except Exception as exc:  # missing package, no network on first run, out of memory...
                raise SearchUnavailable(f"The travel guide search could not be loaded: {exc}") from exc
            prefix = next((p for name, p in QUERY_PREFIXES.items() if name in key[0].lower()), "")
            _index.clear()
            _index.update(key=key, model=key[0], embedder=embedder, chunks=chunks, matrix=matrix, prefix=prefix)
    return _index


def search(query, cities=None, k=None, min_score=None):
    """
    The top-k guide chunks for `query`, best first, each with a cosine `score`.

    `cities` limits the search to those 'City, Country' documents (a trip's own stops). Chunks scoring below
    `min_score` are dropped, so an off-topic question returns an empty list instead of the least-bad paragraphs.
    """
    k = k or settings.AI_ASK_TOP_K
    min_score = settings.AI_ASK_MIN_SCORE if min_score is None else min_score
    index = _get_index()
    allowed = [i for i, c in enumerate(index["chunks"]) if cities is None or c["city"] in cities]
    if not allowed:
        return []
    query_vector = _encode(index["embedder"], [index["prefix"] + query])[0]
    scores = index["matrix"][allowed] @ query_vector
    order = np.argsort(-scores)[:k]
    return [
        dict(index["chunks"][allowed[i]], score=round(float(scores[i]), 3))
        for i in order if scores[i] >= min_score
    ]
