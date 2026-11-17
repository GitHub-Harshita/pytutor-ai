"""Offline evaluation of the RAG tutor.

Measures, per question in evals/dataset.jsonl:
  * retrieval: hit@k: did the right lesson/note appear in the top-k chunks? + MRR
  * answer: required keywords present / forbidden ones absent, citation used
  * judge: LLM-as-judge 1-5 scores for correctness, clarity, beginner-friendliness
  * latency: time to first token and total time

Usage (from backend/):
    python -m evals.run_evals                 # uses LLM_PROVIDER from .env
    LLM_PROVIDER=mock python -m evals.run_evals --no-judge   # offline smoke run (CI)

Writes evals/reports/<timestamp>.md and .json so prompt/model changes can be compared over time.
"""

import argparse
import asyncio
import json
import statistics
import time
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from app.content import loader
from app.core.config import get_settings
from app.db import SessionLocal, init_db
from app.llm.base import LLMError, Message
from app.llm.factory import get_llm
from app.models import User
from app.prompts import PROMPT_VERSION
from app.rag import retriever
from app.rag.ingest import ingest
from app.services.tutor import build_system_prompt

HERE = Path(__file__).parent


class Judgement(BaseModel):
    correctness: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    beginner_friendly: int = Field(ge=1, le=5)
    comment: str


JUDGE_SYSTEM = (
    "You are a strict senior Python teacher grading an AI tutor's answer for a beginner. "
    "Score 1-5 each: correctness (technically accurate, no wrong code), clarity, beginner_friendly "
    "(simple words, short, encouraging). An off-topic question answered by politely redirecting to Python is correct."
)


async def run(judge: bool, k: int) -> dict:
    s = get_settings()
    llm = get_llm()
    init_db()
    with SessionLocal() as db:
        await ingest(db, llm)

    cases = [json.loads(line) for line in (HERE / "dataset.jsonl").read_text().splitlines() if line.strip()]
    student = User(id=0, name="Eval Student")
    rows = []
    for case in cases:
        with SessionLocal() as db:
            hits = await retriever.search(db, llm, case["question"], k=k, lesson_id=case.get("lesson_id"))
        sources = [h.source for h in hits]
        expected = case.get("expected_sources", [])
        rank = next((i + 1 for i, src in enumerate(sources) if src in expected), None)

        system = build_system_prompt(student, loader.get_lesson(case.get("lesson_id")), hits, "chat")
        started = time.perf_counter()
        ttft, parts = None, []
        try:
            async for piece in llm.stream_chat(system, [Message("user", case["question"])]):
                ttft = ttft or time.perf_counter() - started
                parts.append(piece)
            error = None
        except LLMError as e:
            error = str(e)
        total = time.perf_counter() - started
        answer = "".join(parts)
        low = answer.lower()

        row = {
            "id": case["id"],
            "retrieval_hit": rank is not None if expected else None,
            "reciprocal_rank": (1 / rank if rank else 0.0) if expected else None,
            "keywords_ok": all(w.lower() in low for w in case.get("must_mention", []))
            and not any(w.lower() in low for w in case.get("must_not_mention", [])),
            "cited": "[1]" in answer or "[2]" in answer,
            "ttft_s": round(ttft or 0, 2),
            "total_s": round(total, 2),
            "error": error,
            "answer_preview": answer[:300],
        }
        if judge and not error:
            try:
                j = await llm.complete_json(
                    JUDGE_SYSTEM, f"Question: {case['question']}\n\nAnswer:\n{answer}", Judgement, fast=False
                )
                row["judge"] = j.model_dump()
            except LLMError as e:
                row["judge_error"] = str(e)
        rows.append(row)
        print(f"{case['id']:<14} hit={row['retrieval_hit']} kw={row['keywords_ok']} cited={row['cited']} {row['total_s']}s")

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(statistics.mean(xs), 3) if xs else None

    judged = [r["judge"] for r in rows if "judge" in r]
    summary = {
        "provider": s.llm_provider,
        "model": llm.chat_model,
        "prompt_version": PROMPT_VERSION,
        "k": k,
        "cases": len(rows),
        "retrieval_hit_rate": mean([float(r["retrieval_hit"]) for r in rows if r["retrieval_hit"] is not None]),
        "mrr": mean([r["reciprocal_rank"] for r in rows]),
        "keyword_pass_rate": mean([float(r["keywords_ok"]) for r in rows]),
        "citation_rate": mean([float(r["cited"]) for r in rows]),
        "avg_ttft_s": mean([r["ttft_s"] for r in rows]),
        "avg_total_s": mean([r["total_s"] for r in rows]),
        "judge_correctness": mean([j["correctness"] for j in judged]),
        "judge_clarity": mean([j["clarity"] for j in judged]),
        "judge_beginner_friendly": mean([j["beginner_friendly"] for j in judged]),
        "errors": sum(1 for r in rows if r["error"]),
    }
    return {"summary": summary, "rows": rows}


def write_report(result: dict) -> Path:
    out_dir = HERE / "reports"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    (out_dir / f"{stamp}.json").write_text(json.dumps(result, indent=2))
    s = result["summary"]
    lines = [f"# Eval report {stamp}", "", "| metric | value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in s.items()]
    lines += ["", "| case | retrieval hit | keywords | cited | total s |", "|---|---|---|---|---|"]
    lines += [
        f"| {r['id']} | {r['retrieval_hit']} | {r['keywords_ok']} | {r['cited']} | {r['total_s']} |" for r in result["rows"]
    ]
    path = out_dir / f"{stamp}.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-judge", action="store_true", help="skip LLM-as-judge scoring")
    parser.add_argument("-k", type=int, default=4, help="chunks retrieved per question")
    parser.add_argument("--min-hit-rate", type=float, default=0.0, help="exit non-zero below this retrieval hit rate (CI gate)")
    args = parser.parse_args()
    result = asyncio.run(run(judge=not args.no_judge, k=args.k))
    path = write_report(result)
    print(json.dumps(result["summary"], indent=2))
    print(f"Report written to {path}")
    hit = result["summary"]["retrieval_hit_rate"] or 0
    if hit < args.min_hit_rate:
        raise SystemExit(f"Retrieval hit rate {hit} is below the gate {args.min_hit_rate}")


if __name__ == "__main__":
    main()
