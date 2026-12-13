from decimal import Decimal

import pytest

from app.ingestion.kpi_extractor import parse_numeric_value
from app.ingestion.kpi_extractor import identify_metric

@pytest.mark.parametrize(
    ("raw", "expected", "review"),
    [
        ("255,324", Decimal("255324"), False),
        ("1, 93, 955", Decimal("193955"), False),
        ("2,55,324", Decimal("255324"), False),
        ("(12,450)", Decimal("-12450"), False),
        ("125.75", Decimal("125.75"), False),
        ("2,55,32 ", None, True),
        ("N/A", None, True),
        ("1 2", None, True),
        ("25,5", None, True),
        ("", None, True),
    ],
)
def test_parse_numeric_value(raw, expected, review):
    value, review_required = parse_numeric_value(raw)

    assert value == expected
    assert review_required is review


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Revenue from operations", "revenue_from_operations"),
        ("TOTAL EXPENSES", "total_expenses"),
        ("EBIT", "operating_profit"),
        ("Profit Before Tax", "profit_before_tax"),
        ("Profit for the year", "profit_after_tax"),
        ("Earnings per share", "earnings_per_share"),
        ("Total assets", "total_assets"),
        ("Total liabilities", "total_liabilities"),
        ("Cash and cash equivalents", "cash_and_cash_equivalents"),
        ("Total borrowings", "total_borrowings"),
        ("Random financial text", None),
    ],
)
def test_identify_metric(label, expected):
    assert identify_metric(label) == expected