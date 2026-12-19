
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
        id="point-001",
        payload={
            "content": "Revenue increased by 12% during FY2025.",
            "document_id": document_id,
            "chunk_id": "chunk-001",
            "page_start": 10,
            "page_end": 10,
            "printed_page": 8,
            "section": "Financial Results",
            "content_type": "text",
        },
    )


def test_retrieve_financial_evidence_success(
    monkeypatch, user_id, document_id, fake_point
):
    generator = FakeEmbeddingGenerator()
    client = FakeQdrantClient()

    search_args = {}
    scroll_args = {}

    def fake_search(**kwargs):
        search_args.update(kwargs)
        return [fake_point]

    def fake_scroll(**kwargs):
        scroll_args.update(kwargs)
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
    monkeypatch.setattr(
        retrieval,
        "scroll_document_chunks",
        fake_scroll,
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

    assert search_args["client"] is client
    assert search_args["user_id"] == user_id
    assert search_args["document_id"] == document_id
    assert search_args["limit"] == 5
    assert len(search_args["query_vector"]) == 384

    assert scroll_args["client"] is client
    assert scroll_args["user_id"] == user_id
    assert scroll_args["document_id"] == document_id

    assert result.retrieved_count == 1
    assert "[S1]" in result.context
    assert result.source_map["S1"].page_start == 10
    assert result.source_map["S1"].document_id == document_id

    assert client.closed is True


@pytest.mark.parametrize(
    "failure_source",
    ["dense", "scroll"],
)
def test_qdrant_client_closes_when_retrieval_fails(
    monkeypatch,
    user_id,
    document_id,
    failure_source,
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

    def successful_search(**kwargs):
        return []

    def failing_search(**kwargs):
        raise RuntimeError("Simulated Qdrant failure")

    def successful_scroll(**kwargs):
        return []

    def failing_scroll(**kwargs):
        raise RuntimeError("Simulated Qdrant failure")

    monkeypatch.setattr(
        retrieval,
        "search_document_chunks",
        (
            failing_search
            if failure_source == "dense"
            else successful_search
        ),
    )

    monkeypatch.setattr(
        retrieval,
        "scroll_document_chunks",
        (
            failing_scroll
            if failure_source == "scroll"
            else successful_scroll
        ),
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


def test_amount_reranking_prefers_actual_revenue_over_ratio():
    ratio = SimpleNamespace(
        payload={
            "content": (
                "|EBIT / Total Revenue||24.3|\n"
                "|Total Revenue||6.0|"
            )
        },
        score=0.52,
    )

    actual_revenue = SimpleNamespace(
        payload={
            "content": (
                "On a consolidated basis, the revenue from operations "
                "for FY 2025 was ₹255,324 crore."
            )
        },
        score=0.46,
    )

    ranked = retrieval._rerank_points(
        "What was TCS total revenue for FY 2024-25?",
        [ratio, actual_revenue],
    )

    assert ranked[0] is actual_revenue


def test_percentage_reranking_prefers_growth_percentage():
    amount = SimpleNamespace(
        payload={
            "content": "|Revenue from operations|255,324|"
        },
        score=0.52,
    )

    growth = SimpleNamespace(
        payload={
            "content": (
                "On a reported basis, TCS revenue grew 6.0% in FY 2025."
            )
        },
        score=0.46,
    )

    ranked = retrieval._rerank_points(
        "What was TCS revenue growth percentage?",
        [amount, growth],
    )

    assert ranked[0] is growth


def test_ratio_reranking_prefers_revenue_ratio():
    amount = SimpleNamespace(
        payload={
            "content": "Revenue from operations was ₹255,324 crore."
        },
        score=0.52,
    )

    ratio = SimpleNamespace(
        payload={
            "content": "|EBIT / Total Revenue||24.3|"
        },
        score=0.46,
    )

    ranked = retrieval._rerank_points(
        "What was EBIT to total revenue ratio?",
        [amount, ratio],
    )

    assert ranked[0] is ratio


def test_amount_relevance_rejects_ratio_table():
    text = (
        "|Employee Cost / Total Revenue||57.1|\n"
        "|EBIT / Total Revenue||24.3|"
    )

    score = retrieval._metric_relevance(text, "amount")

    assert score == 0.0


def test_bm25_prefers_exact_keyword_match():
    points = [
        SimpleNamespace(
            id="1",
            payload={
                "content": (
                    "The company reported strong financial performance."
                ),
                "section": "Overview",
            },
        ),
        SimpleNamespace(
            id="2",
            payload={
                "content": (
                    "Revenue from operations increased significantly."
                ),
                "section": "Financial Results",
            },
        ),
    ]

    ranked = retrieval._bm25_rank_points(
        "revenue operations",
        points,
    )

    assert ranked
    assert ranked[0][0].id == "2"
    assert ranked[0][1] > 0


def test_bm25_uses_term_frequency():
    points = [
        SimpleNamespace(
            id="1",
            payload={"content": "Revenue growth"},
        ),
        SimpleNamespace(
            id="2",
            payload={"content": "Revenue revenue"},
        ),
    ]

    ranked = retrieval._bm25_rank_points(
        "revenue",
        points,
    )

    assert ranked[0][0].id == "2"
    assert ranked[0][1] > ranked[1][1]


def test_bm25_excludes_non_matching_chunks():
    points = [
        SimpleNamespace(
            id="1",
            payload={
                "content": "Revenue increased by 12 percent."
            },
        ),
        SimpleNamespace(
            id="2",
            payload={
                "content": "Employee training and recruitment."
            },
        ),
    ]

    ranked = retrieval._bm25_rank_points(
        "revenue",
        points,
    )

    assert len(ranked) == 1
    assert ranked[0][0].id == "1"


def test_bm25_returns_empty_for_no_matches():
    points = [
        SimpleNamespace(
            id="1",
            payload={
                "content": "Employee training and recruitment."
            },
        ),
    ]

    ranked = retrieval._bm25_rank_points(
        "revenue",
        points,
    )

    assert ranked == []


def test_bm25_rejects_non_positive_limit():
    with pytest.raises(ValueError, match="Limit must be positive"):
        retrieval._bm25_rank_points(
            "revenue",
            [],
            limit=0,
        )


def test_rrf_combines_dense_and_bm25_rankings():
    dense_points = [
        SimpleNamespace(id="1", payload={"content": "Revenue"}),
        SimpleNamespace(id="2", payload={"content": "Profit"}),
    ]

    bm25_ranked = [
        (
            SimpleNamespace(id="2", payload={"content": "Profit"}),
            5.0,
        ),
        (
            SimpleNamespace(id="3", payload={"content": "Expenses"}),
            3.0,
        ),
    ]

    ranked = retrieval._reciprocal_rank_fusion(
        dense_points,
        bm25_ranked,
    )

    assert [point.id for point, _ in ranked] == ["2", "1", "3"]


def test_rrf_does_not_duplicate_common_points():
    dense_points = [
        SimpleNamespace(id="1", payload={"content": "Revenue"}),
    ]

    bm25_ranked = [
        (
            SimpleNamespace(id="1", payload={"content": "Revenue"}),
            5.0,
        ),
    ]

    ranked = retrieval._reciprocal_rank_fusion(
        dense_points,
        bm25_ranked,
    )

    assert len(ranked) == 1
    assert ranked[0][0].id == "1"


def test_rrf_respects_result_limit():
    dense_points = [
        SimpleNamespace(id=str(index), payload={})
        for index in range(5)
    ]

    ranked = retrieval._reciprocal_rank_fusion(
        dense_points,
        [],
        limit=3,
    )

    assert len(ranked) == 3


def test_rrf_rejects_invalid_parameters():
    with pytest.raises(ValueError, match="Limit must be positive"):
        retrieval._reciprocal_rank_fusion([], [], limit=0)

    with pytest.raises(ValueError, match="RRF k must be positive"):
        retrieval._reciprocal_rank_fusion([], [], k=0)
