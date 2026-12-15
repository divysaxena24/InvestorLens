
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class FinancialKPIResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    metric_key: str
    metric_label: str
    value: Decimal | None = None
    raw_value: str
    currency: str | None = None
    unit: str | None = None
    fiscal_period: str | None = None
    reporting_basis: str | None = None
    source_pdf_page: int
    source_printed_page: int | None = None
    source_section: str | None = None
    source_text: str
    extraction_method: str
    review_required: bool
    created_at: datetime


class CalculationResultResponse(BaseModel):
    metric_key: str
    value: Decimal | None = None
    formula: str
    inputs: dict[str, Decimal]
    fiscal_period: str | None = None
    reporting_basis: str | None = None
    currency: str | None = None
    unit: str | None = None
    status: str


class AnomalyResponse(BaseModel):
    metric_key: str
    fiscal_period: str | None = None
    reporting_basis: str | None = None
    value: Decimal | None = None
    anomaly_type: str
    severity: str
    message: str


class FinancialAnalysisResponse(BaseModel):
    document_id: UUID
    kpi_count: int
    ratios: list[CalculationResultResponse]
    yoy_growth: list[CalculationResultResponse]
    anomalies: list[AnomalyResponse]
