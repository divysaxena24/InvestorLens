
"""Tests for the financial evidence retrieval orchestration."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.llm import retrieval


class FakeEmbeddingGenerator:
    def __init__(self):
        self.received_texts = None

    def generate(self, texts):
        self.received_texts = texts
        return [[0.1] * 384]


class FakeQdrantClient:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


@pytest.fixture
def user_id():
    return str(uuid4())


@pytest.fixture
def document_id():
    return str(uuid4())


@pytest.fixture
def fake_point(document_id):
    return SimpleNamespace(
        payload={
            "content": "Revenue increased by 12% during FY2025.",
            "document_id": document_id,
            "chunk_id": "chunk-001",
            "page_start": 10,
            "page_end": 10,
            "printed_page": 8,
            "section": "Financial Results",
            "content_type": "text",
        }
    )


def test_retrieve_financial_evidence_success(
    monkeypatch, user_id, document_id, fake_point
):
    generator = FakeEmbeddingGenerator()
    client = FakeQdrantClient()
    search_args = {}

    def fake_search(**kwargs):
        search_args.update(kwargs)
        return [fake_point]

    monkeypatch.setattr(
        retrieval,
        "get_embedding_generator",
        lambda: generator,
    )
    monkeypatch.setattr(
        retrieval,
        "get_qdrant_client",
        lambda: client,
    )
    monkeypatch.setattr(
        retrieval,
        "search_document_chunks",
        fake_search,
    )

    result = retrieval.retrieve_financial_evidence(
        question="What was the revenue growth?",
        user_id=user_id,
        document_id=document_id,
        limit=5,
    )

    assert generator.received_texts == [
        "What was the revenue growth?"
    ]
    assert search_args["user_id"] == user_id
    assert search_args["document_id"] == document_id
    assert search_args["limit"] == 5
    assert len(search_args["query_vector"]) == 384

    assert result.retrieved_count == 1
    assert "[S1]" in result.context
    assert result.source_map["S1"].page_start == 10
    assert result.source_map["S1"].document_id == document_id

    assert client.closed is True


def test_qdrant_client_closes_when_search_fails(
    monkeypatch, user_id, document_id
):
    client = FakeQdrantClient()

    monkeypatch.setattr(
        retrieval,
        "get_embedding_generator",
        lambda: FakeEmbeddingGenerator(),
    )
    monkeypatch.setattr(
        retrieval,
        "get_qdrant_client",
        lambda: client,
    )

    def failing_search(**kwargs):
        raise RuntimeError("Simulated Qdrant failure")

    monkeypatch.setattr(
        retrieval,
        "search_document_chunks",
        failing_search,
    )

    with pytest.raises(RuntimeError, match="Simulated Qdrant failure"):
        retrieval.retrieve_financial_evidence(
            question="What was the revenue?",
            user_id=user_id,
            document_id=document_id,
        )

    assert client.closed is True


def test_retrieval_rejects_empty_question(user_id, document_id):
    with pytest.raises(ValueError, match="empty"):
        retrieval.retrieve_financial_evidence(
            question="   ",
            user_id=user_id,
            document_id=document_id,
        )


def test_retrieval_rejects_invalid_document_id(user_id):
    with pytest.raises(ValueError):
        retrieval.retrieve_financial_evidence(
            question="What was the revenue?",
            user_id=user_id,
            document_id="invalid-id",
        )
