"""Request/response models (the API contract)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


# ---------- auth ----------
def strong_password(v: str) -> str:
    """At least 8 characters with a letter and a number (the signup form shows the same rules)."""
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
        raise ValueError("Password must include at least one letter and one number.")
    return v


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    email: EmailStr
    password: str = Field(max_length=128)

    _password = field_validator("password")(strong_password)


class ForgotIn(BaseModel):
    email: EmailStr


class ForgotOut(BaseModel):
    message: str
    dev_hint: str | None = None  # only in dev, when email isn't configured


class ResetIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    password: str = Field(max_length=128)

    _password = field_validator("password")(strong_password)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class GuestIn(BaseModel):
    name: str = Field(default="Guest", min_length=1, max_length=60)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str | None
    is_guest: bool
    is_admin: bool = False

    @model_validator(mode="after")
    def _mark_admin(self):
        from app.core.config import get_settings

        self.is_admin = bool(not self.is_guest and self.email and self.email.lower() in get_settings().admin_email_set)
        return self


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- chat ----------
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1)
    lesson_id: str | None = None
    mode: Literal["chat", "explain_simple", "example"] = "chat"
    history: list[ChatTurn] = Field(default_factory=list)


class SourceOut(BaseModel):
    index: int
    title: str
    source: str
    lesson_id: str | None
    snippet: str


class FeedbackIn(BaseModel):
    rating: Literal[-1, 1]


# ---------- quiz ----------
class QuizQuestion(BaseModel):
    question: str
    code: str | None = Field(default=None, description="Optional short Python snippet shown with the question")
    options: list[str] = Field(min_length=4, max_length=4)
    answer_index: int = Field(ge=0, le=3)
    explanation: str
    difficulty: Literal["easy", "medium", "hard"] = "easy"

    @field_validator("options")
    @classmethod
    def _distinct(cls, v: list[str]) -> list[str]:
        if len({o.strip().lower() for o in v}) != len(v):
            raise ValueError("options must be distinct")
        return v


class QuizSet(BaseModel):
    questions: list[QuizQuestion] = Field(min_length=1, max_length=5)


class QuizGenerateIn(BaseModel):
    lesson_id: str
    count: int = Field(default=3, ge=1, le=5)


class QuizOut(BaseModel):
    lesson_id: str
    source: Literal["ai", "static"]
    difficulty: str
    questions: list[QuizQuestion]


class QuizAttemptIn(BaseModel):
    lesson_id: str
    question: str = Field(max_length=2000)
    correct: bool
    source: Literal["ai", "static"] = "static"
    difficulty: Literal["easy", "medium", "hard"] = "easy"


# ---------- practice ----------
class TestResult(BaseModel):
    name: str
    passed: bool
    output: str = Field(default="", max_length=4000)
    expected: str = Field(default="", max_length=4000)
    error: str | None = Field(default=None, max_length=4000)


class SubmissionIn(BaseModel):
    code: str = Field(max_length=20000)
    results: list[TestResult]


class SubmissionOut(BaseModel):
    solved: bool
    passed: int
    total: int
    message: str


class ReviewIssue(BaseModel):
    line: int | None = None
    message: str


class CodeReview(BaseModel):
    verdict: Literal["correct", "almost", "needs_work"]
    summary: str
    strengths: list[str] = Field(default_factory=list, max_length=4)
    issues: list[ReviewIssue] = Field(default_factory=list, max_length=6)
    hint: str
    complexity_note: str | None = None


# ---------- progress ----------
class LessonEventIn(BaseModel):
    completed: bool = False


class Recommendation(BaseModel):
    lesson_id: str
    title: str
    reason: str
    action: Literal["start", "revise", "practice"]


class TopicMastery(BaseModel):
    lesson_id: str
    title: str
    mastery: float
    attempts: int


class ChapterProgress(BaseModel):
    title: str
    done: int
    total: int


class ProgressOut(BaseModel):
    completed_lessons: list[str]
    visited_lessons: list[str]
    solved_problems: list[str]
    quiz_attempts: int
    quiz_accuracy: float | None
    chapters: list[ChapterProgress]
    mastery: list[TopicMastery]
    strengths: list[str]
    weak: list[str]
    recommendation: Recommendation | None
    streak_days: int


class HealthOut(BaseModel):
    status: str
    db: bool | None = None
    llm_provider: str | None = None
    knowledge_chunks: int | None = None
