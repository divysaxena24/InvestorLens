
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analysis_run import AnalysisRun
from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.services.financial_analysis_service import analyze_document_financials

ENGINE_VERSION = "1.0.0"

RATIO_SOURCE_METRICS = {
    "net_profit_margin": [
        "profit_after_tax",
        "revenue_from_operations",
    ],
    "expense_to_revenue_ratio": [
        "total_expenses",
        "revenue_from_operations",
    ],
    "borrowings_to_assets_ratio": [
        "total_borrowings",
        "total_assets",
    ],
    "operating_profit_margin": [
        "operating_profit",
        "revenue_from_operations",
    ],
}


def _serialize(value: Any) -> Any:
    """Convert analysis values into JSON-safe, precision-preserving values."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _serialize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize(item) for item in value]
    return value


def _serialize_kpi(kpi: FinancialKPI) -> dict:
    return {
        "id": str(kpi.id),
        "document_id": str(kpi.document_id),
        "metric_key": kpi.metric_key,
        "metric_label": kpi.metric_label,
        "value": _serialize(kpi.value),
        "raw_value": kpi.raw_value,
        "currency": kpi.currency,
        "unit": kpi.unit,
        "fiscal_period": kpi.fiscal_period,
        "reporting_basis": kpi.reporting_basis,
        "source_pdf_page": kpi.source_pdf_page,
        "source_printed_page": kpi.source_printed_page,
        "source_section": kpi.source_section,
        "source_text": kpi.source_text,
        "extraction_method": kpi.extraction_method,
        "review_required": kpi.review_required,
    }


def _matching_kpis(
    kpis: list[FinancialKPI],
    metric_keys: list[str],
    fiscal_period: str | None = None,
    reporting_basis: str | None = None,
) -> list[dict]:
    matches = []

    for kpi in kpis:
        if kpi.metric_key not in metric_keys:
            continue
        if fiscal_period is not None and kpi.fiscal_period != fiscal_period:
            continue
        if reporting_basis is not None and kpi.reporting_basis != reporting_basis:
            continue

        matches.append(_serialize_kpi(kpi))

    return matches


def _serialize_calculation(
    result: Any,
    kpis: list[FinancialKPI],
    calculation_type: str,
) -> dict:
    data = {
        "metric_key": result.metric_key,
        "value": _serialize(result.value),
        "formula": result.formula,
        "inputs": _serialize(result.inputs),
        "fiscal_period": result.fiscal_period,
        "reporting_basis": result.reporting_basis,
        "currency": result.currency,
        "unit": result.unit,
        "status": result.status,
    }

    if calculation_type == "ratio":
        source_metrics = RATIO_SOURCE_METRICS.get(result.metric_key, [])
        data["source_kpis"] = _matching_kpis(
            kpis,
            source_metrics,
            result.fiscal_period,
            result.reporting_basis,
        )
    else:
        base_metric = result.metric_key.removesuffix("_yoy_growth")
        current_period = result.fiscal_period

        previous_period = None
        if current_period and current_period.startswith("FY"):
            try:
                previous_period = f"FY{int(current_period[2:]) - 1}"
            except ValueError:
                pass

        source_periods = [
            period
            for period in (current_period, previous_period)
            if period is not None
        ]

        data["source_kpis"] = [
            _serialize_kpi(kpi)
            for kpi in kpis
            if (
                kpi.metric_key == base_metric
                and kpi.fiscal_period in source_periods
                and (
                    result.reporting_basis is None
                    or kpi.reporting_basis == result.reporting_basis
                )
            )
        ]

        data["source_periods"] = {
            "current": current_period,
            "previous": previous_period,
        }

    return data


def _build_snapshot(document_id: UUID, db: Session) -> dict:
    analysis = analyze_document_financials(document_id, db)

    statement = (
        select(FinancialKPI)
        .where(FinancialKPI.document_id == document_id)
        .order_by(
            FinancialKPI.metric_key,
            FinancialKPI.fiscal_period,
            FinancialKPI.source_pdf_page,
        )
    )
    kpis = list(db.scalars(statement).all())

    return {
        "document_id": str(document_id),
        "kpi_count": len(kpis),
        "kpis": [_serialize_kpi(kpi) for kpi in kpis],
        "ratios": [
            _serialize_calculation(result, kpis, "ratio")
            for result in analysis["ratios"]
        ],
        "yoy_growth": [
            _serialize_calculation(result, kpis, "yoy")
            for result in analysis["yoy_growth"]
        ],
        "anomalies": [
            {
                "metric_key": anomaly.metric_key,
                "fiscal_period": anomaly.fiscal_period,
                "reporting_basis": anomaly.reporting_basis,
                "value": _serialize(anomaly.value),
                "anomaly_type": anomaly.anomaly_type,
                "severity": anomaly.severity,
                "message": anomaly.message,
                "source_kpis": _matching_kpis(
                    kpis,
                    [anomaly.metric_key],
                    anomaly.fiscal_period,
                    anomaly.reporting_basis,
                ),
            }
            for anomaly in analysis["anomalies"]
        ],
    }


def create_analysis_run(
    document_id: UUID,
    db: Session,
) -> AnalysisRun:
    """Create and persist a new immutable analysis version."""
    try:
        # Lock the parent document in PostgreSQL to serialize version allocation.
        document = db.scalar(
            select(Document).where(Document.id == document_id).with_for_update()
        )
        if document is None:
            raise ValueError("Document not found")

        snapshot = _build_snapshot(document_id, db)

        latest_version = db.scalar(
            select(func.max(AnalysisRun.version)).where(
                AnalysisRun.document_id == document_id
            )
        )
        next_version = (latest_version or 0) + 1

        run = AnalysisRun(
            document_id=document_id,
            version=next_version,
            status="completed",
            results=snapshot,
            engine_version=ENGINE_VERSION,
            completed_at=datetime.now(UTC),
        )

        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    except Exception:
        db.rollback()
        raise


def list_analysis_runs(
    document_id: UUID,
    db: Session,
) -> list[AnalysisRun]:
    statement = (
        select(AnalysisRun)
        .where(AnalysisRun.document_id == document_id)
        .order_by(AnalysisRun.version.desc())
    )
    return list(db.scalars(statement).all())


def get_analysis_run(
    document_id: UUID,
    run_id: UUID,
    db: Session,
) -> AnalysisRun | None:
    statement = select(AnalysisRun).where(
        AnalysisRun.id == run_id,
        AnalysisRun.document_id == document_id,
    )
    return db.scalar(statement)
