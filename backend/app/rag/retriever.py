"""Hybrid retrieval = dense vectors (semantic) + BM25 (exact keywords), merged with
Reciprocal Rank Fusion.

Why hybrid? Embeddings understand "how do I repeat code" ~ loops, but BM25 is better at
exact tokens like `ZeroDivisionError` or `append`. RRF combines both rankings without
having to calibrate their scores against each other.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.llm.base import LLMError, LLMProvider
from app.models import KnowledgeChunk

_TOKEN = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*|\d+")
_STOP = set(
    [
        "the",
        "a",
        "an",
        "is",
        "are",
        "to",
        "of",
        "in",
        "and",
        "or",
        "for",
        "on",
        "with",
        "what",
        "how",
        "why",
        "do",
        "does",
        "i",
        "you",
        "it",
        "this",
        "that",
        "be",
        "can",
        "my",
        "me",
    ]
)
RRF_K = 60


@dataclass
class Hit:
    id: int
    source: str
    title: str
    lesson_id: str | None
    content: str
    score: float


def tokenize(s: str) -> list[str]:
    return [t for t in (w.lower() for w in _TOKEN.findall(s)) if t not in _STOP]


class _BM25:
    def __init__(self, chunks: list[KnowledgeChunk], k1: float = 1.4, b: float = 0.75):
        self.chunks = chunks
        self.docs = [Counter(tokenize(f"{c.title} {c.content}")) for c in chunks]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lens) / max(len(self.lens), 1)
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def rank(self, query: str, k: int) -> list[tuple[int, float]]:
        q = tokenize(query)
        scores = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in q:
                if t in d:
                    tf = d[t]
                    s += self.idf[t] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.lens[i] / self.avg))
            if s > 0:
                scores.append((i, s))
        return sorted(scores, key=lambda x: -x[1])[:k]


_cache: dict = {}


def invalidate_cache() -> None:
    _cache.clear()


def _load(db: Session) -> tuple[list[KnowledgeChunk], _BM25]:
    if "bm25" not in _cache:
        chunks = list(db.scalars(select(KnowledgeChunk).order_by(KnowledgeChunk.id)))
        _cache["chunks"], _cache["bm25"] = chunks, _BM25(chunks)
    return _cache["chunks"], _cache["bm25"]


def _dense(db: Session, chunks: list[KnowledgeChunk], qvec: list[float], k: int) -> list[int]:
    """Returns indices into `chunks`, best first."""
    pos = {c.id: i for i, c in enumerate(chunks)}
    if get_settings().is_postgres:
        # pgvector: `<=>` is cosine distance, served by the HNSW index
        rows = db.execute(
            text(
                "SELECT id FROM knowledge_chunks WHERE embedding IS NOT NULL ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"
            ),
            {"q": "[" + ",".join(f"{x:.6f}" for x in qvec) + "]", "k": k},
        )
        return [pos[r.id] for r in rows if r.id in pos]
    # SQLite/dev: brute-force dot product (vectors are unit length, so dot == cosine)
    sims = [(i, sum(a * b for a, b in zip(c.embedding, qvec, strict=False))) for i, c in enumerate(chunks) if c.embedding]
    return [i for i, _ in sorted(sims, key=lambda x: -x[1])[:k]]


async def search(db: Session, llm: LLMProvider, query: str, *, k: int = 4, lesson_id: str | None = None) -> list[Hit]:
    chunks, bm25 = _load(db)
    if not chunks:
        return []
    depth = max(k * 4, 12)
    rankings: list[list[int]] = [[i for i, _ in bm25.rank(query, depth)]]

    if llm.supports_embeddings and any(c.embedding for c in chunks):
        try:
            qvec = (await llm.embed([query], task="query"))[0]
            rankings.append(_dense(db, chunks, qvec, depth))
        except LLMError:
            pass  # degrade gracefully to keyword-only

    fused: dict[int, float] = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking):
            fused[idx] = fused.get(idx, 0.0) + 1.0 / (RRF_K + rank + 1)
    # small boost for the lesson the student is currently studying
    if lesson_id:
        for idx in fused:
            if chunks[idx].lesson_id == lesson_id:
                fused[idx] *= 1.25

    # Merge chunks of the same document into one citation, so the student never sees
    # "[1] Loops  [2] Loops", and the model gets the pieces in their original order.
    groups: dict[tuple[str, str], list[tuple[int, float]]] = {}
    for idx, score in sorted(fused.items(), key=lambda x: -x[1]):
        key = (chunks[idx].source, chunks[idx].title)
        if key in groups or len(groups) < k:
            groups.setdefault(key, []).append((idx, score))
    hits = []
    for members in groups.values():
        members.sort(key=lambda m: m[0])
        first = chunks[members[0][0]]
        content = "\n\n".join(chunks[i].content for i, _ in members[:3])
        hits.append(Hit(first.id, first.source, first.title, first.lesson_id, content, round(max(s for _, s in members), 5)))
    return sorted(hits, key=lambda h: -h.score)
