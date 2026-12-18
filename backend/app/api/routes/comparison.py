from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.authorization import get_owned_document
from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.comparison import (
    CompanyComparisonRequest,
    CompanyComparisonResponse,
)
from app.services.comparison_service import compare_company_reports

router = APIRouter(prefix="/comparison", tags=["Company Comparison"])


@router.post(
    "",
    response_model=CompanyComparisonResponse,
)
def compare_reports(
    payload: CompanyComparisonRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(set(payload.document_ids)) != len(payload.document_ids):
        raise HTTPException(
            status_code=422,
            detail="Duplicate document IDs are not allowed",
        )

    documents = [
        get_owned_document(document_id, current_user, db)
        for document_id in payload.document_ids
    ]

    unprocessed = [
        document.filename
        for document in documents
        if document.status != "processed"
    ]

    if unprocessed:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "All selected reports must be processed",
                "documents": unprocessed,
            },
        )

    return compare_company_reports(documents, db)