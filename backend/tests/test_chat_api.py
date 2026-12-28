"""Integration tests for InvestorLens chat API."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.models.conversation import Conversation
from app.models.document import Document
from app.models.message import Message

BASE_URL = "/api/v1/chat"


@pytest.fixture(autouse=True)
def mock_rate_limiter_redis(monkeypatch):
    """Allow chat API tests to run without a live Redis server."""
    monkeypatch.setattr(
        "app.core.rate_limiter.redis_client.eval",
        AsyncMock(return_value=1),
    )


def create_document(db_session, user_id, document_status="processed"):
    document = Document(
        user_id=user_id,
        filename="annual-report.pdf",
        storage_key=f"annual-report-{uuid4()}.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        status=document_status,
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)
    return document


def create_conversation(db_session, user_id, document_id):
    conversation = Conversation(
        user_id=user_id,
        document_id=document_id,
        title="Test conversation",
    )
    db_session.add(conversation)
    db_session.commit()
    db_session.refresh(conversation)
    return conversation


def test_create_conversation_success(client, db_session, test_user):
    document = create_document(db_session, test_user.id)

    response = client.post(
        f"{BASE_URL}/conversations",
        json={"document_id": str(document.id), "title": "Revenue analysis"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["document_id"] == str(document.id)
    assert data["user_id"] == str(test_user.id)
    assert data["title"] == "Revenue analysis"


def test_create_conversation_rejects_unprocessed_document(
    client, db_session, test_user
):
    document = create_document(db_session, test_user.id, document_status="processing")

    response = client.post(
        f"{BASE_URL}/conversations",
        json={"document_id": str(document.id)},
    )

    assert response.status_code == 409


def test_user_cannot_create_conversation_for_another_users_document(
    client, db_session, other_user
):
    document = create_document(db_session, other_user.id)

    response = client.post(
        f"{BASE_URL}/conversations",
        json={"document_id": str(document.id)},
    )

    assert response.status_code == 404


def test_list_conversations_returns_only_current_users(
    client, db_session, test_user, other_user
):
    own_document = create_document(db_session, test_user.id)
    other_document = create_document(db_session, other_user.id)

    own_conversation = create_conversation(db_session, test_user.id, own_document.id)
    create_conversation(db_session, other_user.id, other_document.id)

    response = client.get(f"{BASE_URL}/conversations")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == str(own_conversation.id)


def test_send_message_persists_user_and_assistant_messages(
    client, db_session, test_user, monkeypatch
):
    document = create_document(db_session, test_user.id)
    conversation = create_conversation(db_session, test_user.id, document.id)

    from app.services.chat_service import ChatAnswer

    monkeypatch.setattr(
        "app.api.routes.chat.answer_financial_question",
        lambda **kwargs: ChatAnswer(
            content="Revenue increased by 12% [S1].",
            citations=[
                {
                    "source_id": "S1",
                    "document_id": str(document.id),
                    "chunk_id": "chunk-001",
                    "page_start": 10,
                    "page_end": 10,
                    "printed_page": 8,
                    "section": "Financial Results",
                    "content_type": "text",
                }
            ],
        ),
    )

    response = client.post(
        f"{BASE_URL}/conversations/{conversation.id}/messages",
        json={"content": "What was the revenue growth?"},
    )

    assert response.status_code == 201
    assert response.json()["role"] == "assistant"
    assert response.json()["content"] == "Revenue increased by 12% [S1]."
    assert len(response.json()["citations"]) == 1

    messages = (
        db_session.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at, Message.id)
        .all()
    )

    assert len(messages) == 2
    assert messages[0].role == "user"
    assert messages[0].content == "What was the revenue growth?"
    assert messages[1].role == "assistant"


def test_message_failure_preserves_user_question(
    client, db_session, test_user, monkeypatch
):
    document = create_document(db_session, test_user.id)
    conversation = create_conversation(db_session, test_user.id, document.id)

    def fail_generation(**kwargs):
        raise RuntimeError("Simulated provider failure")

    monkeypatch.setattr(
        "app.api.routes.chat.answer_financial_question",
        fail_generation,
    )

    response = client.post(
        f"{BASE_URL}/conversations/{conversation.id}/messages",
        json={"content": "What was the revenue?"},
    )

    assert response.status_code == 502

    messages = (
        db_session.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .all()
    )

    assert len(messages) == 1
    assert messages[0].role == "user"


def test_user_cannot_send_message_to_another_users_conversation(
    client, db_session, other_user
):
    document = create_document(db_session, other_user.id)
    conversation = create_conversation(db_session, other_user.id, document.id)

    response = client.post(
        f"{BASE_URL}/conversations/{conversation.id}/messages",
        json={"content": "What was the revenue?"},
    )

    assert response.status_code == 404


def test_list_messages_returns_conversation_history(client, db_session, test_user):
    document = create_document(db_session, test_user.id)
    conversation = create_conversation(db_session, test_user.id, document.id)

    base_time = datetime.now(UTC)

    db_session.add_all(
        [
            Message(
                conversation_id=conversation.id,
                role="user",
                content="What was the revenue?",
                created_at=base_time,
            ),
            Message(
                conversation_id=conversation.id,
                role="assistant",
                content="Revenue was reported in the document.",
                citations=[],
                created_at=base_time + timedelta(seconds=1),
            ),
        ]
    )
    db_session.commit()

    response = client.get(f"{BASE_URL}/conversations/{conversation.id}/messages")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["role"] == "user"
    assert response.json()[1]["role"] == "assistant"


def test_user_cannot_read_another_users_messages(client, db_session, other_user):
    document = create_document(db_session, other_user.id)
    conversation = create_conversation(db_session, other_user.id, document.id)

    response = client.get(f"{BASE_URL}/conversations/{conversation.id}/messages")

    assert response.status_code == 404
