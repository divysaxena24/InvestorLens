from decimal import Decimal
from uuid import uuid4

from app.models.document import Document
from app.models.financial_kpi import FinancialKPI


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


def create_kpi(db_session, document, value, currency="INR", unit="crore"):
    kpi = FinancialKPI(
        document_id=document.id,
        metric_key="revenue_from_operations",
        metric_label="Revenue from operations",
        value=Decimal(value) if value is not None else None,
        raw_value=str(value),
        currency=currency,
        unit=unit,
        fiscal_period="FY2025",
        reporting_basis="consolidated",
        source_pdf_page=10,
        source_printed_page=8,
        source_text="Revenue from operations",
        extraction_method="test",
        review_required=False,
    )
    db_session.add(kpi)
    db_session.commit()
    return kpi


def test_comparison_returns_compatible_values(
    client, db_session, test_user
):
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
    assert {
    	Decimal(item["value"])
    	for item in revenue["values"]
	} == {
    	Decimal("1000"),
    	Decimal("1500"),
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


def test_comparison_flags_incompatible_currency(
    client, db_session, test_user
):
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


def test_comparison_rejects_duplicate_document_ids(
    client, db_session, test_user
):
    document = create_document(db_session, test_user.id, "Company A")

    response = client.post(
        BASE_URL,
        json={"document_ids": [str(document.id), str(document.id)]},
    )

    assert response.status_code == 422