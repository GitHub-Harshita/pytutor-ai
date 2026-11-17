"""Adaptive quiz generation: difficulty follows the student's mastery; always has a fallback."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.llm.base import LLMError, LLMProvider
from app.models import QuizAttempt
from app.prompts import QUIZ_PROMPT, QUIZ_SYSTEM
from app.rag.ingest import lesson_docs
from app.schemas import QuizOut, QuizQuestion, QuizSet
from app.services.progress import level_for, mastery_for

log = logging.getLogger("app.quiz")


def static_quiz(lesson: dict) -> QuizOut:
    q = lesson["quiz"]
    return QuizOut(
        lesson_id=lesson["id"],
        source="static",
        difficulty="easy",
        questions=[
            QuizQuestion(
                question=q["question"],
                options=q["options"],
                answer_index=q["answer"],
                difficulty="easy",
                explanation=f'The correct answer is "{q["options"][q["answer"]]}". {lesson["caption"]}',
            )
        ],
    )


async def generate(db: Session, llm: LLMProvider, user_id: int, lesson: dict, count: int) -> QuizOut:
    mastery = mastery_for(db, user_id, lesson["id"])
    difficulty = level_for(mastery)
    seen = list(
        db.scalars(
            select(QuizAttempt.question)
            .where(QuizAttempt.user_id == user_id, QuizAttempt.lesson_id == lesson["id"])
            .order_by(QuizAttempt.id.desc())
            .limit(15)
        )
    )
    notes = next(d.text for d in lesson_docs() if d.lesson_id == lesson["id"])
    prompt = QUIZ_PROMPT.format(
        title=lesson["title"],
        notes=notes[:3500],
        level=difficulty,
        mastery=mastery or 0.0,
        seen="; ".join(q[:80] for q in seen) or "none",
        count=count,
        difficulty=difficulty,
    )
    try:
        quiz = await llm.complete_json(QUIZ_SYSTEM, prompt, QuizSet, fast=True)
        questions = quiz.questions[:count]
        for q in questions:
            q.difficulty = difficulty  # trust our level, not the model's label
        return QuizOut(lesson_id=lesson["id"], source="ai", difficulty=difficulty, questions=questions)
    except LLMError as e:
        log.warning("quiz generation failed, using static quiz", extra={"fields": {"error": str(e)}})
        return static_quiz(lesson)
