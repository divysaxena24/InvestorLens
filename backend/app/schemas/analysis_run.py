
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AnalysisRunSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    version: int
    status: str
    engine_version: str
    created_at: datetime
    completed_at: datetime | None = None


class AnalysisRunDetailResponse(AnalysisRunSummaryResponse):
    results: dict[str, Any] | None = None
