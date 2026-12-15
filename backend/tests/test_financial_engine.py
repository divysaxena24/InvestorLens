
from decimal import Decimal

from app.services.financial_engine import (
    FinancialInput,
    calculate_ratio,
    calculate_standard_ratios,
    calculate_yoy_growth,
    detect_anomalies,
)


def make_kpi(
    metric,
    value,
    period="FY2025",
    basis="consolidated",
    currency="INR",
    unit="crore",
    review=False,
):
    return FinancialInput(
        metric_key=metric,
        value=Decimal(value) if value is not None else None,
        fiscal_period=period,
        reporting_basis=basis,
        currency=currency,
        unit=unit,
        review_required=review,
    )


def test_calculate_net_profit_margin():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "48797"),
            make_kpi("revenue_from_operations", "255324"),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.status == "calculated"
    assert result.value.quantize(Decimal("0.01")) == Decimal("19.11")
    assert result.unit == "percent"


def test_ratio_rejects_zero_denominator():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "100"),
            make_kpi("revenue_from_operations", "0"),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.value is None
    assert result.status == "division_by_zero"


def test_ratio_rejects_missing_value():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", None),
            make_kpi("revenue_from_operations", "1000"),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.status == "missing_values"


def test_ratio_rejects_manual_review_value():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "100", review=True),
            make_kpi("revenue_from_operations", "1000"),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.status == "manual_review_required"


def test_ratio_rejects_reporting_basis_mismatch():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "100"),
            make_kpi(
                "revenue_from_operations",
                "1000",
                basis="standalone",
            ),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.status == "reporting_basis_mismatch"


def test_ratio_rejects_currency_mismatch():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "100"),
            make_kpi(
                "revenue_from_operations",
                "1000",
                currency="USD",
            ),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.status == "currency_mismatch"


