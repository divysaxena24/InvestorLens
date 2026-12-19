
from collections import defaultdict
from dataclasses import replace
from itertools import pairwise

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.schemas.comparison import (
    CompanyComparisonResponse,
    ComparisonDocument,
    ComparisonInputEvidence,
    ComparisonMetric,
    ComparisonValue,
)
from app.services.financial_engine import (
    FinancialInput,
    calculate_standard_ratios,
    calculate_yoy_growth,
)


def to_financial_input(record: FinancialKPI) -> FinancialInput:
    return FinancialInput(
        metric_key=record.metric_key,
        value=record.value,
        fiscal_period=record.fiscal_period,
        reporting_basis=record.reporting_basis,
        currency=record.currency,
        unit=record.unit,
        review_required=record.review_required,
    )


def build_ratio_evidence(
    records: list[FinancialKPI],
    result,
):
    required_keys = set(result.inputs)

    return [
        ComparisonInputEvidence(
            metric_key=record.metric_key,
            value=record.value,
            fiscal_period=record.fiscal_period,
            currency=record.currency,
            unit=record.unit,
            reporting_basis=record.reporting_basis,
            source_pdf_page=record.source_pdf_page,
            source_printed_page=record.source_printed_page,
        )
        for record in records
        if (
            record.metric_key in required_keys
            and record.value is not None
            and not record.review_required
            and record.value == result.inputs[record.metric_key]
            and record.fiscal_period == result.fiscal_period
	    and record.reporting_basis == result.reporting_basis
        )
    ]


def build_yoy_evidence(
    records: list[FinancialKPI],
    result,
):
    if (
        result.value is None
        or result.status != "calculated"
        or not result.fiscal_period
        or result.fiscal_period[:2] != "FY"
        or not result.fiscal_period[2:].isdigit()
    ):
        return []

    current_year = int(result.fiscal_period[2:])
    previous_period = f"FY{current_year - 1}"
    metric_key = result.metric_key.removesuffix("_yoy_growth")

    expected_values = {
        result.fiscal_period: result.inputs.get("current"),
        previous_period: result.inputs.get("previous"),
    }

    evidence = []

    for period, expected_value in expected_values.items():
        matches = [
            record
            for record in records
            if (
                record.metric_key == metric_key
                and record.fiscal_period == period
                and record.value == expected_value
                and record.value is not None
                and not record.review_required
		and record.reporting_basis == result.reporting_basis
            )
        ]

        if len(matches) != 1:
            return []

        record = matches[0]

        evidence.append(
            ComparisonInputEvidence(
                metric_key=record.metric_key,
                value=record.value,
                fiscal_period=record.fiscal_period,
                currency=record.currency,
                unit=record.unit,
                reporting_basis=record.reporting_basis,
                source_pdf_page=record.source_pdf_page,
                source_printed_page=record.source_printed_page,
            )
        )

    return evidence


def build_calculation_value(
    document: Document,
    result,
    evidence: list[ComparisonInputEvidence],
):
    return ComparisonValue(
        document_id=document.id,
        company_name=document.company_name or document.filename,
        value=result.value,
        currency=result.currency,
        unit=result.unit,
        fiscal_period=result.fiscal_period,
        reporting_basis=result.reporting_basis,
        status=result.status,
        formula=result.formula,
        calculation_inputs=evidence,
    )


def build_derived_comparison_metrics(
    documents: list[Document],
    records: list[FinancialKPI],
):
    records_by_document = defaultdict(list)

    for record in records:
        records_by_document[record.document_id].append(record)

    results_by_key = defaultdict(dict)
    evidence_by_key = defaultdict(dict)

    for document in documents:
        document_records = records_by_document[document.id]

        calculations = [
            (result, "ratio")
            for result in calculate_document_ratios(document_records)
        ]

        calculations.extend(
            (result, "yoy_growth")
            for result in calculate_document_yoy(document_records)
        )

        for result, metric_type in calculations:
            key = (
                result.metric_key,
                result.fiscal_period,
                metric_type,
                result.reporting_basis,
            )

            results_by_key[key][document.id] = result

            if metric_type == "ratio":
                evidence = build_ratio_evidence(document_records, result)
            else:
                evidence = build_yoy_evidence(document_records, result)

            evidence_by_key[key][document.id] = evidence

    metrics = []

    for (
        metric_key,
        fiscal_period,
        metric_type,
        reporting_basis,
    ), company_results in sorted(
        results_by_key.items(),
        key=lambda item: (
            item[0][0],
            item[0][1] or "",
            item[0][2],
            item[0][3] or "",
        ),
    ):
        values = []
        metadata_groups = []

        for document in documents:
            result = company_results.get(document.id)

            if result is None:
                values.append(
                    ComparisonValue(
                        document_id=document.id,
                        company_name=document.company_name or document.filename,
                        fiscal_period=fiscal_period,
                        reporting_basis=reporting_basis,
                        status="missing_inputs",
                    )
                )
                continue

            evidence = evidence_by_key[
                (metric_key, fiscal_period, metric_type, reporting_basis)
            ].get(document.id, [])

            values.append(
                build_calculation_value(document, result, evidence)
            )

            if result.status == "calculated" and evidence:
                metadata_groups.append(
                    {
                        (
                            item.currency,
                            item.unit,
                            item.reporting_basis,
                        )
                        for item in evidence
                    }
                )

        all_calculated = all(
            value.status == "calculated" for value in values
        )

        metadata_compatible = (
            len(metadata_groups) == len(documents)
            and all(len(group) == 1 for group in metadata_groups)
            and len({next(iter(group)) for group in metadata_groups}) == 1
        )

        if all_calculated and metadata_compatible:
            compatibility_status = "comparable"

            for value in values:
                value.status = "comparable"

        elif all_calculated:
            compatibility_status = "incompatible_metadata"

            for value in values:
                value.status = "incompatible_metadata"

        else:
            compatibility_status = "incomplete"

        metrics.append(
            ComparisonMetric(
                metric_key=metric_key,
                metric_label=metric_key.replace("_", " ").title(),
                fiscal_period=fiscal_period,
                reporting_basis=reporting_basis,
                metric_type=metric_type,
                values=values,
                compatibility_status=compatibility_status,
            )
        )

    return metrics


