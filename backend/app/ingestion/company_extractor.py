
"""Deterministic company identity extraction from explicit report labels."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ingestion.models import PageExtraction


@dataclass(frozen=True)
class CompanyIdentity:
    company_name: str | None
    source_pdf_page: int | None
    ambiguous: bool = False


# Higher priority means a more authoritative identity label.
IDENTITY_PATTERNS = (
    (
        3,
        re.compile(
            r"name\s+of\s+the\s+listed\s+entity\s*[:：\-]?\s*(.+)",
            re.IGNORECASE,
        ),
    ),
    (
        2,
        re.compile(
            r"name\s+of\s+the\s+company\s*[:：\-]?\s*(.+)",
            re.IGNORECASE,
        ),
    ),
    (
        1,
        re.compile(
            r"company\s+name\s*[:：\-]?\s*(.+)",
            re.IGNORECASE,
        ),
    ),
)


def _clean_candidate(value: str) -> str | None:
    """Clean a candidate while rejecting empty or malformed values."""
    value = re.sub(r"\*\*|__", "", value)
    value = re.sub(r"`", "", value)
    value = value.strip(" \t-*|:：")

    # Remove common trailing table separators.
    value = re.sub(r"\s*\|+\s*$", "", value).strip()

    if not value or len(value) > 255:
        return None

    # Reject values that look like another report field.
    if re.match(
        r"(address|cin|website|date|financial year|registered office)\s*[:：]",
        value,
        re.IGNORECASE,
    ):
        return None

    return value


def extract_company_identity(
    pages: list[PageExtraction],
) -> CompanyIdentity:
    """Extract a company name only from explicit identity labels."""
    candidates: list[tuple[int, str, int]] = []

    for page in pages:
        for line in page.text.splitlines():
            normalized = re.sub(r"\s+", " ", line).strip()

            for priority, pattern in IDENTITY_PATTERNS:
                match = pattern.search(normalized)
                if not match:
                    continue

                name = _clean_candidate(match.group(1))
                if name:
                    candidates.append((priority, name, page.pdf_page))
                break

    if not candidates:
        return CompanyIdentity(None, None)

    highest_priority = max(item[0] for item in candidates)
    strongest = [
        item for item in candidates if item[0] == highest_priority
    ]

    unique_names = {item[1].casefold() for item in strongest}

    if len(unique_names) != 1:
        return CompanyIdentity(None, None, ambiguous=True)

    selected = strongest[0]
    return CompanyIdentity(
        company_name=selected[1],
        source_pdf_page=selected[2],
    )
