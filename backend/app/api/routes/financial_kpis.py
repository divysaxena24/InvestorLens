
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authorization import get_owned_document
from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.financial_kpi import FinancialKPI
from app.models.user import User
from app.schemas.financial_kpi import (
    FinancialAnalysisResponse,
    FinancialKPIResponse,
)
from app.services.financial_analysis_service import (
    analyze_document_financials,
)

router = APIRouter(prefix="/documents", tags=["Financial KPIs"])


@router.get(
    "/{document_id}/kpis",
    response_model=list[FinancialKPIResponse],
)
def get_document_kpis(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = get_owned_document(document_id, current_user, db)

    if document.status != "processed":
        raise HTTPException(
            status_code=409,
            detail="Document processing is not complete",
        )

    statement = (
        select(FinancialKPI)
        .where(FinancialKPI.document_id == document_id)
        .order_by(
            FinancialKPI.metric_key,
            FinancialKPI.fiscal_period,
            FinancialKPI.source_pdf_page,
        )
    )

    return list(db.scalars(statement).all())


@router.get(
    "/{document_id}/analysis",
    response_model=FinancialAnalysisResponse,
)
def get_document_financial_analysis(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = get_owned_document(document_id, current_user, db)

    if document.status != "processed":
        raise HTTPException(
            status_code=409,
            detail="Document processing is not complete",
        )

    return analyze_document_financials(document_id, db)