
from decimal import Decimal
from uuid import uuid4

from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.services.comparison_service import (
    calculate_document_ratios,
    calculate_document_yoy,
)

BASE_URL = "/api/v1/comparison"


def create_document(db_session, user_id, company_name):
    document = Document(
        user_id=user_id,
        filename=f"{company_name}.pdf",
        storage_key=f"{uuid4()}.pdf",
        file_size_bytes=1024,
        company_name=company_name,
        report_period="FY2025",
        status="processed",
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)
    return document


def create_kpi(
    db_session,
    document,
    value,
    currency="INR",
    unit="crore",
    reporting_basis="consolidated",
    metric_key="revenue_from_operations",
    fiscal_period="FY2025",
    review_required=False,
):
    kpi = FinancialKPI(
        document_id=document.id,
        metric_key=metric_key,
        metric_label=metric_key.replace("_", " ").title(),
        value=Decimal(value) if value is not None else None,
        raw_value=str(value),
        currency=currency,
        unit=unit,
        fiscal_period=fiscal_period,
        reporting_basis=reporting_basis,
        source_pdf_page=10,
        source_printed_page=8,
        source_text=metric_key.replace("_", " ").title(),
        extraction_method="test",
        review_required=review_required,
    )
    db_session.add(kpi)
    db_session.commit()
    return kpi


def test_comparison_returns_compatible_values(client, db_session, test_user):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, test_user.id, "Company B")

    create_kpi(db_session, first, "1000")
    create_kpi(db_session, second, "1500")

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 200

    result = response.json()
    assert len(result["documents"]) == 2

    revenue = next(
        metric
        for metric in result["metrics"]
        if metric["metric_key"] == "revenue_from_operations"
    )

    assert revenue["compatibility_status"] == "comparable"
    assert {Decimal(item["value"]) for item in revenue["values"]} == {
        Decimal(1000),
        Decimal(1500),
    }


def test_comparison_rejects_other_users_document(
    client, db_session, test_user, other_user
):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, other_user.id, "Private Company")

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 404


def test_comparison_flags_incompatible_currency(client, db_session, test_user):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, test_user.id, "Company B")

    create_kpi(db_session, first, "1000", currency="INR")
    create_kpi(db_session, second, "1500", currency="USD")

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 200
    metric = response.json()["metrics"][0]

    assert metric["compatibility_status"] == "incompatible_metadata"


def test_comparison_rejects_duplicate_document_ids(client, db_session, test_user):
    document = create_document(db_session, test_user.id, "Company A")

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(document.id), str(document.id)]},
    )

    assert response.status_code == 422


def test_comparison_rejects_missing_currency(client, db_session, test_user):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, test_user.id, "Company B")

    create_kpi(db_session, first, "1000", currency=None)
    create_kpi(db_session, second, "1500", currency=None)

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 200
    assert response.json()["metrics"][0]["compatibility_status"] == (
        "incompatible_metadata"
    )


def test_comparison_rejects_missing_unit(client, db_session, test_user):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, test_user.id, "Company B")

    create_kpi(db_session, first, "1000", unit=None)
    create_kpi(db_session, second, "1500", unit=None)

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 200
    assert response.json()["metrics"][0]["compatibility_status"] == (
        "incompatible_metadata"
    )


def test_comparison_rejects_missing_reporting_basis(
    client, db_session, test_user
):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, test_user.id, "Company B")

    create_kpi(db_session, first, "1000", reporting_basis=None)
    create_kpi(db_session, second, "1500", reporting_basis=None)

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 200
    assert response.json()["metrics"][0]["compatibility_status"] == (
        "incompatible_metadata"
    )


def test_comparison_calculates_net_profit_margin(db_session, test_user):
    document = create_document(db_session, test_user.id, "Company A")

    create_kpi(
        db_session,
        document,
        "1000",
        metric_key="revenue_from_operations",
    )
    create_kpi(
        db_session,
        document,
        "150",
        metric_key="profit_after_tax",
    )

    records = (
        db_session.query(FinancialKPI)
        .filter(FinancialKPI.document_id == document.id)
        .all()
    )

    results = calculate_document_ratios(records)

    margin = next(
        result for result in results
        if result.metric_key == "net_profit_margin"
    )

    assert margin.status == "calculated"
    assert margin.value == Decimal("15.0")
    assert margin.formula
    assert margin.inputs == {
        "profit_after_tax": Decimal(150),
        "revenue_from_operations": Decimal(1000),
    }


def test_comparison_calculates_revenue_yoy_growth(db_session, test_user):
    document = create_document(db_session, test_user.id, "Company A")

    create_kpi(
        db_session,
        document,
        "1000",
        metric_key="revenue_from_operations",
        fiscal_period="FY2024",
    )
    create_kpi(
        db_session,
        document,
        "1200",
        metric_key="revenue_from_operations",
        fiscal_period="FY2025",
    )

    records = (
        db_session.query(FinancialKPI)
        .filter(FinancialKPI.document_id == document.id)
        .all()
    )

    results = calculate_document_yoy(records)

    growth = next(
        result for result in results
        if result.metric_key == "revenue_from_operations_yoy_growth"
    )

    assert growth.status == "calculated"
    assert growth.value == Decimal("20.0")
    assert growth.formula
    assert growth.inputs == {
        "current": Decimal(1200),
        "previous": Decimal(1000),
    }



def test_missing_ratio_inputs_preserve_each_fiscal_period(db_session, test_user):
    document = create_document(db_session, test_user.id, "Company A")

    for period, revenue in [
        ("FY2024", "1000"),
        ("FY2025", "1200"),
    ]:
        create_kpi(
            db_session,
            document,
            revenue,
            metric_key="revenue_from_operations",
            fiscal_period=period,
        )

    records = (
        db_session.query(FinancialKPI)
        .filter(FinancialKPI.document_id == document.id)
        .all()
    )

    results = calculate_document_ratios(records)

    margins = [
        result
        for result in results
        if result.metric_key == "net_profit_margin"
    ]

    assert {result.fiscal_period for result in margins} == {
        "FY2024",
        "FY2025",
    }
    assert all(result.status == "missing_metric" for result in margins)


def test_comparison_api_returns_ratio_and_yoy_evidence(
    client, db_session, test_user
):
    first = create_document(db_session, test_user.id, "Company A")
    second = create_document(db_session, test_user.id, "Company B")

    for document, revenue_values, profit_values in [
        (first, ("1000", "1200"), ("100", "180")),
        (second, ("2000", "2200"), ("200", "220")),
    ]:
        for period, revenue, profit in zip(
            ("FY2024", "FY2025"), revenue_values, profit_values
        ):
            create_kpi(
                db_session, document, revenue,
                metric_key="revenue_from_operations",
                fiscal_period=period,
            )
            create_kpi(
                db_session, document, profit,
                metric_key="profit_after_tax",
                fiscal_period=period,
            )

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(first.id), str(second.id)]},
    )

    assert response.status_code == 200
    metrics = response.json()["metrics"]

    margin = next(
        item for item in metrics
        if item["metric_key"] == "net_profit_margin"
        and item["fiscal_period"] == "FY2025"
    )
    growth = next(
        item for item in metrics
        if item["metric_key"] == "revenue_from_operations_yoy_growth"
        and item["fiscal_period"] == "FY2025"
    )

    assert margin["compatibility_status"] == "comparable"
    assert growth["compatibility_status"] == "comparable"

    for metric in (margin, growth):
        for value in metric["values"]:
            assert value["formula"]
            assert len(value["calculation_inputs"]) == 2
            assert all(
                item["source_pdf_page"] == 10
                for item in value["calculation_inputs"]
            )
