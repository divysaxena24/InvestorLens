
"""Evidence formatting and citation resolution for InvestorLens."""

import re
from dataclasses import dataclass
from typing import Any

CITATION_PATTERN = re.compile(r"\[(S\d+)\]")

DEFAULT_MAX_CONTEXT_CHARS = 8000


@dataclass(frozen=True)
class EvidenceSource:
    """Backend-only provenance for a retrieved evidence chunk."""

    source_id: str
    document_id: str
    chunk_id: str
    page_start: int
    page_end: int
    printed_page: int | None
    section: str | None
    content_type: str


def build_evidence_context(
    points: list[Any],
    max_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
) -> tuple[str, dict[str, EvidenceSource]]:
    """Format evidence within a strict character budget."""

    if max_chars <= 0:
        raise ValueError("Context character budget must be positive")

    context_parts: list[str] = []
    source_map: dict[str, EvidenceSource] = {}
    current_chars = 0

    for point in points:
        payload = point.payload or {}

        content = payload.get("content")
        document_id = payload.get("document_id")
        chunk_id = payload.get("chunk_id")
        page_start = payload.get("page_start")
        page_end = payload.get("page_end")

        if not isinstance(content, str) or not content.strip():
            continue

        if not isinstance(document_id, str) or not document_id:
            continue

        if not isinstance(chunk_id, str) or not chunk_id:
            continue

        if not isinstance(page_start, int) or not isinstance(page_end, int):
            continue

        if page_start <= 0 or page_end < page_start:
            continue

        printed_page = payload.get("printed_page")
        if not isinstance(printed_page, int):
            printed_page = None

        section = payload.get("section")
        if not isinstance(section, str):
            section = None

        content_type = payload.get("content_type")
        if not isinstance(content_type, str):
            content_type = "unknown"

        source_id = f"S{len(source_map) + 1}"

        source = EvidenceSource(
            source_id=source_id,
            document_id=document_id,
            chunk_id=chunk_id,
            page_start=page_start,
            page_end=page_end,
            printed_page=printed_page,
            section=section,
            content_type=content_type,
        )

        formatted = (
            f"[{source_id}]\n"
            f"Section: {section or 'Not specified'}\n"
            f"PDF pages: {page_start}-{page_end}\n"
            f"Content type: {content_type}\n"
            f"Evidence:\n{content.strip()}"
        )

        separator = "\n\n---\n\n" if context_parts else ""
        required_chars = len(separator) + len(formatted)

        # Never cut a chunk in the middle. Skip it if it does not fit.
        if current_chars + required_chars > max_chars:
            continue

        context_parts.append(formatted)
        source_map[source_id] = source
        current_chars += required_chars

    return "\n\n---\n\n".join(context_parts), source_map


def resolve_citation_ids(
    answer: str,
    source_map: dict[str, EvidenceSource],
) -> tuple[list[EvidenceSource], list[str]]:
    """Resolve valid citation IDs and identify unknown IDs."""

    cited_ids = list(dict.fromkeys(CITATION_PATTERN.findall(answer)))

    valid_sources = [
        source_map[source_id]
        for source_id in cited_ids
        if source_id in source_map
    ]

    unknown_ids = [
        source_id
        for source_id in cited_ids
        if source_id not in source_map
    ]

    return valid_sources, unknown_ids
