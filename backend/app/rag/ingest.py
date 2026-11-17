"""Builds the RAG knowledge base: lessons + markdown notes -> chunks -> embeddings -> DB.

Run manually with:  python -m scripts.ingest   (or automatically on startup if empty)
"""

import hashlib
import logging
import re
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.content import loader
from app.llm.base import LLMError, LLMProvider
from app.models import KnowledgeChunk
from app.rag import retriever

log = logging.getLogger("app.rag")

MAX_CHARS = 1200  # ~300 tokens: small enough to be precise, big enough to keep an idea intact


@dataclass
class Doc:
    source: str
    title: str
    lesson_id: str | None
    text: str


def lesson_docs() -> list[Doc]:
    docs = []
    for lesson in loader.lessons():
        parts = [f"# {lesson['title']} ({lesson['chapter']})", lesson["explanation"], f"Summary: {lesson['caption']}"]
        if wb := lesson.get("whiteboard"):
            lines = [re.sub(r"==|\[\[|\]\]", "", line) for line in wb["lines"] if line]
            parts.append("Key points:\n" + "\n".join(lines))
        if code := lesson.get("code"):
            parts.append(f"Example code:\n```python\n{code['source']}\n```\nOutput:\n" + "\n".join(code["output"]))
            parts.append(code["outputExplanation"])
        parts.append(f"Quiz: {lesson['quiz']['question']} Answer: {lesson['quiz']['options'][lesson['quiz']['answer']]}")
        docs.append(Doc(f"lesson:{lesson['id']}", lesson["title"], lesson["id"], "\n\n".join(parts)))
    return docs


def note_docs() -> list[Doc]:
    docs = []
    for slug, text in loader.notes():
        # split notes on "## " headings so each chunk is one self-contained idea
        title = text.splitlines()[0].lstrip("# ").strip()
        for section in re.split(r"\n(?=## )", text):
            heading = section.strip().splitlines()[0].lstrip("# ").strip()
            docs.append(Doc(f"note:{slug}", f"{title}: {heading}" if heading != title else title, None, section.strip()))
    return docs


def chunk(doc: Doc) -> list[Doc]:
    """Paragraph-aware chunking: never splits inside a paragraph or a code block."""
    if len(doc.text) <= MAX_CHARS:
        return [doc]
    # split on blank lines, then glue back any pieces that fall inside a ``` code fence
    blocks: list[str] = []
    for piece in doc.text.split("\n\n"):
        if blocks and blocks[-1].count("```") % 2 == 1:
            blocks[-1] += "\n\n" + piece
        else:
            blocks.append(piece)
    chunks, current = [], ""
    for b in blocks:
        if current and len(current) + len(b) > MAX_CHARS:
            chunks.append(current)
            current = b
        else:
            current = f"{current}\n\n{b}" if current else b
    if current:
        chunks.append(current)
    header = doc.text.splitlines()[0]
    return [Doc(doc.source, doc.title, doc.lesson_id, c if i == 0 else f"{header}\n\n{c}") for i, c in enumerate(chunks)]


def _fingerprint(texts: list[str]) -> str:
    return hashlib.sha256("\x1e".join(texts).encode()).hexdigest()


async def ingest(db: Session, llm: LLMProvider, *, force: bool = False) -> int:
    docs = [c for d in lesson_docs() + note_docs() for c in chunk(d)]
    if not force and db.scalar(select(func.count(KnowledgeChunk.id))):
        embedded = db.scalar(select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.embedding.is_not(None)))
        stored = list(db.scalars(select(KnowledgeChunk.content).order_by(KnowledgeChunk.id)))
        unchanged = _fingerprint(stored) == _fingerprint([d.text for d in docs])
        # Already built, unless the lessons were edited since, or an earlier run had to skip
        # embeddings (e.g. key missing) and now they're available.
        if unchanged and (embedded or not llm.supports_embeddings):
            return 0

    vectors: list[list[float] | None] = [None] * len(docs)
    embed_model = None
    if llm.supports_embeddings:
        try:
            vectors = await llm.embed([d.text for d in docs], task="document")
            embed_model = getattr(llm, "embed_model", llm.name)
        except LLMError as e:  # still usable: retrieval falls back to keyword search
            log.warning("embedding failed, storing chunks without vectors", extra={"fields": {"error": str(e)}})

    db.execute(delete(KnowledgeChunk))
    db.add_all(
        KnowledgeChunk(
            source=d.source, title=d.title, lesson_id=d.lesson_id, content=d.text, embedding=v, embed_model=embed_model
        )
        for d, v in zip(docs, vectors, strict=True)
    )
    db.commit()
    retriever.invalidate_cache()
    log.info("knowledge base ingested", extra={"fields": {"chunks": len(docs), "embedded": embed_model is not None}})
    return len(docs)
