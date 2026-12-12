
"""Orchestrate query embedding and secure Qdrant evidence retrieval."""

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
    """Retrieve relevant chunks from one owned document."""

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

    context, source_map = build_evidence_context(points)

    return RetrievalResult(
        context=context,
        source_map=source_map,
        retrieved_count=len(source_map),
    )
