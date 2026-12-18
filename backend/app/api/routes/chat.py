"""Conversation and financial chat API routes."""

import logging
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.authorization import (
    get_owned_conversation,
    get_owned_document,
)
from app.core.deps import get_current_user
from app.core.rate_limiter import rate_limit
from app.db.database import get_db
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.user import User
from app.schemas.conversation import (
    ConversationCreate,
    ConversationResponse,
)
from app.schemas.message import MessageCreate, MessageResponse
from app.services.chat_service import answer_financial_question

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post(
    "/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a conversation for an owned, processed document."""

    document = get_owned_document(
        document_id=payload.document_id,
        current_user=current_user,
        db=db,
    )

    if document.status != "processed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is not ready for chat",
        )

    conversation = Conversation(
        user_id=current_user.id,
        document_id=document.id,
        title=payload.title,
    )

    db.add(conversation)
    db.commit()
    db.refresh(conversation)

    return conversation


@router.get(
    "/conversations",
    response_model=list[ConversationResponse],
)
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List conversations belonging to the authenticated user."""

    statement = (
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(desc(Conversation.updated_at))
    )

    return list(db.scalars(statement).all())


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(max_requests=30, window_seconds=60))],
)
def send_message(
    conversation_id: UUID,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Save a user question and generate an evidence-grounded answer."""

    conversation = get_owned_conversation(
        conversation_id=conversation_id,
        current_user=current_user,
        db=db,
    )

    if conversation.document.status != "processed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is not ready for chat",
        )

    user_message = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.content,
        created_at=datetime.now(UTC),
    )

    db.add(user_message)
    db.commit()

    try:
        answer = answer_financial_question(
            question=payload.content,
            user_id=str(current_user.id),
            document_id=str(conversation.document_id),
        )
    except Exception as exc:
        logger.exception("Financial answer generation failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to generate an answer right now. Your question was saved.",
        ) from exc

    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=answer.content,
        citations=answer.citations,
        created_at=datetime.now(UTC),
    )

    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)

    return assistant_message


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
def list_messages(
    conversation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return message history for an owned conversation."""

    conversation = get_owned_conversation(
        conversation_id=conversation_id,
        current_user=current_user,
        db=db,
    )

    statement = (
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at, Message.id)
    )

    return list(db.scalars(statement).all())
