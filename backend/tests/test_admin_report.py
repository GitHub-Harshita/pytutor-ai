"""The server-only users report (deploy/aws/users.sh)."""

import uuid

from app import admin_report
from app.db import SessionLocal


def test_report_lists_students_and_shows_one_in_detail(client):
    email = f"riya-{uuid.uuid4().hex[:6]}@gmail.com"
    r = client.post("/api/auth/signup", json={"name": "Riya Sharma", "email": email, "password": "python123"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    lessons = client.get("/api/lessons/all", headers=h).json()
    lesson_id = (lessons if isinstance(lessons, list) else lessons["lessons"])[0]["id"]
    client.post(f"/api/progress/lessons/{lesson_id}", json={"completed": True}, headers=h)
    for ok in (True, False):
        client.post(
            "/api/quiz/attempts", json={"lesson_id": lesson_id, "question": "What does print do?", "correct": ok}, headers=h
        )
    client.post("/api/auth/guest", json={"name": "Guest"})

    with SessionLocal() as db:
        listing = admin_report.everyone(db)
        detail = admin_report.one(db, email.upper())
        missing = admin_report.one(db, "nobody@example.com")

    row = next(line for line in listing.splitlines() if email in line)
    assert "Riya Sharma" in row and " 1/" in row and "1/2" in row and "IST" in listing
    assert "Guests:" in listing
    assert detail.startswith(f"Riya Sharma <{email}>")
    assert "QUIZ (1 of 2 right)" in detail and "✗ What does print do?" in detail
    assert "No registered user" in missing
    assert "password" not in (listing + detail).lower()


def test_report_runs_as_a_command(capsys):
    assert admin_report.main([]) == 0
    assert "registered users" in capsys.readouterr().out


def test_empty_database_gives_a_clear_message(tmp_path, capsys, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    empty = sessionmaker(bind=create_engine(f"sqlite:///{tmp_path / 'empty.db'}"))
    monkeypatch.setattr(admin_report, "SessionLocal", empty)
    assert admin_report.main([]) == 1
    assert "database is empty" in capsys.readouterr().out
