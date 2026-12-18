from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class CompanyComparisonRequest(BaseModel):
    document_ids: list[UUID] = Field(min_length=2, max_length=4)


class ComparisonDocument(BaseModel):
    document_id: UUID
    company_name: str
    filename: str
    report_period: str | None = None


class ComparisonValue(BaseModel):
    document_id: UUID
    company_name: str
    value: Decimal | None = None
    currency: str | None = None
    unit: str | None = None
    fiscal_period: str | None = None
    reporting_basis: str | None = None
    source_pdf_page: int | None = None
    source_printed_page: int | None = None
    status: str


class ComparisonMetric(BaseModel):
    metric_key: str
    metric_label: str
    fiscal_period: str | None = None
    values: list[ComparisonValue]
    compatibility_status: str


class CompanyComparisonResponse(BaseModel):
    documents: list[ComparisonDocument]
    metrics: list[ComparisonMetric]
