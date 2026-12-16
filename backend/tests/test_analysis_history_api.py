
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.models.analysis_run import AnalysisRun
from app.models.document import Document
from app.models.financial_kpi import FinancialKPI

BASE_URL = "/api/v1/documents"


def create_processed_document(db_session, user):
    document = Document(
        user_id=user.id,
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


def add_revenue_kpi(db_session, document_id):
    kpi = FinancialKPI(
        document_id=document_id,
        metric_key="revenue_from_operations",
        metric_label="Revenue from Operations",
        value=Decimal(100),
        raw_value="100",
        currency="INR",
        unit="crore",
        fiscal_period="FY2025",
        reporting_basis="consolidated",
        source_pdf_page=10,
        source_printed_page=8,
        source_section="Statement of Profit and Loss",
        source_text="Revenue from operations: 100",
        extraction_method="text",
        review_required=False,
    )
    db_session.add(kpi)
    db_session.commit()
    db_session.refresh(kpi)
    return kpi


def test_create_analysis_runs_creates_new_versions(
    client,
    db_session,
    test_user,
):
    document = create_processed_document(db_session, test_user)
    add_revenue_kpi(db_session, document.id)

    first = client.post(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )
    second = client.post(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )

    assert first.status_code == 201
    assert second.status_code == 201

    first_data = first.json()
    second_data = second.json()

    assert first_data["version"] == 1
    assert second_data["version"] == 2
    assert first_data["id"] != second_data["id"]

    assert first_data["results"]["kpi_count"] == 1
    assert first_data["results"]["kpis"][0]["source_pdf_page"] == 10


def test_analysis_history_returns_versions_newest_first(
    client,
    db_session,
    test_user,
):
    document = create_processed_document(db_session, test_user)
    add_revenue_kpi(db_session, document.id)

    client.post(f"{BASE_URL}/{document.id}/analysis-runs")
    client.post(f"{BASE_URL}/{document.id}/analysis-runs")

    response = client.get(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )

    assert response.status_code == 200
    data = response.json()

    assert len(data) == 2
    assert [item["version"] for item in data] == [2, 1]


def test_get_analysis_run_returns_saved_snapshot(
    client,
    db_session,
    test_user,
):
    document = create_processed_document(db_session, test_user)
    add_revenue_kpi(db_session, document.id)

    created = client.post(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )
    run_id = created.json()["id"]

    response = client.get(
        f"{BASE_URL}/{document.id}/analysis-runs/{run_id}"
    )

    assert response.status_code == 200
    data = response.json()

    assert data["id"] == run_id
    assert data["version"] == 1
    assert data["results"]["kpi_count"] == 1
    assert data["results"]["kpis"][0]["metric_key"] == (
        "revenue_from_operations"
    )


def test_user_cannot_create_analysis_for_another_users_document(
    client,
    db_session,
    other_user,
):
    document = create_processed_document(db_session, other_user)

    response = client.post(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"


def test_user_cannot_access_another_users_analysis_history(
    client,
    db_session,
    other_user,
):
    document = create_processed_document(db_session, other_user)

    response = client.get(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"


def test_analysis_run_detail_returns_404_for_unknown_run(
    client,
    db_session,
    test_user,
):
    document = create_processed_document(db_session, test_user)

    response = client.get(
        f"{BASE_URL}/{document.id}/analysis-runs/"
        "00000000-0000-0000-0000-000000000000"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Analysis run not found"


def test_analysis_history_rejects_unprocessed_document(
    client,
    db_session,
    test_user,
):
    document = Document(
        user_id=test_user.id,
        filename="pending-report.pdf",
        storage_key="pending-report.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        status="processing",
    )
    db_session.add(document)
    db_session.commit()
    db_session.refresh(document)

    response = client.post(
        f"{BASE_URL}/{document.id}/analysis-runs"
    )

    assert response.status_code == 409


def test_analysis_run_versions_are_unique_per_document(
    db_session,
    test_user,
):
    document = create_processed_document(db_session, test_user)

    first = AnalysisRun(
        document_id=document.id,
        version=1,
        status="completed",
        results={"kpi_count": 0},
        engine_version="1.0.0",
    )
    second = AnalysisRun(
        document_id=document.id,
        version=1,
        status="completed",
        results={"kpi_count": 0},
        engine_version="1.0.0",
    )

    db_session.add(first)
    db_session.commit()

    db_session.add(second)

    try:
        db_session.commit()
        raise AssertionError("Duplicate analysis version was accepted")
    except IntegrityError:
	    db_session.rollback()
