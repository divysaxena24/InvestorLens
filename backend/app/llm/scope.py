
"""Conservative scope classification for InvestorLens."""

import re
from typing import Literal

Scope = Literal["financial", "non_financial", "ambiguous"]

FINANCIAL_TERMS = {
    "revenue",
    "profit",
    "loss",
    "earnings",
    "ebitda",
    "eps",
    "dividend",
    "cash flow",
    "balance sheet",
    "income statement",
    "financial statement",
    "financial performance",
    "valuation",
    "stock",
    "share price",
    "market capitalization",
    "debt",
    "equity",
    "assets",
    "liabilities",
    "margin",
    "cagr",
    "annual report",
    "quarterly results",
    "financial ratio",
    "investor",
    "investment",
    "company performance",
}

COMPANY_TERMS = {
    "company",
    "business model",
    "annual report",
    "management discussion",
    "corporate",
    "business performance",
    "segment",
    "subsidiary",
    "competitor",
}

NON_FINANCIAL_PATTERNS = [
    r"\b(recipe|cook|cooking|bake|ingredients)\b",
    r"\b(weather|temperature forecast)\b",
    r"\b(football|cricket|basketball|tennis) (score|match|schedule)\b",
    r"\b(write|compose) (a )?(poem|song|fictional story)\b",
    r"\b(joke|meme|riddle)\b",
]


def classify_question(question: str) -> Scope:
    """Classify a question without rejecting ambiguous financial queries."""

    normalized = " ".join(question.lower().split())

    if not normalized:
        return "ambiguous"

    if any(
        term in normalized
        for term in FINANCIAL_TERMS | COMPANY_TERMS
    ):
        return "financial"

    if any(
        re.search(pattern, normalized)
        for pattern in NON_FINANCIAL_PATTERNS
    ):
        return "non_financial"

    return "ambiguous"
