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