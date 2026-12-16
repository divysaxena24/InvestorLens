from decimal import Decimal

from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.services.financial_analysis_service import (
    analyze_document_financials,
)


def create_document(db_session, test_user):
    document = Document(
        user_id=test_user.id,
        filename="financial-report.pdf",
        storage_key="financial-report.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        status="processed",
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)
    return document


def add_kpi(
    db_session,
    document_id,
    metric_key,
    value,
    period,
):
    kpi = FinancialKPI(
        document_id=document_id,
        metric_key=metric_key,
        metric_label=metric_key.replace("_", " ").title(),
        value=Decimal(value),
        raw_value=value,
        currency="INR",
        unit="crore",
        fiscal_period=period,
        reporting_basis="consolidated",
        source_pdf_page=10,
        source_text=f"{metric_key}: {value}",
        review_required=False,
    )
    db_session.add(kpi)
    db_session.commit()


def test_analyze_document_financials_calculates_ratios_and_yoy(
    db_session,
    test_user,
):
    document = create_document(db_session, test_user)

    add_kpi(db_session, document.id, "revenue_from_operations", "100", "FY2024")
    add_kpi(db_session, document.id, "revenue_from_operations", "120", "FY2025")
    add_kpi(db_session, document.id, "profit_after_tax", "10", "FY2024")
    add_kpi(db_session, document.id, "profit_after_tax", "15", "FY2025")

    result = analyze_document_financials(document.id, db_session)

    assert result["kpi_count"] == 4

    revenue_growth = next(
        item
        for item in result["yoy_growth"]
        if item.metric_key == "revenue_from_operations_yoy_growth"
    )
    assert revenue_growth.value == Decimal(20)
    assert revenue_growth.status == "calculated"

    pat_growth = next(
        item
        for item in result["yoy_growth"]
        if item.metric_key == "profit_after_tax_yoy_growth"
    )
    assert pat_growth.value == Decimal(50)
    assert pat_growth.status == "calculated"


def test_analyze_document_financials_with_no_kpis(
    db_session,
    test_user,
):
    document = create_document(db_session, test_user)

    result = analyze_document_financials(document.id, db_session)

    assert result["kpi_count"] == 0
    assert result["ratios"] == []
    assert result["yoy_growth"] == []
    assert result["anomalies"] == []
