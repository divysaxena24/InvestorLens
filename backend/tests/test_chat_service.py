
"""Tests for InvestorLens financial chat orchestration."""

from app.llm.citations import EvidenceSource
from app.llm.retrieval import RetrievalResult
from app.services import chat_service


def make_source():
    return EvidenceSource(
        source_id="S1",
        document_id="document-123",
        chunk_id="chunk-001",
        page_start=10,
        page_end=11,
        printed_page=8,
        section="Financial Results",
        content_type="text",
    )


def test_non_financial_question_is_rejected_without_retrieval(
    monkeypatch,
):
    monkeypatch.setattr(
        chat_service,
        "classify_question",
        lambda question: "non_financial",
    )

    def unexpected_retrieval(**kwargs):
        raise AssertionError("Retrieval should not be called")

    monkeypatch.setattr(
        chat_service,
        "retrieve_financial_evidence",
        unexpected_retrieval,
    )

    result = chat_service.answer_financial_question(
        question="Give me a cake recipe",
        user_id="user-123",
        document_id="document-123",
    )

    assert "only help with financial" in result.content
    assert result.citations == []


def test_no_evidence_returns_insufficient_evidence(
    monkeypatch,
):
    monkeypatch.setattr(
        chat_service,
        "classify_question",
        lambda question: "financial",
    )

    monkeypatch.setattr(
        chat_service,
        "retrieve_financial_evidence",
        lambda **kwargs: RetrievalResult(
            context="",
            source_map={},
            retrieved_count=0,
        ),
    )

    def unexpected_completion(**kwargs):
        raise AssertionError("Groq should not be called")

    monkeypatch.setattr(
        chat_service,
        "generate_completion",
        unexpected_completion,
    )

    result = chat_service.answer_financial_question(
        question="What was the revenue?",
        user_id="user-123",
        document_id="document-123",
    )

    assert "not contain enough information" in result.content
    assert result.citations == []


def test_valid_answer_returns_resolved_citations(
    monkeypatch,
):
    source = make_source()

    monkeypatch.setattr(
        chat_service,
        "classify_question",
        lambda question: "financial",
    )

    monkeypatch.setattr(
        chat_service,
        "retrieve_financial_evidence",
        lambda **kwargs: RetrievalResult(
            context="[S1]\nRevenue increased by 12%.",
            source_map={"S1": source},
            retrieved_count=1,
        ),
    )

    captured_prompt = {}

    def fake_completion(**kwargs):
        captured_prompt.update(kwargs)
        return "Revenue increased by 12% [S1]."

    monkeypatch.setattr(
        chat_service,
        "generate_completion",
        fake_completion,
    )

    result = chat_service.answer_financial_question(
        question="What was the revenue growth?",
        user_id="user-123",
        document_id="document-123",
    )

    assert result.content == "Revenue increased by 12% [S1]."
    assert len(result.citations) == 1
    assert result.citations[0]["source_id"] == "S1"
    assert result.citations[0]["page_start"] == 10
    assert result.citations[0]["document_id"] == "document-123"

    assert "Revenue increased by 12%" in captured_prompt["user_prompt"]


def test_unknown_citation_returns_insufficient_evidence(
    monkeypatch,
):
    source = make_source()

    monkeypatch.setattr(
        chat_service,
        "classify_question",
        lambda question: "financial",
    )

    monkeypatch.setattr(
        chat_service,
        "retrieve_financial_evidence",
        lambda **kwargs: RetrievalResult(
            context="[S1]\nRevenue increased by 12%.",
            source_map={"S1": source},
            retrieved_count=1,
        ),
    )

    monkeypatch.setattr(
        chat_service,
        "generate_completion",
        lambda **kwargs: "Revenue increased by 12% [S99].",
    )

    result = chat_service.answer_financial_question(
        question="What was the revenue growth?",
        user_id="user-123",
        document_id="document-123",
    )

    assert "not contain enough information" in result.content
    assert result.citations == []


def test_answer_without_citations_is_rejected(
    monkeypatch,
):
    source = make_source()

    monkeypatch.setattr(
        chat_service,
        "classify_question",
        lambda question: "financial",
    )

    monkeypatch.setattr(
        chat_service,
        "retrieve_financial_evidence",
        lambda **kwargs: RetrievalResult(
            context="[S1]\nRevenue increased by 12%.",
            source_map={"S1": source},
            retrieved_count=1,
        ),
    )

    monkeypatch.setattr(
        chat_service,
        "generate_completion",
        lambda **kwargs: "Revenue increased by 12%.",
    )

    result = chat_service.answer_financial_question(
        question="What was the revenue growth?",
        user_id="user-123",
        document_id="document-123",
    )

    assert "not contain enough information" in result.content
    assert result.citations == []
