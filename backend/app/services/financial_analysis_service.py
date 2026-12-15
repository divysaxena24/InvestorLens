
from collections import defaultdict
from itertools import pairwise
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.financial_kpi import FinancialKPI
from app.services.financial_engine import (
    FinancialInput,
    calculate_standard_ratios,
    calculate_yoy_growth,
    detect_anomalies,
)


def analyze_document_financials(
    document_id: UUID,
    db: Session,
) -> dict:
    """Calculate financial ratios, YoY growth and anomalies."""

    statement = (
        select(FinancialKPI)
        .where(FinancialKPI.document_id == document_id)
        .order_by(
            FinancialKPI.metric_key,
            FinancialKPI.fiscal_period,
            FinancialKPI.source_pdf_page,
        )
    )

    records = list(db.scalars(statement).all())

    inputs = [
        FinancialInput(
            metric_key=item.metric_key,
            value=item.value,
            fiscal_period=item.fiscal_period,
            reporting_basis=item.reporting_basis,
            currency=item.currency,
            unit=item.unit,
            review_required=item.review_required,
        )
        for item in records
    ]

    ratios = calculate_standard_ratios(inputs)
    anomalies = detect_anomalies(inputs)

    grouped = defaultdict(list)

    for item in inputs:
        if (
            item.value is not None
            and not item.review_required
            and item.fiscal_period is not None
            and item.reporting_basis is not None
            and item.currency is not None
            and item.unit is not None
        ):
            key = (
                item.metric_key,
                item.reporting_basis,
                item.currency,
                item.unit,
            )
            grouped[key].append(item)

    yoy_growth = []

    for group in grouped.values():
        period_counts = defaultdict(int)

        for item in group:
            period_counts[item.fiscal_period] += 1

        ordered = sorted(
            [
                item
                for item in group
                if period_counts[item.fiscal_period] == 1
            ],
            key=lambda item: item.fiscal_period,
        )

        for previous, current in pairwise(ordered):
            result = calculate_yoy_growth(
                current=current,
                previous=previous,
            )
            yoy_growth.append(result)

    return {
        "document_id": document_id,
        "kpi_count": len(records),
        "ratios": ratios,
        "yoy_growth": yoy_growth,
        "anomalies": anomalies,
    }
