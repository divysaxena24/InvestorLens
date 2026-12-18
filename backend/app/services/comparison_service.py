from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.schemas.comparison import (
    ComparisonDocument,
    ComparisonMetric,
    ComparisonValue,
    CompanyComparisonResponse,
)


def compare_company_reports(
    documents: list[Document],
    db: Session,
) -> CompanyComparisonResponse:
    document_ids = [document.id for document in documents]

    statement = (
        select(FinancialKPI)
        .where(FinancialKPI.document_id.in_(document_ids))
        .order_by(FinancialKPI.source_pdf_page)
    )
    records = list(db.scalars(statement).all())

    grouped = defaultdict(list)

    for record in records:
        grouped[
            (record.metric_key, record.fiscal_period, record.document_id)
        ].append(record)

    metric_periods = sorted(
        {
            (record.metric_key, record.fiscal_period)
            for record in records
        },
        key=lambda item: (item[0], item[1] or ""),
    )

    metrics = []

    for metric_key, fiscal_period in metric_periods:
        values = []
        valid_metadata = []

        for document in documents:
            matches = grouped.get(
                (metric_key, fiscal_period, document.id),
                [],
            )

            if not matches:
                values.append(
                    ComparisonValue(
                        document_id=document.id,
                        company_name=document.company_name or document.filename,
                        status="missing_value",
                    )
                )
                continue

            if len(matches) > 1:
                values.append(
                    ComparisonValue(
                        document_id=document.id,
                        company_name=document.company_name or document.filename,
                        fiscal_period=fiscal_period,
                        status="duplicate_records",
                    )
                )
                continue

            record = matches[0]

            if record.review_required:
                values.append(
                    ComparisonValue(
                        document_id=document.id,
                        company_name=document.company_name or document.filename,
                        fiscal_period=record.fiscal_period,
                        reporting_basis=record.reporting_basis,
                        source_pdf_page=record.source_pdf_page,
                        source_printed_page=record.source_printed_page,
                        status="manual_review_required",
                    )
                )
                continue

            if record.value is None:
                values.append(
                    ComparisonValue(
                        document_id=document.id,
                        company_name=document.company_name or document.filename,
                        fiscal_period=record.fiscal_period,
                        reporting_basis=record.reporting_basis,
                        source_pdf_page=record.source_pdf_page,
                        source_printed_page=record.source_printed_page,
                        status="missing_value",
                    )
                )
                continue

            valid_metadata.append(
                (
                    record.currency,
                    record.unit,
                    record.reporting_basis,
                )
            )

            values.append(
                ComparisonValue(
                    document_id=document.id,
                    company_name=document.company_name or document.filename,
                    value=record.value,
                    currency=record.currency,
                    unit=record.unit,
                    fiscal_period=record.fiscal_period,
                    reporting_basis=record.reporting_basis,
                    source_pdf_page=record.source_pdf_page,
                    source_printed_page=record.source_printed_page,
                    status="valid",
                )
            )

        all_values_valid = (
            len(values) == len(documents)
            and all(value.status == "valid" for value in values)
        )

        if all_values_valid and len(set(valid_metadata)) == 1:
            compatibility_status = "comparable"
            for value in values:
                value.status = "comparable"
        elif all_values_valid:
            compatibility_status = "incompatible_metadata"
            for value in values:
                value.status = "incompatible_metadata"
        else:
            compatibility_status = "incomplete"

        first_record = next(
            (
                record
                for record in records
                if record.metric_key == metric_key
            ),
            None,
        )

        metrics.append(
            ComparisonMetric(
                metric_key=metric_key,
                metric_label=(
                    first_record.metric_label
                    if first_record
                    else metric_key
                ),
                fiscal_period=fiscal_period,
                values=values,
                compatibility_status=compatibility_status,
            )
        )

    return CompanyComparisonResponse(
        documents=[
            ComparisonDocument(
                document_id=document.id,
                company_name=document.company_name or document.filename,
                filename=document.filename,
                report_period=document.report_period,
            )
            for document in documents
        ],
        metrics=metrics,
    )