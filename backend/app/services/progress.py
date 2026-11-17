"""Learner model: mastery per topic, strengths/weaknesses and "what next" recommendation."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.content import loader
from app.models import LessonProgress, PracticeSubmission, QuizAttempt
from app.schemas import ChapterProgress, ProgressOut, Recommendation, TopicMastery

DIFFICULTY_WEIGHT = {"easy": 1.0, "medium": 1.5, "hard": 2.0}
RECENT = 10  # only the last N attempts count: mastery should reflect what you know NOW


def topic_mastery(attempts: list[QuizAttempt]) -> float:
    """Difficulty-weighted accuracy over recent attempts, in [0, 1]."""
    recent = sorted(attempts, key=lambda a: a.created_at)[-RECENT:]
    total = sum(DIFFICULTY_WEIGHT.get(a.difficulty, 1.0) for a in recent)
    if not total:
        return 0.0
    return sum(DIFFICULTY_WEIGHT.get(a.difficulty, 1.0) for a in recent if a.correct) / total


def level_for(mastery: float | None) -> str:
    if mastery is None or mastery < 0.5:
        return "easy"
    return "medium" if mastery < 0.8 else "hard"


def attempts_by_lesson(db: Session, user_id: int) -> dict[str, list[QuizAttempt]]:
    out: dict[str, list[QuizAttempt]] = {}
    for a in db.scalars(select(QuizAttempt).where(QuizAttempt.user_id == user_id)):
        out.setdefault(a.lesson_id, []).append(a)
    return out


def mastery_for(db: Session, user_id: int, lesson_id: str) -> float | None:
    attempts = attempts_by_lesson(db, user_id).get(lesson_id)
    return topic_mastery(attempts) if attempts else None


def _as_date(dt: datetime) -> date:
    return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).astimezone(UTC).date()


def streak(days: set[date], today: date | None = None) -> int:
    today = today or datetime.now(UTC).date()
    d = today if today in days else today - timedelta(days=1)  # streak survives until you miss a full day
    n = 0
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def summary(db: Session, user_id: int) -> ProgressOut:
    lessons = loader.lessons()
    titles = {lsn["id"]: lsn["title"] for lsn in lessons}
    progress = {p.lesson_id: p for p in db.scalars(select(LessonProgress).where(LessonProgress.user_id == user_id))}
    by_lesson = attempts_by_lesson(db, user_id)
    subs = list(db.scalars(select(PracticeSubmission).where(PracticeSubmission.user_id == user_id)))

    completed = [lid for lid in titles if lid in progress and progress[lid].completed]
    visited = [lid for lid in titles if lid in progress]
    solved = sorted({s.problem_id for s in subs if s.solved})

    mastery = [
        TopicMastery(lesson_id=lid, title=titles[lid], mastery=round(topic_mastery(atts), 3), attempts=len(atts))
        for lid, atts in by_lesson.items()
        if lid in titles
    ]
    strengths = [m.lesson_id for m in mastery if m.mastery >= 0.75 and m.attempts >= 2]
    weak = [m.lesson_id for m in mastery if m.mastery < 0.5 and m.attempts >= 2]

    all_attempts = [a for atts in by_lesson.values() for a in atts]
    accuracy = round(sum(a.correct for a in all_attempts) / len(all_attempts), 3) if all_attempts else None

    chapters = [
        ChapterProgress(
            title=ch["title"], done=sum(1 for lsn in ch["lessons"] if lsn["id"] in completed), total=len(ch["lessons"])
        )
        for ch in loader.chapters()
    ]

    activity = {_as_date(p.last_visited_at) for p in progress.values()}
    activity |= {_as_date(a.created_at) for a in all_attempts}
    activity |= {_as_date(s.created_at) for s in subs}

    return ProgressOut(
        completed_lessons=completed,
        visited_lessons=visited,
        solved_problems=solved,
        quiz_attempts=len(all_attempts),
        quiz_accuracy=accuracy,
        chapters=chapters,
        mastery=sorted(mastery, key=lambda m: m.mastery),
        strengths=strengths,
        weak=weak,
        recommendation=recommend(completed, weak, solved, {m.lesson_id: m.mastery for m in mastery}),
        streak_days=streak(activity),
    )


def recommend(completed: list[str], weak: list[str], solved: list[str], mastery: dict[str, float]) -> Recommendation | None:
    titles = {lsn["id"]: lsn["title"] for lsn in loader.lessons()}
    if weak:
        lid = min(weak, key=lambda x: mastery.get(x, 0))
        return Recommendation(
            lesson_id=lid,
            title=titles[lid],
            action="revise",
            reason=f"Your quiz score here is {mastery.get(lid, 0):.0%}. A quick revision will make the next topics much easier.",
        )
    for lid in titles:
        if lid not in completed:
            return Recommendation(
                lesson_id=lid, title=titles[lid], action="start", reason="This is the next lesson in your path."
            )
    for p in loader.practice():
        if p["id"] not in solved:
            return Recommendation(
                lesson_id=p["topic_id"],
                title=p["title"],
                action="practice",
                reason="You've finished every lesson. Now lock it in with practice problems.",
            )
    return None
