
"""Orchestrate query embedding and secure Qdrant evidence retrieval."""

import re
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID

from app.ingestion.embeddings import EmbeddingGenerator
from app.llm.citations import EvidenceSource, build_evidence_context
from app.vectorstore.client import get_qdrant_client
from app.vectorstore.retrieval import search_document_chunks


@dataclass(frozen=True)
class RetrievalResult:
    """Evidence context and its backend-only citation mapping."""

    context: str
    source_map: dict[str, EvidenceSource]
    retrieved_count: int


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "in", "is", "it", "of", "on", "or", "the", "to", "was", "were",
    "what", "when", "where", "which", "who", "with",
}

TOKEN_PATTERN = re.compile(r"[a-z]+|\d+(?:\.\d+)?", re.IGNORECASE)

AMOUNT_TERMS = {
    "amount", "value", "revenue", "income", "profit", "sales",
    "turnover", "expense", "assets", "liabilities", "cash",
    "debt", "capital", "earnings",
}

PERCENTAGE_TERMS = {
    "percentage", "percent", "growth", "margin", "rate",
    "yield", "return",
}

RATIO_TERMS = {"ratio", "multiple", "times"}

AMOUNT_UNIT_PATTERN = re.compile(
    r"(?:₹|rs\.?|inr|crore|crores|million|billion|lakh|lakhs)",
    re.IGNORECASE,
)

NUMBER_PATTERN = re.compile(
    r"\d[\d,\s]*(?:\.\s*\d+)?"
)

PERCENT_PATTERN = re.compile(
    r"\d[\d.\s]*%"
)

REVENUE_TERMS = (
    "revenue from operations",
    "total revenue",
    "revenue",
    "turnover",
)


def _tokenize(text: str) -> set[str]:
    """Extract meaningful terms for lightweight lexical reranking."""

    return {
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if token.lower() not in STOP_WORDS and len(token) > 1
    }


def _requested_metric_type(question: str) -> str:
    """Classify the requested financial value."""

    terms = _tokenize(question)

    if terms & RATIO_TERMS:
        return "ratio"

    if terms & PERCENTAGE_TERMS:
        return "percentage"

    if terms & AMOUNT_TERMS:
        return "amount"

    return "general"


def _line_metric_score(line: str, metric_type: str) -> float:
    """Score evidence using local metric and value co-occurrence."""

    normalized = re.sub(r"\s+", " ", line.lower()).strip()

    if not normalized:
        return 0.0

    is_ratio_row = (
        "/" in normalized
        and any(term in normalized for term in REVENUE_TERMS)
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
        if is_ratio_row:
            return 1.0
        return 0.0

    return 0.5



def _metric_relevance(text: str, metric_type: str) -> float:
    """Score financial evidence using metric labels and table context."""

    lines = text.splitlines()
    scores = []

    for index, line in enumerate(lines):
        normalized = re.sub(r"\s+", " ", line.lower()).strip()

        if not normalized:
            continue

        is_ratio_row = (
            "/" in normalized
            and "total revenue" in normalized
        )

        if metric_type == "amount":
            if is_ratio_row:
                continue

            # Require an actual revenue metric, not revenue recognition.
            has_revenue_label = bool(
                re.search(
                    r"\brevenue\s+from\s+operations\b|\btotal\s+revenue\b",
                    normalized,
                )
            )

            if not has_revenue_label:
                continue

            has_number = bool(NUMBER_PATTERN.search(normalized))

            # Table unit headers can be several lines before the data row.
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
                PERCENT_PATTERN.search(normalized)
            )

            has_growth_context = (
                "growth" in surrounding
                or "margin" in surrounding
            )

            scores.append(
                1.0
                if has_percentage and has_growth_context
                else 0.0
            )

        elif metric_type == "ratio":
            scores.append(
                1.0 if is_ratio_row else 0.0
            )

        else:
            scores.append(0.5)

    return max(scores, default=0.0)


def _rerank_points(question: str, points: list) -> list:
    """Combine semantic, lexical, and local metric relevance."""

    query_terms = _tokenize(question)

    if not query_terms:
        return points

    metric_type = _requested_metric_type(question)

    def ranking(point):
        payload = point.payload or {}
        content = payload.get("content", "")
        section = payload.get("section") or ""
        searchable_text = f"{section}\n{content}"

        content_terms = _tokenize(searchable_text)

        overlap = (
            len(query_terms & content_terms) / len(query_terms)
        )

        semantic_score = float(
            getattr(point, "score", 0.0) or 0.0
        )

        metric_score = _metric_relevance(
            content,
            metric_type,
        )

        return (
            0.40 * semantic_score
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
    """Retrieve and rerank evidence from one owned document."""

    if not question.strip():
        raise ValueError("Question cannot be empty")

    safe_user_id = str(UUID(user_id))
    safe_document_id = str(UUID(document_id))

    generator = get_embedding_generator()
    query_vector = generator.generate([question])[0]

    client = get_qdrant_client()

    try:
        points = search_document_chunks(
            client=client,
            query_vector=query_vector,
            user_id=safe_user_id,
            document_id=safe_document_id,
            limit=limit,
        )
    finally:
        client.close()

    ranked_points = _rerank_points(question, points)
    context, source_map = build_evidence_context(ranked_points)

    return RetrievalResult(
        context=context,
        source_map=source_map,
        retrieved_count=len(source_map),
    )
