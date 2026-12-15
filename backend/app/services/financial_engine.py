
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise


@dataclass(frozen=True)
class FinancialInput:
    metric_key: str
    value: Decimal | None
    fiscal_period: str | None
    reporting_basis: str | None
    currency: str | None
    unit: str | None
    review_required: bool = False


@dataclass(frozen=True)
class CalculationResult:
    metric_key: str
    value: Decimal | None
    formula: str
    inputs: dict[str, Decimal]
    fiscal_period: str | None
    reporting_basis: str | None
    currency: str | None
    unit: str | None
    status: str


def _validate_inputs(
    items: Iterable[FinancialInput],
) -> tuple[dict[str, FinancialInput] | None, str | None]:
    records = list(items)

    if not records:
        return None, "missing_inputs"

    if any(item.value is None for item in records):
        return None, "missing_values"

    if any(item.review_required for item in records):
        return None, "manual_review_required"

    if any(item.reporting_basis is None for item in records):
        return None, "unknown_reporting_basis"

    if any(item.currency is None for item in records):
        return None, "unknown_currency"

    if any(item.unit is None for item in records):
        return None, "unknown_unit"

    if any(item.fiscal_period is None for item in records):
        return None, "unknown_fiscal_period"

    reference = records[0]

    for item in records[1:]:
        if item.fiscal_period != reference.fiscal_period:
            return None, "period_mismatch"

        if item.reporting_basis != reference.reporting_basis:
            return None, "reporting_basis_mismatch"

        if item.currency != reference.currency:
            return None, "currency_mismatch"

        if item.unit != reference.unit:
            return None, "unit_mismatch"

    by_metric = {}

    for item in records:
        if item.metric_key in by_metric:
            return None, "duplicate_metric"

        by_metric[item.metric_key] = item

    return by_metric, None



def calculate_ratio(
    items: Iterable[FinancialInput],
    numerator_key: str,
    denominator_key: str,
    result_key: str,
    percentage: bool = False,
) -> CalculationResult:
    input_items = list(items)
    records, error = _validate_inputs(input_items)

    reference = input_items[0] if input_items else None

    metadata_consistent = (
        reference is not None
        and all(
            item.fiscal_period == reference.fiscal_period
            and item.reporting_basis == reference.reporting_basis
            for item in input_items
        )
    )

    fiscal_period = (
        reference.fiscal_period if metadata_consistent else None
    )
    reporting_basis = (
        reference.reporting_basis if metadata_consistent else None
    )

    def failed_result(status: str) -> CalculationResult:
        return CalculationResult(
            metric_key=result_key,
            value=None,
            formula=f"{numerator_key} / {denominator_key}",
            inputs={},
            fiscal_period=fiscal_period,
            reporting_basis=reporting_basis,
            currency=None,
            unit="percent" if percentage else "ratio",
            status=status,
        )

    if error:
        return failed_result(error)

    if numerator_key not in records or denominator_key not in records:
        return failed_result("missing_metric")

    numerator = records[numerator_key].value
    denominator = records[denominator_key].value

    if denominator == 0:
        return failed_result("division_by_zero")

    multiplier = Decimal(100) if percentage else Decimal(1)
    result = (numerator / denominator) * multiplier

    return CalculationResult(
        metric_key=result_key,
        value=result,
        formula=(
            f"({numerator_key} / {denominator_key})"
            + (" * 100" if percentage else "")
        ),
        inputs={
            numerator_key: numerator,
            denominator_key: denominator,
        },
        fiscal_period=fiscal_period,
        reporting_basis=reporting_basis,
        currency=None,
        unit="percent" if percentage else "ratio",
        status="calculated",
    )


def calculate_yoy_growth(
    current: FinancialInput,
    previous: FinancialInput,
) -> CalculationResult:
    result_key = f"{current.metric_key}_yoy_growth"

    if current.metric_key != previous.metric_key:
        status = "metric_mismatch"
    elif current.value is None or previous.value is None:
        status = "missing_values"
    elif current.review_required or previous.review_required:
        status = "manual_review_required"
    elif (
        current.reporting_basis is None
        or previous.reporting_basis is None
    ):
        status = "unknown_reporting_basis"
    elif current.reporting_basis != previous.reporting_basis:
        status = "reporting_basis_mismatch"
    elif current.currency is None or previous.currency is None:
        status = "unknown_currency"
    elif current.currency != previous.currency:
        status = "currency_mismatch"
    elif current.unit is None or previous.unit is None:
        status = "unknown_unit"
    elif current.unit != previous.unit:
        status = "unit_mismatch"
    elif current.fiscal_period is None or previous.fiscal_period is None:
        status = "unknown_fiscal_period"
    elif current.fiscal_period == previous.fiscal_period:
        status = "period_mismatch"
    elif (
        not re.fullmatch(r"FY\d{4}", current.fiscal_period)
        or not re.fullmatch(r"FY\d{4}", previous.fiscal_period)
    ):
        status = "invalid_period"
    elif (
        int(current.fiscal_period[2:])
        != int(previous.fiscal_period[2:]) + 1
    ):
        status = "non_consecutive_periods"
    elif previous.value == 0:
        status = "division_by_zero"
    elif previous.value < 0 or current.value < 0:
        status = "negative_value_requires_interpretation"
    else:
        status = "calculated"

    if status != "calculated":
        return CalculationResult(
            metric_key=result_key,
            value=None,
            formula="((current - previous) / abs(previous)) * 100",
            inputs={},
            fiscal_period=current.fiscal_period,
            reporting_basis=current.reporting_basis,
            currency=None,
            unit="percent",
            status=status,
        )

    value = (
        (current.value - previous.value)
        / abs(previous.value)
    ) * Decimal(100)

    return CalculationResult(
        metric_key=result_key,
        value=value,
        formula="((current - previous) / abs(previous)) * 100",
        inputs={
            "current": current.value,
            "previous": previous.value,
        },
        fiscal_period=current.fiscal_period,
        reporting_basis=current.reporting_basis,
        currency=None,
        unit="percent",
        status="calculated",
    )


