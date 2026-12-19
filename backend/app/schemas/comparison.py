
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


class ComparisonInputEvidence(BaseModel):
    metric_key: str
    value: Decimal
    fiscal_period: str | None = None
    currency: str | None = None
    unit: str | None = None
    reporting_basis: str | None = None
    source_pdf_page: int | None = None
    source_printed_page: int | None = None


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
    formula: str | None = None
    calculation_inputs: list[ComparisonInputEvidence] = Field(
        default_factory=list
    )


class ComparisonMetric(BaseModel):
    metric_key: str
    metric_label: str
    fiscal_period: str | None = None
    reporting_basis: str | None = None
    metric_type: str = "reported"
    values: list[ComparisonValue]
    compatibility_status: str


class CompanyComparisonResponse(BaseModel):
    documents: list[ComparisonDocument]
    metrics: list[ComparisonMetric]
