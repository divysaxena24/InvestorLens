
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.authorization import get_owned_document
from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.analysis_run import AnalysisRun
from app.models.financial_kpi import FinancialKPI
from app.models.user import User
from app.schemas.analysis_run import (
    AnalysisRunDetailResponse,
    AnalysisRunSummaryResponse,
)
from app.schemas.financial_kpi import (
    FinancialAnalysisResponse,
    FinancialKPIResponse,
)
from app.services.analysis_history_service import (
    create_analysis_run,
    get_analysis_run,
    list_analysis_runs,
)
from app.services.financial_analysis_service import (
    analyze_document_financials,
)

router = APIRouter(prefix="/documents", tags=["Financial KPIs"])


def require_processed_document(
    document_id: UUID,
    current_user: User,
    db: Session,
):
    document = get_owned_document(document_id, current_user, db)

    if document.status != "processed":
        raise HTTPException(
            status_code=409,
            detail="Document processing is not complete",
        )

    return document


@router.get(
    "/{document_id}/kpis",
    response_model=list[FinancialKPIResponse],
)
def get_document_kpis(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_processed_document(document_id, current_user, db)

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
    require_processed_document(document_id, current_user, db)
    return analyze_document_financials(document_id, db)


@router.post(
    "/{document_id}/analysis-runs",
    response_model=AnalysisRunDetailResponse,
    status_code=201,
)
def create_document_analysis_run(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_processed_document(document_id, current_user, db)

    try:
        return create_analysis_run(document_id, db)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create analysis run",
        ) from exc


@router.get(
    "/{document_id}/analysis-runs",
    response_model=list[AnalysisRunSummaryResponse],
)
def get_document_analysis_runs(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_processed_document(document_id, current_user, db)
    return list_analysis_runs(document_id, db)


@router.get(
    "/{document_id}/analysis-runs/{run_id}",
    response_model=AnalysisRunDetailResponse,
)
def get_document_analysis_run(
    document_id: UUID,
    run_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_processed_document(document_id, current_user, db)

    run: AnalysisRun | None = get_analysis_run(
        document_id,
        run_id,
        db,
    )

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="Analysis run not found",
        )

    return run
