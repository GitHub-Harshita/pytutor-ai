from fastapi import APIRouter, HTTPException

from app.content import loader

router = APIRouter(prefix="/api/lessons", tags=["lessons"])


@router.get("")
def syllabus():
    """Chapters with lesson titles: used to draw the sidebar."""
    return {"chapters": loader.chapters()}


@router.get("/all")
def all_lessons():
    """Full content for every lesson (small: ~60 KB) so the UI can switch lessons instantly."""
    return {"lessons": loader.lessons()}


@router.get("/{lesson_id}")
def lesson(lesson_id: str):
    found = loader.get_lesson(lesson_id)
    if not found:
        raise HTTPException(404, "Lesson not found")
    return found
