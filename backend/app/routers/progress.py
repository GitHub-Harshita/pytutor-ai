from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content import loader
from app.db import get_db
from app.deps import current_user
from app.models import LessonProgress, User
from app.schemas import LessonEventIn, ProgressOut
from app.services import progress as progress_service

router = APIRouter(prefix="/api/progress", tags=["progress"])


@router.get("", response_model=ProgressOut)
def get_progress(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return progress_service.summary(db, user.id)


@router.post("/lessons/{lesson_id}", status_code=204)
def lesson_event(lesson_id: str, body: LessonEventIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Called when a lesson is opened (visit) and when it is finished (completed=true)."""
    if not loader.get_lesson(lesson_id):
        raise HTTPException(404, "Lesson not found")
    row = db.scalar(select(LessonProgress).where(LessonProgress.user_id == user.id, LessonProgress.lesson_id == lesson_id))
    if not row:
        row = LessonProgress(user_id=user.id, lesson_id=lesson_id, visits=0, completed=False)
        db.add(row)
    if body.completed:
        row.completed = True
    else:
        row.visits += 1
    row.last_visited_at = datetime.now(UTC)
    db.commit()