@dataclass(frozen=True)
class Anomaly:
    metric_key: str
    fiscal_period: str | None
    reporting_basis: str | None
    value: Decimal | None
    anomaly_type: str
    severity: str
    message: str


def detect_anomalies(
    items: Iterable[FinancialInput],
    yoy_threshold: Decimal = Decimal(50),
) -> list[Anomaly]:
    records = list(items)
    anomalies = []

    for item in records:
        if item.value is None:
            anomalies.append(
                Anomaly(
                    metric_key=item.metric_key,
                    fiscal_period=item.fiscal_period,
                    reporting_basis=item.reporting_basis,
                    value=None,
                    anomaly_type="missing_value",
                    severity="warning",
                    message="Financial value could not be extracted.",
                )
            )
            continue

        if item.review_required:
            anomalies.append(
                Anomaly(
                    metric_key=item.metric_key,
                    fiscal_period=item.fiscal_period,
                    reporting_basis=item.reporting_basis,
                    value=item.value,
                    anomaly_type="requires_manual_review",
                    severity="warning",
                    message="Extracted value requires manual verification.",
                )
            )

        if item.value < 0 and item.metric_key in {
            "revenue_from_operations",
            "total_assets",
            "total_expenses",
            "cash_and_cash_equivalents",
        }:
            anomalies.append(
                Anomaly(
                    metric_key=item.metric_key,
                    fiscal_period=item.fiscal_period,
                    reporting_basis=item.reporting_basis,
                    value=item.value,
                    anomaly_type="unexpected_negative_value",
                    severity="high",
                    message="Unexpected negative value. Verify the source.",
                )
            )

    # Group all records, including missing and manual-review records.
    grouped = {}

    for item in records:
        if (
            item.fiscal_period is not None
            and item.reporting_basis is not None
        ):
            key = (
                item.metric_key,
                item.reporting_basis,
                item.currency,
                item.unit,
            )
            grouped.setdefault(key, []).append(item)

    for group in grouped.values():
        period_counts = {}

        for item in group:
            period_counts[item.fiscal_period] = (
                period_counts.get(item.fiscal_period, 0) + 1
            )

        duplicate_periods = {
            period
            for period, count in period_counts.items()
            if count > 1
        }

        for period in duplicate_periods:
            anomalies.append(
                Anomaly(
                    metric_key=group[0].metric_key,
                    fiscal_period=period,
                    reporting_basis=group[0].reporting_basis,
                    value=None,
                    anomaly_type="ambiguous_duplicate_period",
                    severity="warning",
                    message=(
                        "Multiple KPI records exist for this fiscal "
                        "period. Verify reporting sources before "
                        "calculating year-over-year changes."
                    ),
                )
            )

        # Only reliable, non-duplicate records participate in YoY checks.
        ordered = sorted(
            [
                item
                for item in group
                if (
                    item.value is not None
                    and not item.review_required
                    and item.fiscal_period not in duplicate_periods
                )
            ],
            key=lambda item: item.fiscal_period or "",
        )

        for previous, current in pairwise(ordered):
            if not re.fullmatch(r"FY\d{4}", previous.fiscal_period):
                continue

            if not re.fullmatch(r"FY\d{4}", current.fiscal_period):
                continue

            previous_year = int(previous.fiscal_period[2:])
            current_year = int(current.fiscal_period[2:])

            if current_year != previous_year + 1:
                continue

            if previous.value == 0:
                continue

            if previous.value < 0 or current.value < 0:
                continue

            change = (
                (current.value - previous.value)
                / abs(previous.value)
            ) * Decimal(100)

            if abs(change) > yoy_threshold:
                anomalies.append(
                    Anomaly(
                        metric_key=current.metric_key,
                        fiscal_period=current.fiscal_period,
                        reporting_basis=current.reporting_basis,
                        value=current.value,
                        anomaly_type="unusual_yoy_change",
                        severity="warning",
                        message=(
                            f"Year-over-year change is {change:.2f}%, "
                            f"exceeding the {yoy_threshold}% threshold."
                        ),
                    )
                )

    return anomalies


def calculate_standard_ratios(
    items: Iterable[FinancialInput],
) -> list[CalculationResult]:
    ratio_definitions = [
        (
            "net_profit_margin",
            "profit_after_tax",
            "revenue_from_operations",
            True,
        ),
        (
            "expense_to_revenue_ratio",
            "total_expenses",
            "revenue_from_operations",
            True,
        ),
        (
            "borrowings_to_assets_ratio",
            "total_borrowings",
            "total_assets",
            True,
        ),
        (
            "operating_profit_margin",
            "operating_profit",
            "revenue_from_operations",
            True,
        ),
    ]

    groups = {}

    for item in items:
        key = (
            item.fiscal_period,
            item.reporting_basis,
            item.currency,
            item.unit,
        )
        groups.setdefault(key, []).append(item)

    results = []

    for group in groups.values():
        for (
            result_key,
            numerator_key,
            denominator_key,
            percentage,
        ) in ratio_definitions:
            relevant_items = [
                item
                for item in group
                if item.metric_key in {
                    numerator_key,
                    denominator_key,
                }
            ]

            result = calculate_ratio(
                items=relevant_items,
                numerator_key=numerator_key,
                denominator_key=denominator_key,
                result_key=result_key,
                percentage=percentage,
            )

            results.append(result)

    return results
