
"""Orchestrate hybrid financial evidence retrieval."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from app.ingestion.embeddings import EmbeddingGenerator
from app.llm.citations import EvidenceSource, build_evidence_context
from app.vectorstore.client import get_qdrant_client
from app.vectorstore.retrieval import (
    scroll_document_chunks,
    search_document_chunks,
)


@dataclass(frozen=True)
class RetrievalResult:
    """Evidence context and its backend-only citation mapping."""

    context: str
    source_map: dict[str, EvidenceSource]
    retrieved_count: int


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by",
    "for", "from", "in", "is", "it", "of", "on", "or",
    "the", "to", "was", "were", "what", "when", "where",
    "which", "who", "with",
}

TOKEN_PATTERN = re.compile(r"[a-z]+|\d+(?:\.\d+)?", re.IGNORECASE)

AMOUNT_TERMS = {
    "amount", "value", "revenue", "income", "profit",
    "sales", "turnover", "expense", "assets",
    "liabilities", "cash", "debt", "capital", "earnings",
}

PERCENTAGE_TERMS = {
    "percentage", "percent", "growth", "margin",
    "rate", "yield", "return",
}

RATIO_TERMS = {"ratio", "multiple", "times"}

AMOUNT_UNIT_PATTERN = re.compile(
    r"(?:â‚¹|rs\.?|inr|crore|crores|million|billion|lakh|lakhs)",
    re.IGNORECASE,
)

NUMBER_PATTERN = re.compile(r"\d[\d,\s]*(?:\.\s*\d+)?")
PERCENT_PATTERN = re.compile(r"\d[\d.\s]*%")

REVENUE_TERMS = (
    "revenue from operations",
    "total revenue",
    "revenue",
    "turnover",
)


def _tokenize(text: str) -> set[str]:
    """Extract unique meaningful terms."""

    return {
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if token.lower() not in STOP_WORDS and len(token) > 1
    }


def _tokenize_terms(text: str) -> list[str]:
    """Tokenize text while preserving term frequency."""

    return [
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if token.lower() not in STOP_WORDS and len(token) > 1
    ]


def _requested_metric_type(question: str) -> str:
    """Classify the requested financial value."""

    normalized = question.lower()

    if any(
        term in normalized
        for term in ("ratio", "multiple", "times")
    ):
        return "ratio"

    if any(
        term in normalized
        for term in (
            "growth",
            "grew",
            "increased by",
            "percentage",
            "percent",
            "margin",
            "rate",
            "yield",
            "return",
        )
    ):
        return "percentage"

    if any(
        term in normalized
        for term in (
            "amount",
            "value",
            "revenue",
            "income",
            "profit",
            "sales",
            "turnover",
            "expense",
            "assets",
            "liabilities",
            "cash",
            "debt",
            "capital",
            "earnings",
        )
    ):
        return "amount"

    return "general"


def _requested_metric_label(question: str) -> str | None:
    """Identify the specific financial metric requested."""

    normalized = re.sub(r"[^a-z0-9%]+", " ", question.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()

    aliases = {
        "net_profit_margin": (
            "net profit margin",
            "profit margin",
        ),
        "ebit_revenue_ratio": (
            "ebit to total revenue",
            "ebit / total revenue",
            "ebit revenue ratio",
        ),
        "revenue_growth": (
            "revenue growth",
            "revenue grew",
            "revenue increased",
        ),
        "pat": (
            "profit after tax",
            "net profit",
            "pat",
        ),
        "pbt": (
            "profit before tax",
            "pbt",
        ),
        "revenue": (
            "total revenue",
            "revenue from operations",
            "total sales",
        ),
    }

    for metric, phrases in aliases.items():
        if any(phrase in normalized for phrase in phrases):
            return metric

    return None


def _line_metric_score(line: str, metric_type: str) -> float:
    """Score evidence using local metric and value co-occurrence."""

    normalized = re.sub(r"\s+", " ", line.lower()).strip()

    if not normalized:
        return 0.0

    is_ratio_row = "/" in normalized and any(
        term in normalized for term in REVENUE_TERMS
    )

    if metric_type == "amount":
        if is_ratio_row:
            return 0.0

        has_metric = any(
            term in normalized for term in REVENUE_TERMS
        )
        has_unit = bool(AMOUNT_UNIT_PATTERN.search(normalized))
        has_number = bool(NUMBER_PATTERN.search(normalized))

        if has_metric and has_unit and has_number:
            return 1.0

        if has_metric and has_number:
            return 0.65

        return 0.0

    if metric_type == "percentage":
        has_percentage = bool(PERCENT_PATTERN.search(normalized))

        if has_percentage and (
            any(term in normalized for term in REVENUE_TERMS)
            or "growth" in normalized
            or "margin" in normalized
        ):
            return 1.0

        return 0.0

    if metric_type == "ratio":
        return 1.0 if is_ratio_row else 0.0

    return 0.5


def _metric_relevance(
    text: str,
    metric_type: str,
    question: str | None = None,
) -> float:
    """Score evidence against the requested financial metric."""

    normalized = re.sub(r"\s+", " ", text.lower()).strip()

    if not normalized:
        return 0.0

    requested_metric = (
        _requested_metric_label(question)
        if question
        else None
    )

    metric_patterns = {
        "pat": (
            r"\bprofit after tax\b",
	    r"\bprofit for the year\b",
            r"\bnet profit\b",
            r"\bpat\b",
        ),
        "pbt": (
            r"\bprofit before tax\b",
            r"\bpbt\b",
        ),
        "revenue_growth": (
            r"\brevenue\b.{0,100}\b(growth|grew|increased|increase)\b",
            r"\b(growth|grew|increased|increase)\b.{0,100}\brevenue\b",
        ),
        "revenue": (
            r"\brevenue from operations\b",
            r"\btotal revenue\b",
            r"\btotal sales\b",
        ),
        "net_profit_margin": (
            r"\bnet profit margin\b",
            r"\bprofit margin\b",
        ),
        "ebit_revenue_ratio": (
            r"\bebit\s*/\s*total revenue\b",
            r"\bebit to total revenue\b",
            r"\bebit revenue ratio\b",
        ),
    }

    if requested_metric:
        # Do not treat a ratio-table row as reported revenue.
        # The ratio table may also contain a separate "Total Revenue"
        # label, which must not be mistaken for the actual amount.
        is_revenue_ratio_table = bool(
            re.search(
                r"\b(?:ebit|operating profit|profit)\s*/\s*total revenue\b",
                normalized,
            )
        )

        if requested_metric == "revenue" and is_revenue_ratio_table:
            return 0.0

        patterns = metric_patterns[requested_metric]

        return float(
            any(
                re.search(pattern, normalized)
                for pattern in patterns
            )
        )

    # Backward-compatible fallback for existing callers and tests.
    lines = text.splitlines()
    scores = []

    for index, line in enumerate(lines):
        normalized_line = re.sub(
            r"\s+", " ", line.lower()
        ).strip()

        if not normalized_line:
            continue

        is_ratio_row = (
            "/" in normalized_line
            and "total revenue" in normalized_line
        )

        if metric_type == "amount":
            if is_ratio_row:
                continue

            has_revenue_label = bool(
                re.search(
                    r"\brevenue\s+from\s+operations\b"
                    r"|\btotal\s+revenue\b",
                    normalized_line,
                )
            )

            if not has_revenue_label:
                continue

            has_number = bool(
                NUMBER_PATTERN.search(normalized_line)
            )

            context_start = max(0, index - 10)
            context_end = min(len(lines), index + 2)

            table_context = " ".join(
                lines[context_start:context_end]
            ).lower()

            has_unit = bool(
                AMOUNT_UNIT_PATTERN.search(table_context)
            )

            scores.append(
                1.0 if has_number and has_unit else 0.0
            )

        elif metric_type == "percentage":
            surrounding = " ".join(
                lines[max(0, index - 1):index + 2]
            ).lower()

            has_percentage = bool(
                PERCENT_PATTERN.search(normalized_line)
            )

            has_growth_context = (
                "growth" in surrounding
                or "margin" in surrounding
                or "grew" in surrounding
                or "increased" in surrounding
            )

            scores.append(
                1.0 if has_percentage and has_growth_context else 0.0
            )

        elif metric_type == "ratio":
            scores.append(
                1.0 if is_ratio_row else 0.0
            )

        else:
            scores.append(0.5)

    return max(scores, default=0.0)


def _bm25_rank_points(
    question: str,
    points: list,
    limit: int = 50,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[tuple[object, float]]:
    """Rank document chunks using BM25 lexical relevance."""

    if limit <= 0:
        raise ValueError("Limit must be positive")

    query_terms = _tokenize_terms(question)

    if not query_terms or not points:
        return []

    tokenized_documents = []
    document_frequencies = Counter()

    for point in points:
        payload = point.payload or {}
        content = payload.get("content", "")
        section = payload.get("section") or ""

        tokens = _tokenize_terms(f"{section}\n{content}")
        tokenized_documents.append(tokens)
        document_frequencies.update(set(tokens))

    total_documents = len(tokenized_documents)

    average_length = (
        sum(len(tokens) for tokens in tokenized_documents)
        / total_documents
    )

    if average_length == 0:
        return []

    query_frequencies = Counter(query_terms)
    ranked = []

    for point, tokens in zip(points, tokenized_documents):
        term_frequencies = Counter(tokens)
        document_length = len(tokens)
        score = 0.0

        for term, query_frequency in query_frequencies.items():
            frequency = term_frequencies.get(term, 0)

            if frequency == 0:
                continue

            document_frequency = document_frequencies[term]

            inverse_document_frequency = math.log(
                1
                + (
                    total_documents - document_frequency + 0.5
                )
                / (document_frequency + 0.5)
            )

            denominator = frequency + k1 * (
                1 - b + b * document_length / average_length
            )

            term_score = (
                inverse_document_frequency
                * frequency
                * (k1 + 1)
                / denominator
            )

            score += query_frequency * term_score

        if score > 0:
            ranked.append((point, score))

    ranked.sort(key=lambda item: item[1], reverse=True)

    return ranked[:limit]


def _reciprocal_rank_fusion(
    dense_points: list,
    bm25_ranked: list[tuple[object, float]],
    limit: int = 50,
    k: int = 60,
) -> list[tuple[object, float]]:
    """Merge dense and BM25 rankings using Reciprocal Rank Fusion."""

    if limit <= 0:
        raise ValueError("Limit must be positive")

    if k <= 0:
        raise ValueError("RRF k must be positive")

    scores = {}
    point_map = {}

    for rank, point in enumerate(dense_points, start=1):
        point_id = point.id
        point_map[point_id] = point
        scores[point_id] = (
            scores.get(point_id, 0.0) + 1 / (k + rank)
        )

    for rank, (point, _) in enumerate(bm25_ranked, start=1):
        point_id = point.id
        point_map[point_id] = point
        scores[point_id] = (
            scores.get(point_id, 0.0) + 1 / (k + rank)
        )

    ranked_ids = sorted(
        scores,
        key=lambda point_id: scores[point_id],
        reverse=True,
    )

    return [
        (point_map[point_id], scores[point_id])
        for point_id in ranked_ids[:limit]
    ]


def _rerank_points(
    question: str,
    points: list,
    rrf_scores: dict | None = None,
) -> list:
    """Combine RRF, semantic, lexical, and financial relevance."""

    query_terms = _tokenize(question)

    if not query_terms:
        return points

    metric_type = _requested_metric_type(question)
    rrf_scores = rrf_scores or {}

    max_rrf_score = max(rrf_scores.values(), default=0.0)

    def ranking(point):
        payload = point.payload or {}
        content = payload.get("content", "")
        section = payload.get("section") or ""
        searchable_text = f"{section}\n{content}"

        content_terms = _tokenize(searchable_text)
        overlap = len(query_terms & content_terms) / len(query_terms)

        semantic_score = float(
            getattr(point, "score", 0.0) or 0.0
        )
        semantic_score = max(
            0.0, min(1.0, semantic_score)
        )

        point_id = getattr(point, "id", None)
        rrf_score = rrf_scores.get(point_id, 0.0)

        normalized_rrf = (
            rrf_score / max_rrf_score
            if max_rrf_score > 0
            else 0.0
        )

        metric_score = _metric_relevance(
            searchable_text,
            metric_type,
            question,
        )

        return (
            0.25 * normalized_rrf
            + 0.15 * semantic_score
            + 0.20 * overlap
            + 0.40 * metric_score
        )

    return sorted(points, key=ranking, reverse=True)


@lru_cache(maxsize=1)
def get_embedding_generator() -> EmbeddingGenerator:
    """Load and reuse one embedding model instance."""

    return EmbeddingGenerator(device="cpu")


def retrieve_financial_evidence(
    question: str,
    user_id: str,
    document_id: str,
    limit: int = 50,
) -> RetrievalResult:
    """Retrieve and rerank evidence using dense and BM25 search."""

    if not question.strip():
        raise ValueError("Question cannot be empty")

    safe_user_id = str(UUID(user_id))
    safe_document_id = str(UUID(document_id))

    generator = get_embedding_generator()
    query_vector = generator.generate([question])[0]

    client = get_qdrant_client()

    try:
        dense_points = search_document_chunks(
            client=client,
            query_vector=query_vector,
            user_id=safe_user_id,
            document_id=safe_document_id,
            limit=limit,
        )

        document_points = scroll_document_chunks(
            client=client,
            user_id=safe_user_id,
            document_id=safe_document_id,
        )
    finally:
        client.close()

    bm25_ranked = _bm25_rank_points(
        question=question,
        points=document_points,
        limit=limit,
    )

    fused_ranked = _reciprocal_rank_fusion(
        dense_points=dense_points,
        bm25_ranked=bm25_ranked,
        limit=limit,
    )

    fused_points = [
        point for point, _ in fused_ranked
    ]

    rrf_scores = {
        point.id: score
        for point, score in fused_ranked
    }

    ranked_points = _rerank_points(
        question=question,
        points=fused_points,
        rrf_scores=rrf_scores,
    )

    context, source_map = build_evidence_context(ranked_points)

    return RetrievalResult(
        context=context,
        source_map=source_map,
        retrieved_count=len(source_map),
    )
