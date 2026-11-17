from app.db import SessionLocal
from app.llm.factory import get_llm
from app.models import ChatLog
from app.rag import retriever
from app.rag.ingest import Doc, chunk, lesson_docs
from tests.conftest import parse_sse


async def test_hybrid_retrieval_finds_relevant_lesson(client):
    with SessionLocal() as db:
        hits = await retriever.search(db, get_llm(), "How do I repeat code with a while loop?", k=3)
    assert hits and any(h.lesson_id == "loops" for h in hits)


async def test_keyword_retrieval_for_exact_error_names(client):
    with SessionLocal() as db:
        hits = await retriever.search(db, get_llm(), "ZeroDivisionError", k=3)
    assert any("ZeroDivisionError" in h.content for h in hits)


def test_chunking_keeps_code_fences_intact():
    code = "```python\n" + "\n\n".join(f"print({i})" for i in range(200)) + "\n```"
    pieces = chunk(Doc("x", "T", None, "# T\n\n" + "intro " * 50 + "\n\n" + code))
    for p in pieces:
        assert p.text.count("```") % 2 == 0


def test_every_lesson_becomes_a_document():
    assert len(lesson_docs()) == 22


def test_chat_stream_sse_contract(client, auth):
    r = client.post("/api/chat/stream", headers=auth, json={"message": "what is a for loop?", "lesson_id": "loops"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    kinds = [e for e, _ in events]
    assert kinds[0] == "sources" and kinds[-1] == "done" and "token" in kinds
    assert events[0][1]["sources"], "RAG should attach sources"
    answer = "".join(d["t"] for e, d in events if e == "token")
    assert "for loop" in answer

    msg_id = events[-1][1]["message_id"]
    assert client.post(f"/api/chat/{msg_id}/feedback", headers=auth, json={"rating": 1}).status_code == 204
    with SessionLocal() as db:
        log = db.get(ChatLog, msg_id)
        assert log.rating == 1 and log.source_ids and log.provider == "mock"


def test_chat_rejects_empty_message(client, auth):
    assert client.post("/api/chat/stream", headers=auth, json={"message": ""}).status_code == 422


def test_feedback_on_someone_elses_message(client, auth):
    assert client.post("/api/chat/999999/feedback", headers=auth, json={"rating": -1}).status_code == 404


async def test_citations_are_unique_per_document(client):
    with SessionLocal() as db:
        hits = await retriever.search(db, get_llm(), "for loop while loop range example", k=4, lesson_id="loops")
    keys = [(h.source, h.title) for h in hits]
    assert len(keys) == len(set(keys))
