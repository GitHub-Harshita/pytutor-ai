"""Loads the static course content (lessons + practice problems) shipped with the app."""

import json
from functools import lru_cache
from pathlib import Path

CONTENT_DIR = Path(__file__).parent


@lru_cache
def lessons() -> list[dict]:
    return json.loads((CONTENT_DIR / "lessons.json").read_text(encoding="utf-8"))


@lru_cache
def lessons_by_id() -> dict[str, dict]:
    return {lesson["id"]: lesson for lesson in lessons()}


def get_lesson(lesson_id: str | None) -> dict | None:
    if not lesson_id:
        return None
    return lessons_by_id().get(lesson_id)


@lru_cache
def practice() -> list[dict]:
    return json.loads((CONTENT_DIR / "practice.json").read_text(encoding="utf-8"))


def get_problem(problem_id: str) -> dict | None:
    return next((p for p in practice() if p["id"] == problem_id), None)


@lru_cache
def notes() -> list[tuple[str, str]]:
    """Extra knowledge-base notes (markdown) used by RAG: [(slug, text)]."""
    kb = CONTENT_DIR / "kb"
    return [(p.stem, p.read_text(encoding="utf-8")) for p in sorted(kb.glob("*.md"))]


def chapters() -> list[dict]:
    """Syllabus grouped by chapter, in course order."""
    out: list[dict] = []
    for lesson in lessons():
        if not out or out[-1]["title"] != lesson["chapter"]:
            out.append({"title": lesson["chapter"], "lessons": []})
        out[-1]["lessons"].append({"id": lesson["id"], "title": lesson["title"], "kind": lesson["kind"]})
    return out
