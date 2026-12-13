
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class FinancialKPI(Base):
    __tablename__ = "financial_kpis"

    __table_args__ = (
        Index(
            "ix_financial_kpis_document_metric_period",
            "document_id",
            "metric_key",
            "fiscal_period",
        ),
        Index(
            "ix_financial_kpis_basis_period",
            "reporting_basis",
            "fiscal_period",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    metric_key: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    metric_label: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    value: Mapped[Decimal | None] = mapped_column(
        Numeric(28, 8),
        nullable=True,
    )

    raw_value: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    currency: Mapped[str | None] = mapped_column(
        String(10),
        nullable=True,
    )

    unit: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    fiscal_period: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    reporting_basis: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    source_pdf_page: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    source_printed_page: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    source_section: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    source_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    extraction_method: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="deterministic",
    )

    review_required: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    document = relationship(
        "Document",
        back_populates="financial_kpis",
    )
