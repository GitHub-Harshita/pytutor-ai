from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.content import loader
from app.db import get_db
from app.deps import ai_rate_limit, current_user, llm
from app.llm.base import LLMProvider
from app.models import QuizAttempt, User
from app.schemas import QuizAttemptIn, QuizGenerateIn, QuizOut
from app.services import quiz as quiz_service

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


@router.post("/generate", response_model=QuizOut)
async def generate(
    body: QuizGenerateIn,
    user: User = Depends(ai_rate_limit),
    provider: LLMProvider = Depends(llm),
    db: Session = Depends(get_db),
):
    lesson = loader.get_lesson(body.lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found")
    return await quiz_service.generate(db, provider, user.id, lesson, body.count)


@router.get("/static/{lesson_id}", response_model=QuizOut)
def static(lesson_id: str):
    lesson = loader.get_lesson(lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found")
    return quiz_service.static_quiz(lesson)


@router.post("/attempts", status_code=201)
def record_attempt(body: QuizAttemptIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not loader.get_lesson(body.lesson_id):
        raise HTTPException(404, "Lesson not found")
    db.add(QuizAttempt(user_id=user.id, **body.model_dump()))
    db.commit()
    return {"ok": True}
