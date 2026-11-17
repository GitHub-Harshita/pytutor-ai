"""AI code review for practice submissions + server-side rule checks."""

import ast

from app.llm.base import LLMError, LLMProvider
from app.prompts import REVIEW_PROMPT, REVIEW_SYSTEM
from app.schemas import CodeReview, ReviewIssue, TestResult


def static_checks(problem: dict, code: str) -> list[str]:
    """Deterministic checks the LLM shouldn't be trusted with: syntax, forbidden/required constructs."""
    problems = []
    try:
        ast.parse(code)
    except SyntaxError as e:
        problems.append(f"Syntax error on line {e.lineno}: {e.msg}")
    for token in problem.get("forbidden", []):
        if token in code:
            problems.append(f"This problem asks you not to use `{token}`.")
    for token in problem.get("required", []):
        if token not in code:
            problems.append(f"This problem asks you to use `{token}`.")
    return problems


def _format_results(results: list[TestResult]) -> str:
    lines = []
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        lines.append(f"- {status} {r.name}")
        if not r.passed:
            lines.append(f"    expected: {r.expected[:300]!r}")
            lines.append(f"    got:      {r.output[:300]!r}")
            if r.error:
                lines.append(f"    error:    {r.error[-400:]}")
    return "\n".join(lines) or "(no tests run)"


async def review(llm: LLMProvider, problem: dict, code: str, results: list[TestResult]) -> CodeReview:
    numbered = "\n".join(f"{i:>3} | {line}" for i, line in enumerate(code.splitlines(), 1))
    all_passed = bool(results) and all(r.passed for r in results)
    rule_issues = static_checks(problem, code)
    prompt = REVIEW_PROMPT.format(
        title=problem["title"],
        description=problem["description"],
        numbered_code=numbered[:8000],
        results=_format_results(results),
        all_passed=all_passed,
    )
    if rule_issues:
        prompt += "\n\nAutomatic checks found: " + "; ".join(rule_issues)
    try:
        out = await llm.complete_json(REVIEW_SYSTEM, prompt, CodeReview, fast=False)
    except LLMError:
        failed = [r.name for r in results if not r.passed]
        out = CodeReview(
            verdict="correct" if all_passed and not rule_issues else "needs_work",
            summary="All tests passed, nice work!" if all_passed else f"{len(failed)} test(s) failing: {', '.join(failed)}.",
            hint=problem["hints"][0] if problem.get("hints") else "Compare your output with the expected output line by line.",
        )
    # rule violations always win over the model's opinion
    if rule_issues:
        out.issues = [ReviewIssue(message=m) for m in rule_issues] + out.issues
        if out.verdict == "correct":
            out.verdict = "almost"
    return out
