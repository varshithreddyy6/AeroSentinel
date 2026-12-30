"""AI Security Analyst endpoints: chat, summaries, conversation history, detail."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.langchain_agent import langchain_agent as analyst_agent
from app.core.deps import get_current_user
from app.database.db import get_db
from app.database.models import User
from app.schemas.domain import ChatRequest, ChatResponse, ConversationDetail, ConversationOut
from app.services.video_summarizer import summarize_session

router = APIRouter(prefix="/api/analyst", tags=["analyst"])


class SummarizeRequest(BaseModel):
    session_id: str


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return analyst_agent.chat(
        db,
        user_id=user.id,
        question=payload.question,
        session_id=payload.session_id,
        conversation_id=payload.conversation_id,
    )


@router.post("/summarize")
def summarize(payload: SummarizeRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # H3: 404 for a non-existent (or foreign) session instead of a fabricated summary.
    try:
        return summarize_session(db, payload.session_id, user_id=user.id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Session not found")


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return analyst_agent.list_conversations(db, user.id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation_detail(
    conversation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    detail = analyst_agent.get_conversation(db, user.id, conversation_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return detail
