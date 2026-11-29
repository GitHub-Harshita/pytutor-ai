"""Admin page: who signed up and how they're learning. Only for ADMIN_EMAILS."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.content import loader
from app.core.config import get_settings
from app.db import get_db
from app.deps import current_user
from app.models import ChatLog, LessonProgress, PracticeSubmission, QuizAttempt, User

router = APIRouter(prefix="/api/admin", tags=["admin"])


def admin_user(user: User = Depends(current_user)) -> User:
    if user.is_guest or not user.email or user.email.lower() not in get_settings().admin_email_set:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the site owner can open the admin page.")
    return user


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=UTC) if dt and dt.tzinfo is None else dt  # SQLite returns naive datetimes


# ---------- response shapes ----------
class DayCount(BaseModel):
    day: str
    count: int


class LessonCount(BaseModel):
    lesson_id: str
    title: str
    count: int


class RecentQuestion(BaseModel):
    user_id: int
    name: str
    question: str
    at: datetime


class Overview(BaseModel):
    registered: int
    guests: int
    active_7d: int
    lessons_completed: int
    quiz_answers: int
    quiz_accuracy: float | None
    problems_solved: int
    questions_asked: int
    signups_14d: list[DayCount]
    top_lessons: list[LessonCount]
    recent_questions: list[RecentQuestion]


class UserRow(BaseModel):
    id: int
    name: str
    email: str | None
    joined: datetime
    lessons_done: int
    quiz_answers: int
    quiz_correct: int
    problems_solved: int
    questions: int
    last_active: datetime


class LessonRow(BaseModel):
    lesson_id: str
    title: str
    visits: int
    completed: bool
    last_visited: datetime | None


class QuizRow(BaseModel):
    lesson: str
    question: str
    correct: bool
    at: datetime


class PracticeRow(BaseModel):
    problem: str
    passed: int
    total: int
    solved: bool
    at: datetime


class ChatRow(BaseModel):
    question: str
    answer: str
    rating: int | None
    at: datetime


class UserDetail(BaseModel):
    user: UserRow
    lessons: list[LessonRow]
    quizzes: list[QuizRow]
    practice: list[PracticeRow]
    chats: list[ChatRow]


# ---------- helpers ----------
def _per_user(db: Session, stmt) -> dict[int, int]:
    return {uid: n for uid, n in db.execute(stmt)}


def _last_seen(db: Session) -> dict[int, datetime]:
    seen: dict[int, datetime] = {}
    for model, col in (
        (LessonProgress, LessonProgress.last_visited_at),
        (ChatLog, ChatLog.created_at),
        (QuizAttempt, QuizAttempt.created_at),
        (PracticeSubmission, PracticeSubmission.created_at),
    ):
        for uid, at in db.execute(select(model.user_id, func.max(col)).group_by(model.user_id)):
            at = _aware(at)
            if at and (uid not in seen or at > seen[uid]):
                seen[uid] = at
    return seen


def _rows(db: Session, users: list[User]) -> list[UserRow]:
    done = _per_user(
        db, select(LessonProgress.user_id, func.count()).where(LessonProgress.completed).group_by(LessonProgress.user_id)
    )
    quiz = _per_user(db, select(QuizAttempt.user_id, func.count()).group_by(QuizAttempt.user_id))
    right = _per_user(db, select(QuizAttempt.user_id, func.count()).where(QuizAttempt.correct).group_by(QuizAttempt.user_id))
    solved = _per_user(
        db,
        select(PracticeSubmission.user_id, func.count(func.distinct(PracticeSubmission.problem_id)))
        .where(PracticeSubmission.solved)
        .group_by(PracticeSubmission.user_id),
    )
    chats = _per_user(db, select(ChatLog.user_id, func.count()).group_by(ChatLog.user_id))
    seen = _last_seen(db)
    return [
        UserRow(
            id=u.id,
            name=u.name,
            email=u.email,
            joined=_aware(u.created_at),
            lessons_done=done.get(u.id, 0),
            quiz_answers=quiz.get(u.id, 0),
            quiz_correct=right.get(u.id, 0),
            problems_solved=solved.get(u.id, 0),
            questions=chats.get(u.id, 0),
            last_active=max(filter(None, [_aware(u.created_at), seen.get(u.id)])),
        )
        for u in users
    ]


def _titles() -> dict[str, str]:
    return {lesson["id"]: lesson["title"] for lesson in loader.lessons()}


# ---------- endpoints ----------
@router.get("/overview", response_model=Overview)
def overview(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    now = datetime.now(UTC)
    registered = db.scalar(select(func.count()).select_from(User).where(User.is_guest.is_(False))) or 0
    guests = db.scalar(select(func.count()).select_from(User).where(User.is_guest.is_(True))) or 0
    week_ago = now - timedelta(days=7)
    active = {uid for uid, at in _last_seen(db).items() if at >= week_ago}

    quiz_answers = db.scalar(select(func.count()).select_from(QuizAttempt)) or 0
    quiz_right = db.scalar(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.correct)) or 0

    start = (now - timedelta(days=13)).date()
    joined = Counter(
        _aware(at).date()
        for (at,) in db.execute(
            select(User.created_at).where(
                User.is_guest.is_(False), User.created_at >= datetime.combine(start, datetime.min.time())
            )
        )
    )
    titles = _titles()
    top = db.execute(
        select(LessonProgress.lesson_id, func.count())
        .where(LessonProgress.completed)
        .group_by(LessonProgress.lesson_id)
        .order_by(func.count().desc())
        .limit(6)
    ).all()
    recent = db.execute(
        select(ChatLog.user_id, User.name, ChatLog.question, ChatLog.created_at)
        .join(User, User.id == ChatLog.user_id)
        .order_by(ChatLog.created_at.desc())
        .limit(8)
    ).all()
    return Overview(
        registered=registered,
        guests=guests,
        active_7d=len(active),
        lessons_completed=db.scalar(select(func.count()).select_from(LessonProgress).where(LessonProgress.completed)) or 0,
        quiz_answers=quiz_answers,
        quiz_accuracy=(quiz_right / quiz_answers) if quiz_answers else None,
        problems_solved=db.scalar(
            select(func.count()).select_from(
                select(PracticeSubmission.user_id, PracticeSubmission.problem_id)
                .where(PracticeSubmission.solved)
                .distinct()
                .subquery()
            )
        )
        or 0,
        questions_asked=db.scalar(select(func.count()).select_from(ChatLog)) or 0,
        signups_14d=[
            DayCount(day=(start + timedelta(days=i)).isoformat(), count=joined.get(start + timedelta(days=i), 0))
            for i in range(14)
        ],
        top_lessons=[LessonCount(lesson_id=lid, title=titles.get(lid, lid), count=n) for lid, n in top],
        recent_questions=[RecentQuestion(user_id=uid, name=name, question=q[:200], at=_aware(at)) for uid, name, q, at in recent],
    )


@router.get("/users", response_model=list[UserRow])
def users(q: str = "", db: Session = Depends(get_db), _: User = Depends(admin_user)):
    stmt = select(User).where(User.is_guest.is_(False))
    if q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.name).like(like), func.lower(User.email).like(like)))
    rows = _rows(db, list(db.scalars(stmt.limit(1000))))
    return sorted(rows, key=lambda r: r.last_active, reverse=True)


@router.get("/users.csv")
def users_csv(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    rows = sorted(_rows(db, list(db.scalars(select(User).where(User.is_guest.is_(False))))), key=lambda r: r.joined)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "Name",
            "Email",
            "Joined (UTC)",
            "Lessons done",
            "Quiz answers",
            "Quiz correct",
            "Problems solved",
            "Questions asked",
            "Last active (UTC)",
        ]
    )
    for r in rows:
        w.writerow(
            [
                r.name,
                r.email,
                f"{r.joined:%Y-%m-%d %H:%M}",
                r.lessons_done,
                r.quiz_answers,
                r.quiz_correct,
                r.problems_solved,
                r.questions,
                f"{r.last_active:%Y-%m-%d %H:%M}",
            ]
        )
    # BOM so Excel opens the UTF-8 file with Hindi names intact
    return Response(
        "﻿" + buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="pytutor-users.csv"'}
    )


@router.get("/users/{user_id}", response_model=UserDetail)
def user_detail(user_id: int, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    user = db.get(User, user_id)
    if not user or user.is_guest:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such user.")
    titles = _titles()
    problems = {p["id"]: p["title"] for p in loader.practice()}
    lessons = db.scalars(
        select(LessonProgress).where(LessonProgress.user_id == user_id).order_by(LessonProgress.last_visited_at.desc())
    )
    quizzes = db.scalars(
        select(QuizAttempt).where(QuizAttempt.user_id == user_id).order_by(QuizAttempt.created_at.desc()).limit(40)
    )
    practice = db.scalars(
        select(PracticeSubmission)
        .where(PracticeSubmission.user_id == user_id)
        .order_by(PracticeSubmission.created_at.desc())
        .limit(40)
    )
    chats = db.scalars(select(ChatLog).where(ChatLog.user_id == user_id).order_by(ChatLog.created_at.desc()).limit(40))
    return UserDetail(
        user=_rows(db, [user])[0],
        lessons=[
            LessonRow(
                lesson_id=x.lesson_id,
                title=titles.get(x.lesson_id, x.lesson_id),
                visits=x.visits,
                completed=x.completed,
                last_visited=_aware(x.last_visited_at),
            )
            for x in lessons
        ],
        quizzes=[
            QuizRow(
                lesson=titles.get(x.lesson_id, x.lesson_id or "-"),
                question=x.question,
                correct=x.correct,
                at=_aware(x.created_at),
            )
            for x in quizzes
        ],
        practice=[
            PracticeRow(
                problem=problems.get(x.problem_id, x.problem_id),
                passed=x.passed,
                total=x.total,
                solved=x.solved,
                at=_aware(x.created_at),
            )
            for x in practice
        ],
        chats=[
            ChatRow(question=x.question, answer=(x.answer or "")[:600], rating=x.rating, at=_aware(x.created_at)) for x in chats
        ],
    )
