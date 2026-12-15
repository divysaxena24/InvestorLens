from app.models.document import Document

BASE_URL = "/api/v1/documents"


def test_user_cannot_access_another_users_document_kpis(
    client,
    db_session,
    other_user,
):
    document = Document(
        user_id=other_user.id,
        filename="private-report.pdf",
        storage_key="private-report.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        status="processed",
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)

    response = client.get(
        f"{BASE_URL}/{document.id}/kpis"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"



def test_user_cannot_access_another_users_financial_analysis(
    client,
    db_session,
    other_user,
):
    document = Document(
        user_id=other_user.id,
        filename="private-report.pdf",
        storage_key="private-report.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        status="processed",
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)

    response = client.get(
        f"{BASE_URL}/{document.id}/analysis"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"



def test_financial_analysis_endpoint_returns_expected_structure(
    client,
    db_session,
    test_user,
):
    from decimal import Decimal

    from app.models.financial_kpi import FinancialKPI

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

    kpi = FinancialKPI(
        document_id=document.id,
        metric_key="revenue_from_operations",
        metric_label="Revenue from Operations",
        value=Decimal(100),
        raw_value="100",
        currency="INR",
        unit="crore",
        fiscal_period="FY2025",
        reporting_basis="consolidated",
        source_pdf_page=10,
        source_text="Revenue from operations: 100",
        review_required=False,
    )
    db_session.add(kpi)
    db_session.commit()

    response = client.get(
        f"{BASE_URL}/{document.id}/analysis"
    )

    assert response.status_code == 200

    data = response.json()
    assert data["document_id"] == str(document.id)
    assert data["kpi_count"] == 1
    assert isinstance(data["ratios"], list)
    assert isinstance(data["yoy_growth"], list)
    assert isinstance(data["anomalies"], list)
