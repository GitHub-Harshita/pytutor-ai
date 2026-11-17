"""RAG tutor: retrieve course context -> build grounded prompt -> stream answer -> log it."""

import json
import logging
import time
from collections.abc import AsyncIterator

from app.content import loader
from app.core.config import get_settings
from app.db import SessionLocal
from app.llm.base import DashFilter, LLMError, LLMProvider, Message
from app.models import ChatLog, User
from app.prompts import MODE_INSTRUCTIONS, TUTOR_SYSTEM
from app.rag import retriever
from app.schemas import ChatIn, SourceOut

log = logging.getLogger("app.tutor")


def build_system_prompt(user: User, lesson: dict | None, hits: list[retriever.Hit], mode: str) -> str:
    lesson_line = f'The student is currently studying the lesson: "{lesson["title"]}".' if lesson else ""
    student_line = f"The student's name is {user.name}." if user.name and user.name.lower() != "guest" else ""
    system = TUTOR_SYSTEM.format(lesson_line=lesson_line, student_line=student_line).strip()
    if extra := MODE_INSTRUCTIONS.get(mode):
        system += f"\n\nTask for this reply: {extra}"
    if hits:
        ctx = "\n\n".join(f"[{i}] ({h.title})\n{h.content}" for i, h in enumerate(hits, 1))
        system += f"\n\n<context>\n{ctx}\n</context>"
    return system


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_answer(llm: LLMProvider, user: User, body: ChatIn) -> AsyncIterator[str]:
    """Yields Server-Sent Events: `sources` once, then many `token`, then `done` (or `error`).

    Opens its own DB sessions: a streaming response outlives the request-scoped session.
    """
    s = get_settings()
    started = time.perf_counter()
    lesson = loader.get_lesson(body.lesson_id)
    message = body.message.strip()[: s.max_message_chars]

    query = message
    if body.mode != "chat" and lesson:
        query = f"{lesson['title']} {message}"
    with SessionLocal() as db:
        hits = await retriever.search(db, llm, query, k=s.rag_top_k, lesson_id=body.lesson_id)

    sources = [
        SourceOut(index=i, title=h.title, source=h.source, lesson_id=h.lesson_id, snippet=h.content[:220]).model_dump()
        for i, h in enumerate(hits, 1)
    ]
    yield sse("sources", {"sources": sources})

    history = [Message(t.role, t.content[: s.max_message_chars]) for t in body.history[-s.max_history_turns * 2 :]]
    messages = history + [Message("user", message)]
    system = build_system_prompt(user, lesson, hits, body.mode)

    answer_parts: list[str] = []
    first_token_ms = None
    try:
        dashes = DashFilter()
        async for raw_piece in llm.stream_chat(system, messages):
            if first_token_ms is None:
                first_token_ms = int((time.perf_counter() - started) * 1000)
            piece = dashes.feed(raw_piece)
            if piece:
                answer_parts.append(piece)
                yield sse("token", {"t": piece})
        tail = dashes.flush()
        if tail:
            answer_parts.append(tail)
            yield sse("token", {"t": tail})
    except LLMError as e:
        log.warning("llm stream failed", extra={"fields": {"error": str(e)}})
        yield sse("error", {"message": "Ms. Aanya is having trouble reaching the AI service. Please try again in a moment."})
        return

    latency = int((time.perf_counter() - started) * 1000)
    with SessionLocal() as log_db:
        entry = ChatLog(
            user_id=user.id,
            lesson_id=body.lesson_id,
            mode=body.mode,
            question=message,
            answer="".join(answer_parts),
            provider=llm.name,
            model=llm.chat_model,
            source_ids=[h.id for h in hits],
            latency_ms=latency,
        )
        log_db.add(entry)
        log_db.commit()
        log_id = entry.id
    log.info(
        "tutor.answer",
        extra={
            "fields": {
                "provider": llm.name,
                "model": llm.chat_model,
                "latency_ms": latency,
                "ttft_ms": first_token_ms,
                "sources": len(hits),
                "mode": body.mode,
            }
        },
    )
    yield sse("done", {"message_id": log_id, "latency_ms": latency})