def calculate_document_ratios(
    records: list[FinancialKPI],
):
    grouped = defaultdict(list)

    for record in records:
        key = (
            record.fiscal_period,
            record.reporting_basis,
            record.currency,
            record.unit,
        )

        grouped[key].append(to_financial_input(record))

    results = []

    for items in grouped.values():
        group_results = calculate_standard_ratios(items)

        for result in group_results:
            if items:
                result = replace(
                    result,
                    fiscal_period=result.fiscal_period or items[0].fiscal_period,
                    reporting_basis=(
                        result.reporting_basis or items[0].reporting_basis
                    ),
                )

            results.append(result)

    return results


def calculate_document_yoy(
    records: list[FinancialKPI],
):
    grouped = defaultdict(list)

    for record in records:
        key = (
            record.metric_key,
            record.reporting_basis,
            record.currency,
            record.unit,
        )

        grouped[key].append(record)

    results = []

    for group in grouped.values():
        period_groups = defaultdict(list)

        for record in group:
            if record.fiscal_period:
                period_groups[record.fiscal_period].append(record)

        valid_records = [
            period_records[0]
            for period_records in period_groups.values()
            if len(period_records) == 1
        ]

        ordered = sorted(
            valid_records,
            key=lambda record: record.fiscal_period or "",
        )

        for previous, current in pairwise(ordered):
            results.append(
                calculate_yoy_growth(
                    to_financial_input(current),
                    to_financial_input(previous),
                )
            )

    return results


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
            (
                record.metric_key,
                record.fiscal_period,
                record.reporting_basis,
                record.document_id,
            )
        ].append(record)

    metric_periods = sorted(
        {
            (
                record.metric_key,
                record.fiscal_period,
                record.reporting_basis,
            )
            for record in records
        },
        key=lambda item: (
            item[0],
            item[1] or "",
            item[2] or "",
        ),
    )

    metrics = []

    for metric_key, fiscal_period, reporting_basis in metric_periods:
        values = []
        valid_metadata = []

        for document in documents:
            matches = grouped.get(
                (
                    metric_key,
                    fiscal_period,
                    reporting_basis,
                    document.id,
                ),
                [],
            )

            if not matches:
                values.append(
                    ComparisonValue(
                        document_id=document.id,
                        company_name=document.company_name or document.filename,
                        fiscal_period=fiscal_period,
                        reporting_basis=reporting_basis,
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
                        reporting_basis=reporting_basis,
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

        all_values_valid = all(
            value.status == "valid" for value in values
        )

        metadata_complete = (
            len(valid_metadata) == len(documents)
            and all(
                currency and unit and basis
                for currency, unit, basis in valid_metadata
            )
        )

        metadata_compatible = (
            metadata_complete
            and len(set(valid_metadata)) == 1
        )

        if all_values_valid and metadata_compatible:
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
                if (
                    record.metric_key == metric_key
                    and record.reporting_basis == reporting_basis
                )
            ),
            None,
        )

        metrics.append(
            ComparisonMetric(
                metric_key=metric_key,
                metric_label=(
                    first_record.metric_label if first_record else metric_key
                ),
                fiscal_period=fiscal_period,
                reporting_basis=reporting_basis,
                values=values,
                compatibility_status=compatibility_status,
            )
        )

    metrics.extend(
        build_derived_comparison_metrics(
            documents=documents,
            records=records,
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
