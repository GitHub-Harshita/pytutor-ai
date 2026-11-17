import json

import pytest

from app.core.rate_limit import RateLimiter
from app.llm.base import extract_json
from app.llm.factory import get_llm
from app.services.progress import level_for, streak

GOOD_QUIZ = json.dumps(
    {
        "questions": [
            {
                "question": "What does range(3) produce?",
                "options": ["0,1,2", "1,2,3", "0,1,2,3", "3"],
                "answer_index": 0,
                "explanation": "range starts at 0 and stops before 3.",
                "difficulty": "easy",
            }
        ]
    }
)


@pytest.fixture
def mock_llm():
    llm = get_llm()
    yield llm
    llm.json_responses.clear()


def test_ai_quiz_generation_validated(client, auth, mock_llm):
    mock_llm.json_responses["QuizSet"] = "Sure! ```json\n" + GOOD_QUIZ + "\n```"  # fenced -> still parsed
    r = client.post("/api/quiz/generate", headers=auth, json={"lesson_id": "loops", "count": 1})
    assert r.status_code == 200
    data = r.json()
    assert data["source"] == "ai" and data["difficulty"] == "easy"
    assert data["questions"][0]["options"][0] == "0,1,2"


def test_invalid_ai_quiz_falls_back_to_static(client, auth, mock_llm):
    bad = json.loads(GOOD_QUIZ)
    bad["questions"][0]["options"] = ["a", "a", "b", "c"]  # duplicate options -> rejected
    mock_llm.json_responses["QuizSet"] = json.dumps(bad)
    data = client.post("/api/quiz/generate", headers=auth, json={"lesson_id": "loops"}).json()
    assert data["source"] == "static"
    assert data["questions"][0]["question"] == "What does range(5) produce?"


def test_difficulty_adapts_to_mastery(client, auth, mock_llm):
    mock_llm.json_responses["QuizSet"] = GOOD_QUIZ
    for _ in range(4):
        client.post("/api/quiz/attempts", headers=auth, json={"lesson_id": "lists", "question": "q", "correct": True})
    data = client.post("/api/quiz/generate", headers=auth, json={"lesson_id": "lists"}).json()
    assert data["difficulty"] == "hard"


def test_practice_submit_and_rules(client, auth):
    problem = next(p for p in client.get("/api/practice").json()["problems"] if p["id"] == "p10")
    results = [{"name": t["name"], "passed": True, "output": t["expected"], "expected": t["expected"]} for t in problem["tests"]]
    cheat = client.post(
        "/api/practice/p10/submit", headers=auth, json={"code": "def reverse(s): return s[::-1]", "results": results}
    ).json()
    assert cheat["solved"] is False and "[::-1]" in cheat["message"]

    honest = "def reverse(s):\n    r = ''\n    for c in s:\n        r = c + r\n    return r\n"
    ok = client.post("/api/practice/p10/submit", headers=auth, json={"code": honest, "results": results}).json()
    assert ok["solved"] is True and ok["passed"] == ok["total"]

    progress = client.get("/api/progress", headers=auth).json()
    assert "p10" in progress["solved_problems"]


def test_ai_review_falls_back_without_model(client, auth):
    body = {
        "code": "def factorial(n):\n    return 0\n",
        "results": [{"name": "factorial(5)", "passed": False, "output": "0", "expected": "120"}],
    }
    r = client.post("/api/practice/p8/review", headers=auth, json=body)
    assert r.status_code == 200 and r.json()["verdict"] == "needs_work"


def test_progress_and_recommendation(client, auth):
    assert client.get("/api/progress", headers=auth).json()["recommendation"]["lesson_id"] == "intro"
    client.post("/api/progress/lessons/intro", headers=auth, json={})
    client.post("/api/progress/lessons/intro", headers=auth, json={"completed": True})
    for correct in (False, False, True):
        client.post("/api/quiz/attempts", headers=auth, json={"lesson_id": "variables", "question": "q", "correct": correct})
    p = client.get("/api/progress", headers=auth).json()
    assert p["completed_lessons"] == ["intro"]
    assert p["weak"] == ["variables"]
    assert p["recommendation"]["action"] == "revise" and p["recommendation"]["lesson_id"] == "variables"
    assert p["streak_days"] == 1
    assert p["chapters"][0] == {"title": "Chapter 1: Basics", "done": 1, "total": 4}


def test_unit_helpers():
    from datetime import date, timedelta

    today = date(2026, 10, 24)
    assert streak({today, today - timedelta(1), today - timedelta(2)}, today) == 3
    assert streak({today - timedelta(1)}, today) == 1  # yesterday still counts
    assert streak({today - timedelta(3)}, today) == 0
    assert level_for(None) == "easy" and level_for(0.6) == "medium" and level_for(0.9) == "hard"
    assert extract_json('Here you go:\n{"a": 1}') == '{"a": 1}'


def test_rate_limiter():
    rl = RateLimiter(limit=2)
    rl.check("u")
    rl.check("u")
    with pytest.raises(Exception) as e:
        rl.check("u")
    assert e.value.status_code == 429


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
    ready = client.get("/health/ready").json()
    assert ready["db"] is True and ready["knowledge_chunks"] > 22
