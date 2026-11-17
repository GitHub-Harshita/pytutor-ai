"""Email format, password rules and the "forgot password" code flow."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from app.db import SessionLocal
from app.models import PasswordReset
from app.routers import auth
from app.services import email as mailer


@pytest.fixture(autouse=True)
def fresh_limits():
    for limiter in (auth.forgot_by_email, auth.forgot_by_ip, auth.reset_by_email):
        limiter.reset()


@pytest.fixture
def outbox(monkeypatch):
    """Pretend SMTP is configured and capture the emails instead of sending them."""
    sent = []
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", lambda to, subject, text, html=None: sent.append((to, subject, text)) or True)
    return sent


def signup(client, email="riya@gmail.com", password="python123"):
    return client.post("/api/auth/signup", json={"name": "Riya", "email": email, "password": password})


def code_from(outbox):
    return re.search(r"\b(\d{6})\b", outbox[-1][2]).group(1)


@pytest.mark.parametrize("email", ["riya@gmail.com", "dev.k@college.ac.in", "a_b+tag@yahoo.co.in", "X@School.EDU"])
def test_real_email_formats_are_accepted(client, email):
    assert signup(client, email).status_code == 201


@pytest.mark.parametrize(
    "email", ["riya", "riya@", "riya@gmail", "@gmail.com", "ri ya@gmail.com", "riya@@gmail.com", "riya@gmail..com"]
)
def test_broken_emails_are_rejected(client, email):
    assert signup(client, email).status_code == 422


@pytest.mark.parametrize("password", ["short1", "onlyletters", "12345678"])
def test_weak_passwords_are_rejected(client, password):
    r = signup(client, password=password)
    assert r.status_code == 422 and "Password must" in r.text


def test_forgot_then_reset_signs_in_with_new_password(client, outbox):
    signup(client)
    r = client.post("/api/auth/forgot", json={"email": "Riya@Gmail.com"})
    assert r.status_code == 200 and r.json()["dev_hint"] is None
    assert outbox[-1][0] == "riya@gmail.com"
    code = code_from(outbox)

    r = client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": code, "password": "newpass99"})
    assert r.status_code == 200 and r.json()["user"]["email"] == "riya@gmail.com"
    assert client.post("/api/auth/login", json={"email": "riya@gmail.com", "password": "newpass99"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "riya@gmail.com", "password": "python123"}).status_code == 401
    # a code works once
    assert (
        client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": code, "password": "again1234"}).status_code == 400
    )


def test_unknown_email_gets_the_same_reply_and_no_email(client, outbox):
    signup(client)
    known = client.post("/api/auth/forgot", json={"email": "riya@gmail.com"}).json()["message"]
    unknown = client.post("/api/auth/forgot", json={"email": "nobody@gmail.com"})
    assert unknown.status_code == 200
    assert unknown.json()["message"].replace("nobody", "riya") == known
    assert len(outbox) == 1


def test_wrong_code_locks_after_five_tries(client, outbox):
    signup(client)
    client.post("/api/auth/forgot", json={"email": "riya@gmail.com"})
    code = code_from(outbox)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert (
            client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": wrong, "password": "newpass99"}).status_code
            == 400
        )
    # even the right code is refused now
    assert (
        client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": code, "password": "newpass99"}).status_code == 400
    )


def test_expired_code_and_weak_new_password(client, outbox):
    signup(client)
    client.post("/api/auth/forgot", json={"email": "riya@gmail.com"})
    code = code_from(outbox)
    assert client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": code, "password": "weak"}).status_code == 422
    with SessionLocal() as db:
        row = db.query(PasswordReset).one()
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert (
        client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": code, "password": "newpass99"}).status_code == 400
    )


def test_newest_code_replaces_the_old_one(client, outbox):
    signup(client)
    client.post("/api/auth/forgot", json={"email": "riya@gmail.com"})
    old = code_from(outbox)
    client.post("/api/auth/forgot", json={"email": "riya@gmail.com"})
    new = code_from(outbox)
    if old != new:
        assert (
            client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": old, "password": "newpass99"}).status_code
            == 400
        )
    assert (
        client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": new, "password": "newpass99"}).status_code == 200
    )


def test_forgot_is_rate_limited(client, outbox):
    signup(client)
    codes = [client.post("/api/auth/forgot", json={"email": "riya@gmail.com"}).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


def test_without_smtp_dev_prints_code_and_says_so(client, caplog):
    signup(client)
    with caplog.at_level("WARNING", logger="app.auth"):
        r = client.post("/api/auth/forgot", json={"email": "riya@gmail.com"})
    assert r.status_code == 200 and "backend window" in r.json()["dev_hint"]
    code = re.search(r"is (\d{6})", caplog.text).group(1)
    assert (
        client.post("/api/auth/reset", json={"email": "riya@gmail.com", "code": code, "password": "newpass99"}).status_code == 200
    )
