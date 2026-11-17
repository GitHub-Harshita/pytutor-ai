from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import ai_rate_limit, current_user, llm
from app.llm.base import LLMProvider
from app.models import ChatLog, User
from app.schemas import ChatIn, FeedbackIn
from app.services.tutor import stream_answer

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("/stream")
async def chat_stream(body: ChatIn, user: User = Depends(ai_rate_limit), provider: LLMProvider = Depends(llm)):
    """Server-Sent Events stream. Events: `sources`, `token` (many), then `done` or `error`."""
    return StreamingResponse(
        stream_answer(provider, user, body),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},  # don't let proxies buffer the stream
    )


@router.post("/{message_id}/feedback", status_code=204)
def feedback(message_id: int, body: FeedbackIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Thumbs up/down on an answer: feeds the eval dataset."""
    entry = db.get(ChatLog, message_id)
    if not entry or entry.user_id != user.id:
        raise HTTPException(404, "Message not found")
    entry.rating = body.rating
    db.commit()
