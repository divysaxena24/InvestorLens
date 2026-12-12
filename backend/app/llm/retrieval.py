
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


def _tokenize(text: str) -> set[str]:
    """Extract meaningful terms for lightweight lexical reranking."""

    return {
        token.lower()
        for token in TOKEN_PATTERN.findall(text)
        if token.lower() not in STOP_WORDS and len(token) > 1
    }


def _rerank_points(question: str, points: list) -> list:
    """Combine semantic similarity with lexical relevance."""

    query_terms = _tokenize(question)

    if not query_terms:
        return points

    def ranking(point):
        payload = point.payload or {}
        content = payload.get("content", "")
        section = payload.get("section") or ""
        searchable_text = f"{section} {content}"
        content_terms = _tokenize(searchable_text)

        overlap = len(query_terms & content_terms) / len(query_terms)
        phrase_match = (
            1.0
            if question.lower().strip() in searchable_text.lower()
            else 0.0
        )
        semantic_score = float(getattr(point, "score", 0.0) or 0.0)

        combined_score = (
            0.55 * semantic_score
            + 0.35 * overlap
            + 0.10 * phrase_match
        )

        return combined_score

    return sorted(points, key=ranking, reverse=True)


@lru_cache(maxsize=1)
def get_embedding_generator() -> EmbeddingGenerator:
    """Load and reuse one embedding model instance."""

    return EmbeddingGenerator(device="cpu")


def retrieve_financial_evidence(
    question: str,
    user_id: str,
    document_id: str,
    limit: int = 10,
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
