from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.content import loader
from app.db import get_db
from app.deps import ai_rate_limit, current_user, llm
from app.llm.base import LLMProvider
from app.models import PracticeSubmission, User
from app.schemas import CodeReview, SubmissionIn, SubmissionOut
from app.services.review import review, static_checks

router = APIRouter(prefix="/api/practice", tags=["practice"])


def _problem(problem_id: str) -> dict:
    p = loader.get_problem(problem_id)
    if not p:
        raise HTTPException(404, "Problem not found")
    return p


@router.get("")
def list_problems():
    return {"problems": loader.practice()}


@router.post("/{problem_id}/submit", response_model=SubmissionOut)
def submit(problem_id: str, body: SubmissionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Tests run in the browser (Pyodide/WebAssembly sandbox): the server records the result
    and re-checks the rules it can verify itself (test count, syntax, forbidden constructs)."""
    problem = _problem(problem_id)
    expected_names = {t["name"] for t in problem["tests"]}
    passed = sum(1 for r in body.results if r.passed and r.name in expected_names)
    total = len(problem["tests"])
    rule_issues = static_checks(problem, body.code)
    solved = passed == total and not rule_issues
    db.add(PracticeSubmission(user_id=user.id, problem_id=problem_id, code=body.code, passed=passed, total=total, solved=solved))
    db.commit()
    if solved:
        message = "All tests passed. Shabaash! 🎉"
    elif rule_issues:
        message = rule_issues[0]
    else:
        message = f"{passed}/{total} tests passed, keep going!"
    return SubmissionOut(solved=solved, passed=passed, total=total, message=message)


@router.post("/{problem_id}/review", response_model=CodeReview)
async def ai_review(
    problem_id: str, body: SubmissionIn, user: User = Depends(ai_rate_limit), provider: LLMProvider = Depends(llm)
):
    return await review(provider, _problem(problem_id), body.code, body.results)
