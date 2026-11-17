import hashlib
import hmac
import html
import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.core.security import create_access_token, hash_password, verify_password
from app.db import get_db
from app.deps import current_user
from app.models import PasswordReset, User
from app.schemas import ForgotIn, ForgotOut, GuestIn, LoginIn, ResetIn, SignupIn, TokenOut, UserOut
from app.services import email as mailer

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("app.auth")

MAX_CODE_ATTEMPTS = 5
# per email / per IP, in a 10-minute window
forgot_by_email = RateLimiter(3, 600)
forgot_by_ip = RateLimiter(10, 600)
reset_by_email = RateLimiter(10, 600)


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/signup", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def signup(body: SignupIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    user = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return _token(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password.")
    return _token(user)


@router.post("/guest", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def guest(body: GuestIn, db: Session = Depends(get_db)):
    user = User(name=body.name.strip(), is_guest=True)
    db.add(user)
    db.commit()
    return _token(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


# ---------- forgot password (6-digit code by email) ----------
def _code_hash(user_id: int, code: str) -> str:
    return hmac.new(get_settings().jwt_secret.encode(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite returns naive datetimes


@router.post("/forgot", response_model=ForgotOut)
def forgot(body: ForgotIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Email a reset code. The reply is the same whether or not the account exists."""
    s = get_settings()
    email = body.email.lower()
    if not mailer.configured() and s.app_env == "prod":
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Password reset by email isn't set up yet. Please contact your teacher."
        )
    forgot_by_email.check(f"forgot:{email}")
    forgot_by_ip.check(f"forgot-ip:{request.client.host if request.client else '?'}")

    out = ForgotOut(
        message=f"If an account exists for {email}, a 6-digit code is on its way. It works for {s.reset_code_minutes} minutes."
    )
    user = db.scalar(select(User).where(User.email == email))
    if user and user.password_hash:
        code = f"{secrets.randbelow(1_000_000):06d}"
        db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))  # only the newest code works
        db.add(
            PasswordReset(
                user_id=user.id,
                code_hash=_code_hash(user.id, code),
                expires_at=datetime.now(UTC) + timedelta(minutes=s.reset_code_minutes),
            )
        )
        db.commit()
        if mailer.configured():
            # in the background: the reply time doesn't reveal whether the account exists
            tasks.add_task(mailer.send_reset_code, email, html.escape(user.name), code, s.reset_code_minutes)
        else:
            log.warning("email not configured; password reset code for %s is %s", email, code)
    if not mailer.configured():
        out.dev_hint = "Email isn't set up on this server, so the code was printed in the backend window."
    return out


@router.post("/reset", response_model=TokenOut)
def reset(body: ResetIn, db: Session = Depends(get_db)):
    """Check the emailed code, set the new password and sign the user in."""
    email = body.email.lower()
    reset_by_email.check(f"reset:{email}")
    bad = HTTPException(status.HTTP_400_BAD_REQUEST, "That code is wrong or has expired. Ask for a new one.")
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        raise bad
    row = db.scalar(select(PasswordReset).where(PasswordReset.user_id == user.id).order_by(PasswordReset.id.desc()))
    if not row or _aware(row.expires_at) < datetime.now(UTC) or row.attempts >= MAX_CODE_ATTEMPTS:
        raise bad
    if not hmac.compare_digest(row.code_hash, _code_hash(user.id, body.code)):
        row.attempts += 1
        db.commit()
        raise bad
    user.password_hash = hash_password(body.password)
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.commit()
    return _token(user)
