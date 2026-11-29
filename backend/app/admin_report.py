"""Who signed up and how they're learning: a report for the site owner, run on the server only.

Nothing here is reachable from the website. On the AWS server:

    bash deploy/aws/users.sh                  # summary + every registered user
    bash deploy/aws/users.sh riya@gmail.com   # one student in detail

(which runs `python -m app.admin_report [email]` inside the app container).
Times are shown in India time (IST). Passwords are stored encrypted and are never shown.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.content import loader
from app.db import SessionLocal
from app.models import ChatLog, LessonProgress, PracticeSubmission, QuizAttempt, User

IST = timezone(timedelta(hours=5, minutes=30), "IST")


def _ist(dt: datetime | None) -> str:
    if not dt:
        return "-"
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt
    return dt.astimezone(IST).strftime("%d %b %Y, %I:%M %p")


def _cut(text: str | None, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _counts(db: Session, stmt) -> dict[int, int]:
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
            if at is not None:
                at = at.replace(tzinfo=UTC) if at.tzinfo is None else at
                if uid not in seen or at > seen[uid]:
                    seen[uid] = at
    return seen


def everyone(db: Session) -> str:
    users = list(db.scalars(select(User).where(User.is_guest.is_(False))))
    guests = db.scalar(select(func.count()).select_from(User).where(User.is_guest.is_(True))) or 0
    done = _counts(
        db, select(LessonProgress.user_id, func.count()).where(LessonProgress.completed).group_by(LessonProgress.user_id)
    )
    quiz = _counts(db, select(QuizAttempt.user_id, func.count()).group_by(QuizAttempt.user_id))
    right = _counts(db, select(QuizAttempt.user_id, func.count()).where(QuizAttempt.correct).group_by(QuizAttempt.user_id))
    solved = _counts(
        db,
        select(PracticeSubmission.user_id, func.count(func.distinct(PracticeSubmission.problem_id)))
        .where(PracticeSubmission.solved)
        .group_by(PracticeSubmission.user_id),
    )
    chats = _counts(db, select(ChatLog.user_id, func.count()).group_by(ChatLog.user_id))
    seen = _last_seen(db)
    week_ago = datetime.now(UTC) - timedelta(days=7)
    total_lessons = len(loader.lessons())

    def last(u: User) -> datetime:
        joined = u.created_at.replace(tzinfo=UTC) if u.created_at.tzinfo is None else u.created_at
        return max(joined, seen.get(u.id, joined))

    users.sort(key=last, reverse=True)
    out = [
        "PyTutor AI: registered users (times in IST)",
        "",
        f"Registered: {len(users)}   Guests: {guests}   Active in last 7 days: {sum(t >= week_ago for t in seen.values())}",
        "",
        f"{'Name':<20} {'Email':<32} {'Joined':<21} {'Lessons':>8} {'Quiz':>7} {'Solved':>6} {'Asked':>5}  Last active",
        "-" * 125,
    ]
    for u in users:
        q = quiz.get(u.id, 0)
        out.append(
            f"{_cut(u.name, 19):<20} {_cut(u.email, 31):<32} {_ist(u.created_at):<21} "
            f"{done.get(u.id, 0):>3}/{total_lessons:<4} {f'{right.get(u.id, 0)}/{q}' if q else '-':>7} "
            f"{solved.get(u.id, 0):>6} {chats.get(u.id, 0):>5}  {_ist(last(u))}"
        )
    if not users:
        out.append("No one has signed up yet. (Guests aren't listed: they have no email.)")
    out += ["", "Details for one student:  bash deploy/aws/users.sh their@email.com"]
    return "\n".join(out)


def one(db: Session, email: str) -> str:
    user = db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if not user:
        return f"No registered user with the email {email!r}."
    titles = {lesson["id"]: lesson["title"] for lesson in loader.lessons()}
    problems = {p["id"]: p["title"] for p in loader.practice()}
    out = [f"{user.name} <{user.email}>   joined {_ist(user.created_at)}", ""]

    lessons = list(
        db.scalars(select(LessonProgress).where(LessonProgress.user_id == user.id).order_by(LessonProgress.last_visited_at))
    )
    out.append(f"LESSONS ({sum(x.completed for x in lessons)} of {len(titles)} done)")
    for x in lessons:
        out.append(
            f"  {'✓' if x.completed else '○'} {titles.get(x.lesson_id, x.lesson_id)}"
            f"  · opened {x.visits}x · {_ist(x.last_visited_at)}"
        )
    if not lessons:
        out.append("  Hasn't opened a lesson yet.")

    quizzes = list(db.scalars(select(QuizAttempt).where(QuizAttempt.user_id == user.id).order_by(QuizAttempt.created_at)))
    out += ["", f"QUIZ ({sum(x.correct for x in quizzes)} of {len(quizzes)} right)"]
    for x in quizzes[-30:]:
        out.append(
            f"  {'✓' if x.correct else '✗'} {_cut(x.question, 70)}  · {titles.get(x.lesson_id, '-')} · {_ist(x.created_at)}"
        )

    practice = list(
        db.scalars(
            select(PracticeSubmission).where(PracticeSubmission.user_id == user.id).order_by(PracticeSubmission.created_at)
        )
    )
    out += ["", f"PRACTICE ({len({x.problem_id for x in practice if x.solved})} problems solved)"]
    for x in practice[-30:]:
        out.append(
            f"  {'✓' if x.solved else '✗'} {problems.get(x.problem_id, x.problem_id)}"
            f"  · {x.passed}/{x.total} tests · {_ist(x.created_at)}"
        )

    chats = list(db.scalars(select(ChatLog).where(ChatLog.user_id == user.id).order_by(ChatLog.created_at)))
    out += ["", f"QUESTIONS TO MS. AANYA ({len(chats)})"]
    for x in chats[-20:]:
        rating = {1: " 👍", -1: " 👎"}.get(x.rating or 0, "")
        out += [f"  [{_ist(x.created_at)}]{rating}", f"  Q: {_cut(x.question, 110)}", f"  A: {_cut(x.answer, 220)}", ""]
    return "\n".join(out).rstrip()


def main(argv: list[str]) -> int:
    try:
        with SessionLocal() as db:
            print(one(db, argv[0]) if argv else everyone(db))
    except OperationalError as e:
        if "no such table" not in str(e):
            raise
        print("This database is empty (no users table). Run the report with: bash deploy/aws/users.sh")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
