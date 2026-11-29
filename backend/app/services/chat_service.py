
"""Financial chatbot orchestration for InvestorLens."""

from dataclasses import dataclass

from app.llm.citations import resolve_citation_ids
from app.llm.groq_client import generate_completion
from app.llm.prompts import (
    FINANCIAL_ANALYST_SYSTEM_PROMPT,
    build_financial_user_prompt,
)
from app.llm.retrieval import retrieve_financial_evidence
from app.llm.scope import classify_question

INSUFFICIENT_EVIDENCE = (
    "The provided document does not contain enough information "
    "to answer this question reliably."
)

NON_FINANCIAL_RESPONSE = (
    "I can only help with financial reports, company performance, "
    "business operations, and related financial analysis."
)


@dataclass(frozen=True)
class ChatAnswer:
    """Generated answer and verified citation metadata."""

    content: str
    citations: list[dict]


def answer_financial_question(
    question: str,
    user_id: str,
    document_id: str,
) -> ChatAnswer:
    """Generate an evidence-grounded answer for an owned document."""

    scope = classify_question(question)

    if scope == "non_financial":
        return ChatAnswer(
            content=NON_FINANCIAL_RESPONSE,
            citations=[],
        )

    retrieval = retrieve_financial_evidence(
        question=question,
        user_id=user_id,
        document_id=document_id,
    )

    if retrieval.retrieved_count == 0:
        return ChatAnswer(
            content=INSUFFICIENT_EVIDENCE,
            citations=[],
        )

    user_prompt = build_financial_user_prompt(
        question=question,
        context=retrieval.context,
    )

    answer = generate_completion(
        system_prompt=FINANCIAL_ANALYST_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        temperature=0.2,
        max_tokens=2000,
    )

    valid_sources, unknown_ids = resolve_citation_ids(
        answer=answer,
        source_map=retrieval.source_map,
    )

    # Do not return an answer containing unresolvable citations.
    if unknown_ids or not valid_sources:
        return ChatAnswer(
            content=INSUFFICIENT_EVIDENCE,
            citations=[],
        )

    citations = [
        {
            "source_id": source.source_id,
            "document_id": source.document_id,
            "chunk_id": source.chunk_id,
            "page_start": source.page_start,
            "page_end": source.page_end,
            "printed_page": source.printed_page,
            "section": source.section,
            "content_type": source.content_type,
        }
        for source in valid_sources
    ]

    return ChatAnswer(
        content=answer,
        citations=citations,
    )