def test_ratio_rejects_missing_metric():
    result = calculate_ratio(
        [make_kpi("profit_after_tax", "100")],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.status == "missing_metric"


def test_calculate_positive_yoy_growth():
    result = calculate_yoy_growth(
        make_kpi("profit_after_tax", "120", period="FY2025"),
        make_kpi("profit_after_tax", "100", period="FY2024"),
    )

    assert result.status == "calculated"
    assert result.value == Decimal(20)
    assert result.unit == "percent"


def test_calculate_negative_yoy_growth():
    result = calculate_yoy_growth(
        make_kpi("revenue_from_operations", "80", period="FY2025"),
        make_kpi("revenue_from_operations", "100", period="FY2024"),
    )

    assert result.status == "calculated"
    assert result.value == Decimal(-20)


def test_yoy_rejects_zero_previous_value():
    result = calculate_yoy_growth(
        make_kpi("profit_after_tax", "100", period="FY2025"),
        make_kpi("profit_after_tax", "0", period="FY2024"),
    )

    assert result.status == "division_by_zero"
    assert result.value is None


def test_yoy_rejects_same_period():
    result = calculate_yoy_growth(
        make_kpi("profit_after_tax", "120", period="FY2025"),
        make_kpi("profit_after_tax", "100", period="FY2025"),
    )

    assert result.status == "period_mismatch"


def test_yoy_rejects_different_reporting_basis():
    result = calculate_yoy_growth(
        make_kpi("profit_after_tax", "120", period="FY2025"),
        make_kpi(
            "profit_after_tax",
            "100",
            period="FY2024",
            basis="standalone",
        ),
    )

    assert result.status == "reporting_basis_mismatch"


def test_yoy_rejects_manual_review_value():
    result = calculate_yoy_growth(
        make_kpi("profit_after_tax", "120", period="FY2025"),
        make_kpi(
            "profit_after_tax",
            "100",
            period="FY2024",
            review=True,
        ),
    )

    assert result.status == "manual_review_required"


def test_anomaly_detects_missing_value():
    anomalies = detect_anomalies(
        [make_kpi("revenue_from_operations", None)]
    )

    assert any(
        item.anomaly_type == "missing_value"
        for item in anomalies
    )


def test_anomaly_detects_manual_review():
    anomalies = detect_anomalies(
        [make_kpi("profit_after_tax", "100", review=True)]
    )

    assert any(
        item.anomaly_type == "requires_manual_review"
        for item in anomalies
    )


def test_anomaly_detects_unexpected_negative_value():
    anomalies = detect_anomalies(
        [make_kpi("total_assets", "-100")]
    )

    assert any(
        item.anomaly_type == "unexpected_negative_value"
        for item in anomalies
    )


def test_anomaly_detects_large_yoy_change():
    anomalies = detect_anomalies(
        [
            make_kpi(
                "revenue_from_operations",
                "100",
                period="FY2024",
            ),
            make_kpi(
                "revenue_from_operations",
                "200",
                period="FY2025",
            ),
        ]
    )

    assert any(
        item.anomaly_type == "unusual_yoy_change"
        for item in anomalies
    )


def test_anomaly_ignores_normal_yoy_change():
    anomalies = detect_anomalies(
        [
            make_kpi(
                "revenue_from_operations",
                "100",
                period="FY2024",
            ),
            make_kpi(
                "revenue_from_operations",
                "120",
                period="FY2025",
            ),
        ]
    )

    assert not any(
        item.anomaly_type == "unusual_yoy_change"
        for item in anomalies
    )


def test_yoy_rejects_negative_values():
    current = make_kpi(
        "profit_after_tax",
        "100",
        period="FY2025",
    )
    previous = make_kpi(
        "profit_after_tax",
        "-50",
        period="FY2024",
    )

    result = calculate_yoy_growth(current, previous)

    assert result.value is None
    assert result.status == "negative_value_requires_interpretation"

def test_yoy_rejects_non_consecutive_periods():
    current = make_kpi(
        "revenue_from_operations",
        "200",
        period="FY2025",
    )
    previous = make_kpi(
        "revenue_from_operations",
        "100",
        period="FY2022",
    )

    result = calculate_yoy_growth(current, previous)

    assert result.value is None
    assert result.status == "non_consecutive_periods"


def test_ratio_rejects_unknown_currency():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "100", currency=None),
            make_kpi("revenue_from_operations", "500", currency=None),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.value is None
    assert result.status == "unknown_currency"


def test_ratio_rejects_unknown_unit():
    result = calculate_ratio(
        [
            make_kpi("profit_after_tax", "100", unit=None),
            make_kpi("revenue_from_operations", "500", unit=None),
        ],
        "profit_after_tax",
        "revenue_from_operations",
        "net_profit_margin",
        percentage=True,
    )

    assert result.value is None
    assert result.status == "unknown_unit"


def test_anomaly_detects_duplicate_periods_with_unreliable_records():
    items = [
        make_kpi("profit_before_tax", "100", review=True),
        make_kpi("profit_before_tax", "105", review=True),
        make_kpi("revenue_from_operations", None, review=True),
        make_kpi("revenue_from_operations", "200", review=True),
    ]

    anomalies = detect_anomalies(items)

    duplicate_anomalies = [
        anomaly
        for anomaly in anomalies
        if anomaly.anomaly_type == "ambiguous_duplicate_period"
    ]

    assert len(duplicate_anomalies) == 2
    assert all(
        anomaly.fiscal_period == "FY2025"
        for anomaly in duplicate_anomalies
    )



def test_calculate_standard_ratios():
    results = calculate_standard_ratios(
        [
            make_kpi("profit_after_tax", "100"),
            make_kpi("revenue_from_operations", "500"),
            make_kpi("total_expenses", "300"),
            make_kpi("total_borrowings", "200"),
            make_kpi("total_assets", "1000"),
            make_kpi("operating_profit", "150"),
        ]
    )

    results_by_key = {
        result.metric_key: result
        for result in results
    }

    assert len(results) == 4

    assert results_by_key["net_profit_margin"].value == Decimal(20)
    assert results_by_key["expense_to_revenue_ratio"].value == Decimal(60)
    assert results_by_key["borrowings_to_assets_ratio"].value == Decimal(20)
    assert results_by_key["operating_profit_margin"].value == Decimal(30)

    assert all(
        result.status == "calculated"
        for result in results
    )


