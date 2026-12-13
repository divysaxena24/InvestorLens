"""Deterministic financial KPI extraction utilities."""

import re
from decimal import Decimal, InvalidOperation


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

    # Currency marker is allowed only at the beginning.
    raw = re.sub(r"^(?:₹|INR|Rs\.?)\s*", "", raw, flags=re.IGNORECASE)

    # Permit whitespace around commas, not arbitrary spaces in numbers.
    raw = re.sub(r"\s*,\s*", ",", raw)

    # Accept ungrouped, Western-grouped, or Indian-grouped numbers.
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