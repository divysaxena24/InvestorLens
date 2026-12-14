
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