def test_standard_ratios_reject_manual_review_values():
    results = calculate_standard_ratios(
        [
            make_kpi("profit_after_tax", "100"),
            make_kpi(
                "revenue_from_operations",
                "500",
                review=True,
            ),
            make_kpi("total_expenses", "300"),
            make_kpi("total_borrowings", "200"),
            make_kpi("total_assets", "1000"),
            make_kpi("operating_profit", "150"),
        ]
    )

    results_by_key = {
        result.metric_key: result
        for result in results
    }

    assert (
        results_by_key["net_profit_margin"].status
        == "manual_review_required"
    )

    assert (
        results_by_key["expense_to_revenue_ratio"].status
        == "manual_review_required"
    )

    assert results_by_key["borrowings_to_assets_ratio"].status == "calculated"
    assert results_by_key["operating_profit_margin"].status == "manual_review_required"



def test_standard_ratios_separate_periods_and_reporting_bases():
    items = [
        make_kpi("profit_after_tax", "20", "FY2024", "consolidated"),
        make_kpi("revenue_from_operations", "100", "FY2024", "consolidated"),
        make_kpi("profit_after_tax", "30", "FY2025", "consolidated"),
        make_kpi("revenue_from_operations", "200", "FY2025", "consolidated"),
        make_kpi("profit_after_tax", "10", "FY2024", "standalone"),
        make_kpi("revenue_from_operations", "50", "FY2024", "standalone"),
    ]

    results = calculate_standard_ratios(items)

    margins = {
        (result.fiscal_period, result.reporting_basis): result.value
        for result in results
        if result.metric_key == "net_profit_margin"
    }

    assert margins[("FY2024", "consolidated")] == Decimal(20)
    assert margins[("FY2025", "consolidated")] == Decimal(15)
    assert margins[("FY2024", "standalone")] == Decimal(20)



def test_anomaly_ignores_non_consecutive_fiscal_years():
    items = [
        make_kpi("revenue_from_operations", "100", "FY2022"),
        make_kpi("revenue_from_operations", "500", "FY2024"),
    ]

    anomalies = detect_anomalies(items, yoy_threshold=Decimal(30))

    unusual_changes = [
        anomaly
        for anomaly in anomalies
        if anomaly.anomaly_type == "unusual_yoy_change"
    ]

    assert unusual_changes == []




def test_ratio_preserves_metadata_when_value_is_missing():
    result = calculate_ratio(
        items=[
            make_kpi("profit_after_tax", None, period="FY2025"),
            make_kpi("revenue_from_operations", "1000", period="FY2025"),
        ],
        numerator_key="profit_after_tax",
        denominator_key="revenue_from_operations",
        result_key="net_profit_margin",
        percentage=True,
    )

    assert result.status == "missing_values"
    assert result.fiscal_period == "FY2025"
    assert result.reporting_basis == "consolidated"


def test_ratio_preserves_metadata_when_manual_review_required():
    result = calculate_ratio(
        items=[
            make_kpi("profit_after_tax", "100", review=True),
            make_kpi("revenue_from_operations", "1000"),
        ],
        numerator_key="profit_after_tax",
        denominator_key="revenue_from_operations",
        result_key="net_profit_margin",
        percentage=True,
    )

    assert result.status == "manual_review_required"
    assert result.fiscal_period == "FY2025"
    assert result.reporting_basis == "consolidated"


def test_ratio_preserves_metadata_on_division_by_zero():
    result = calculate_ratio(
        items=[
            make_kpi("profit_after_tax", "100"),
            make_kpi("revenue_from_operations", "0"),
        ],
        numerator_key="profit_after_tax",
        denominator_key="revenue_from_operations",
        result_key="net_profit_margin",
        percentage=True,
    )

    assert result.status == "division_by_zero"
    assert result.fiscal_period == "FY2025"
    assert result.reporting_basis == "consolidated"
