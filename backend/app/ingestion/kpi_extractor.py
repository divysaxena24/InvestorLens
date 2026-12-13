"""Deterministic financial KPI extraction utilities."""

import re
from decimal import Decimal, InvalidOperation


METRIC_ALIASES: dict[str, tuple[str, ...]] = {
    "revenue_from_operations": (
        "revenue from operations",
        "revenue from operation",
    ),
    "total_expenses": (
        "total expenses",
        "total expenditure",
    ),
    "operating_profit": (
        "operating profit",
        "profit from operations",
        "ebit",
    ),
    "profit_before_tax": (
        "profit before tax",
        "profit before exceptional item and tax",
        "pbt",
    ),
    "profit_after_tax": (
        "profit for the year",
        "profit for the period",
        "profit after tax",
        "pat",
    ),
    "earnings_per_share": (
        "earnings per share",
        "basic earnings per share",
        "diluted earnings per share",
        "eps",
    ),
    "total_assets": ("total assets",),
    "total_liabilities": ("total liabilities",),
    "cash_and_cash_equivalents": ("cash and cash equivalents",),
    "total_borrowings": ("total borrowings", "borrowings"),
}


def parse_numeric_value(raw_value: str) -> tuple[Decimal | None, bool]:
    """Parse clean financial numbers without guessing corrupted values."""
    raw = raw_value.strip()

    if not raw:
        return None, True

    if any(char in raw for char in ("\ufffd", "ï¿½", "□", "?")):
        return None, True

    negative = raw.startswith("(") and raw.endswith(")")

    if raw.startswith("(") != raw.endswith(")"):
        return None, True

    if negative:
        raw = raw[1:-1].strip()

    raw = re.sub(r"^(?:₹|INR|Rs\.?)\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*,\s*", ",", raw)

    valid_number = (
        re.fullmatch(r"\d+(?:\.\d+)?", raw)
        or re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw)
        or re.fullmatch(r"\d{1,2}(?:,\d{2})+,\d{3}(?:\.\d+)?", raw)
    )

    if not valid_number:
        return None, True

    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None, True

    return (-value if negative else value), False


def identify_metric(label: str) -> str | None:
    """Identify a standardized KPI from a financial statement label."""
    normalized = re.sub(r"\s+", " ", label.lower()).strip()
    normalized = normalized.rstrip(":.")

    for metric_key, aliases in METRIC_ALIASES.items():
        if normalized in aliases:
            return metric_key

    return None