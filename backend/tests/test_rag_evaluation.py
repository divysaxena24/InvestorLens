
"""Deterministic evaluation of financial retrieval ranking quality."""

from types import SimpleNamespace

import pytest

from app.llm import retrieval


@pytest.fixture
def evaluation_corpus():
    """Provide known evidence and distractors for retrieval evaluation."""

    return [
        SimpleNamespace(
            id="revenue",
            score=0.72,
            payload={
                "section": "Consolidated Financial Results",
                "content": (
                    "Revenue from operations for FY 2025 was "
                    "₹255,324 crore."
                ),
                "page_start": 70,
                "page_end": 70,
                "printed_page": 68,
            },
        ),
        SimpleNamespace(
            id="revenue_ratio",
            score=0.78,
            payload={
                "section": "Financial Ratios",
                "content": (
                    "EBIT / Total Revenue ratio was 24.3%. "
                    "Revenue ratio analysis for FY 2025."
                ),
                "page_start": 96,
                "page_end": 96,
                "printed_page": 94,
            },
        ),
        SimpleNamespace(
            id="pat",
            score=0.69,
            payload={
                "section": "Consolidated Financial Results",
                "content": (
                    "Profit after tax for FY 2025 was "
                    "₹48,553 crore."
                ),
                "page_start": 71,
                "page_end": 71,
                "printed_page": 69,
            },
        ),
        SimpleNamespace(
            id="revenue_growth",
            score=0.65,
            payload={
                "section": "Management Discussion",
                "content": (
                    "Revenue from operations grew by 6.0% "
                    "during FY 2025."
                ),
                "page_start": 72,
                "page_end": 72,
                "printed_page": 70,
            },
        ),
        SimpleNamespace(
            id="employee_cost",
            score=0.55,
            payload={
                "section": "Operating Expenses",
                "content": (
                    "Employee cost increased during FY 2025."
                ),
                "page_start": 80,
                "page_end": 80,
                "printed_page": 78,
            },
        ),
    ]


EVALUATION_CASES = [
    {
        "question": "What was total revenue for FY 2025?",
        "expected": "revenue",
        "metric_type": "amount",
    },
    {
        "question": "What was profit after tax for FY 2025?",
        "expected": "pat",
        "metric_type": "amount",
    },
    {
        "question": "What was revenue growth percentage in FY 2025?",
        "expected": "revenue_growth",
        "metric_type": "percentage",
    },
    {
        "question": "What was EBIT to total revenue ratio?",
        "expected": "revenue_ratio",
        "metric_type": "ratio",
    },
]


@pytest.mark.parametrize("case", EVALUATION_CASES)
def test_hybrid_retrieval_ranks_expected_evidence(
    evaluation_corpus,
    case,
):
    """Verify that financial reranking prioritizes expected evidence."""

    question = case["question"]

    bm25_ranked = retrieval._bm25_rank_points(
        question=question,
        points=evaluation_corpus,
        limit=len(evaluation_corpus),
    )

    dense_points = sorted(
        evaluation_corpus,
        key=lambda point: point.score,
        reverse=True,
    )

    fused_ranked = retrieval._reciprocal_rank_fusion(
        dense_points=dense_points,
        bm25_ranked=bm25_ranked,
        limit=len(evaluation_corpus),
    )

    fused_points = [
        point for point, _ in fused_ranked
    ]

    rrf_scores = {
        point.id: score
        for point, score in fused_ranked
    }

    ranked = retrieval._rerank_points(
        question=question,
        points=fused_points,
        rrf_scores=rrf_scores,
    )

    assert ranked
    assert ranked[0].id == case["expected"]


@pytest.mark.parametrize("case", EVALUATION_CASES)
def test_hybrid_retrieval_recall_at_five(
    evaluation_corpus,
    case,
):
    """Verify expected evidence is retained within the top five results."""

    question = case["question"]

    bm25_ranked = retrieval._bm25_rank_points(
        question=question,
        points=evaluation_corpus,
        limit=5,
    )

    dense_points = sorted(
        evaluation_corpus,
        key=lambda point: point.score,
        reverse=True,
    )

    fused_ranked = retrieval._reciprocal_rank_fusion(
        dense_points=dense_points,
        bm25_ranked=bm25_ranked,
        limit=5,
    )

    fused_points = [
        point for point, _ in fused_ranked
    ]

    rrf_scores = {
        point.id: score
        for point, score in fused_ranked
    }

    ranked = retrieval._rerank_points(
        question=question,
        points=fused_points,
        rrf_scores=rrf_scores,
    )

    retrieved_ids = {
        point.id for point in ranked[:5]
    }

    assert case["expected"] in retrieved_ids


def test_hybrid_retrieval_preserves_source_page(evaluation_corpus):
    """Verify ranking does not lose source-page provenance."""

    question = "What was total revenue for FY 2025?"

    bm25_ranked = retrieval._bm25_rank_points(
        question,
        evaluation_corpus,
        limit=5,
    )

    fused_ranked = retrieval._reciprocal_rank_fusion(
        dense_points=evaluation_corpus,
        bm25_ranked=bm25_ranked,
        limit=5,
    )

    fused_points = [
        point for point, _ in fused_ranked
    ]

    rrf_scores = {
        point.id: score
        for point, score in fused_ranked
    }

    ranked = retrieval._rerank_points(
        question,
        fused_points,
        rrf_scores,
    )

    assert ranked[0].id == "revenue"
    assert ranked[0].payload["page_start"] == 70
    assert ranked[0].payload["printed_page"] == 68
