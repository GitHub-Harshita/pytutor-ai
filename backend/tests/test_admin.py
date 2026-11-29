"""Admin page: only ADMIN_EMAILS can see who signed up and how they're learning."""

import csv
import io
import uuid

import pytest

from app.core.config import get_settings


def signup(client, name, email, password="python123"):
    r = client.post("/api/auth/signup", json={"name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def owner(client, monkeypatch):
    email = f"owner-{uuid.uuid4().hex[:6]}@gmail.com"
    monkeypatch.setattr(get_settings(), "admin_emails", f"someone@else.com, {email.upper()}")
    body, headers = signup(client, "Harshita", email)
    assert body["user"]["is_admin"] is True
    return headers


@pytest.fixture
def student(client):
    email = f"riya-{uuid.uuid4().hex[:6]}@gmail.com"
    body, h = signup(client, "Riya Sharma", email)
    lesson = client.get("/api/lessons/all", headers=h).json()
    lesson_id = (lesson if isinstance(lesson, list) else lesson["lessons"])[0]["id"]
    client.post(f"/api/progress/lessons/{lesson_id}", json={"completed": False}, headers=h)
    client.post(f"/api/progress/lessons/{lesson_id}", json={"completed": True}, headers=h)
    for ok in (True, False, True):
        client.post(
            "/api/quiz/attempts", json={"lesson_id": lesson_id, "question": "What does print do?", "correct": ok}, headers=h
        )
    return {"id": body["user"]["id"], "email": email, "lesson_id": lesson_id}


def test_strangers_and_guests_are_kept_out(client, auth, student):
    assert client.get("/api/admin/overview").status_code == 401
    assert client.get("/api/admin/overview", headers=auth).status_code == 403  # guest
    _, h = signup(client, "Nosy", f"nosy-{uuid.uuid4().hex[:6]}@gmail.com")
    for path in ("/api/admin/overview", "/api/admin/users", "/api/admin/users.csv", f"/api/admin/users/{student['id']}"):
        assert client.get(path, headers=h).status_code == 403
    assert client.get("/api/auth/me", headers=h).json()["is_admin"] is False


def test_owner_sees_overview(client, owner, student):
    o = client.get("/api/admin/overview", headers=owner).json()
    assert o["registered"] >= 2 and o["lessons_completed"] >= 1 and o["quiz_answers"] >= 3
    assert len(o["signups_14d"]) == 14 and o["signups_14d"][-1]["count"] >= 2
    assert any(t["lesson_id"] == student["lesson_id"] for t in o["top_lessons"])
    assert 0 <= o["quiz_accuracy"] <= 1 and o["active_7d"] >= 1


def test_owner_lists_searches_and_opens_a_student(client, owner, student):
    rows = client.get("/api/admin/users", params={"q": student["email"][:10]}, headers=owner).json()
    me = next(r for r in rows if r["email"] == student["email"])
    assert (me["lessons_done"], me["quiz_answers"], me["quiz_correct"]) == (1, 3, 2)
    assert all("password" not in k for k in me)

    d = client.get(f"/api/admin/users/{student['id']}", headers=owner).json()
    assert d["user"]["name"] == "Riya Sharma"
    assert d["lessons"][0]["completed"] is True and d["lessons"][0]["visits"] == 1
    assert len(d["quizzes"]) == 3 and d["quizzes"][0]["question"] == "What does print do?"
    assert client.get("/api/admin/users/999999", headers=owner).status_code == 404


def test_owner_downloads_csv(client, owner, student):
    r = client.get("/api/admin/users.csv", headers=owner)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.text.lstrip("﻿"))))
    assert rows[0][:2] == ["Name", "Email"]
    assert any(row[1] == student["email"] and row[3] == "1" for row in rows[1:])
