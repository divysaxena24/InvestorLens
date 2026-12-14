
"""Background processing for uploaded financial documents."""

import logging
import shutil
import time
from threading import RLock
from uuid import UUID

import numpy as np
from sqlalchemy import delete, select

from app.db.database import SessionLocal
from app.ingestion.artifacts import (
    save_embeddings_and_metadata,
    validate_embeddings,
)
from app.ingestion.chunker import SemanticChunker
from app.ingestion.embeddings import EmbeddingGenerator
from app.ingestion.extractor import PDFExtractionPipeline
from app.ingestion.kpi_extractor import extract_financial_kpis
from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.services.file_storage import BACKEND_DIR, UPLOAD_DIR
from app.vectorstore.client import get_qdrant_client
from app.vectorstore.ingestion import upsert_document_chunks

logger = logging.getLogger(__name__)

PROCESSED_DIR = BACKEND_DIR / "storage" / "processed"

# Per-document locks coordinate processing and deletion within this process.
_lock_registry_guard = RLock()
_document_locks: dict[str, RLock] = {}


def get_document_lock(document_id: str) -> RLock:
    """Return the shared lock for a document."""

    safe_document_id = str(UUID(document_id))

    with _lock_registry_guard:
        if safe_document_id not in _document_locks:
            _document_locks[safe_document_id] = RLock()

        return _document_locks[safe_document_id]


def process_document(document_id: str, storage_key: str) -> None:
    """Process an uploaded PDF while holding its document lock."""

    safe_document_id = str(UUID(document_id))

    with get_document_lock(safe_document_id):
        _process_document(safe_document_id, storage_key)


def _process_document(
    document_id: str,
    storage_key: str,
    chunker: SemanticChunker | None = None,
    embedding_generator: EmbeddingGenerator | None = None,
) -> None:
    """Extract, chunk, embed, validate, and persist a document."""

    db = SessionLocal()
    total_start = time.perf_counter()

    try:
        document = db.scalar(
            select(Document).where(Document.id == UUID(document_id))
        )

        if document is None:
            logger.warning(
                "Document %s no longer exists; skipping processing",
                document_id,
            )
            return

        document.status = "processing"
        db.commit()

        pdf_path = UPLOAD_DIR / storage_key

        if not pdf_path.is_file():
            raise FileNotFoundError(
                f"Uploaded PDF not found: {storage_key}"
            )

        output_dir = PROCESSED_DIR / document_id
        output_dir.mkdir(parents=True, exist_ok=True)

        pipeline = PDFExtractionPipeline()

        def progress(current: int, total: int) -> None:
            if current % 25 == 0 or current == total:
                logger.info(
                    "Document %s: extracted %d/%d pages",
                    document_id,
                    current,
                    total,
                )

        # Stage 1: Extract PDF pages.
        stage_start = time.perf_counter()
        logger.info("Document %s: starting PDF extraction", document_id)

        pages = pipeline.extract_native(
            pdf_path,
            progress_callback=progress,
        )

        if not pages:
            raise ValueError("No pages could be extracted from the PDF")

        # Extract financial KPIs from native PDF pages.
        kpi_results = None

        try:
            kpi_results = extract_financial_kpis(pages)

            logger.info(
                "Document %s: extracted %d financial KPI records",
                document_id,
                len(kpi_results),
            )
        except Exception:
            logger.exception(
                "Document %s: KPI extraction failed; "
                "continuing with document ingestion",
                document_id,
            )

        pipeline.save_markdown(
            pages,
            output_dir / "extracted.md",
        )

        pipeline.save_quality_report(
            pages,
            output_dir / "quality_report.csv",
        )

        logger.info(
            "Document %s: completed PDF extraction (%d pages) in %.2fs",
            document_id,
            len(pages),
            time.perf_counter() - stage_start,
        )

        # Stage 2: Generate structure-aware chunks.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting semantic chunking (%d pages)",
            document_id,
            len(pages),
        )

        chunker = chunker or SemanticChunker()

        chunks = chunker.chunk_pages(
            pages,
            document_id=document_id,
        )

        if not chunks:
            raise ValueError("No chunks could be generated from the PDF")

        logger.info(
            "Document %s: completed semantic chunking (%d chunks) in %.2fs",
            document_id,
            len(chunks),
            time.perf_counter() - stage_start,
        )

        # Stage 3: Generate embeddings.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting embedding generation (%d chunks)",
            document_id,
            len(chunks),
        )

        embedding_generator = embedding_generator or EmbeddingGenerator()

        vectors = np.asarray(
            embedding_generator.generate(
                [chunk.content for chunk in chunks]
            ),
            dtype=np.float32,
        )

        logger.info(
            "Document %s: completed embedding generation (%d vectors) in %.2fs",
            document_id,
            len(vectors),
            time.perf_counter() - stage_start,
        )

        # Stage 4: Validate embeddings and metadata.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting embedding validation",
            document_id,
        )

        validation = validate_embeddings(chunks, vectors)

        failed_checks = [
            check
            for check, passed in validation.items()
            if not passed
        ]

        if failed_checks:
            raise ValueError(
                f"Embedding validation failed: {', '.join(failed_checks)}"
            )

        logger.info(
            "Document %s: completed embedding validation "
            "(%d dimensions) in %.2fs",
            document_id,
            vectors.shape[1],
            time.perf_counter() - stage_start,
        )

        # Stage 5: Persist vectors and chunk metadata.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting artifact saving",
            document_id,
        )

        save_embeddings_and_metadata(
            chunks=chunks,
            vectors=vectors,
            output_dir=output_dir,
            stem="document",
        )

        logger.info(
            "Document %s: completed artifact saving in %.2fs",
            document_id,
            time.perf_counter() - stage_start,
        )

        # Stage 6: Index document chunks in Qdrant.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting Qdrant ingestion (%d chunks)",
            document_id,
            len(chunks),
        )

        qdrant_client = get_qdrant_client()

        try:
            indexed_count = upsert_document_chunks(
                client=qdrant_client,
                chunks=chunks,
                vectors=vectors,
                user_id=str(document.user_id),
                document_id=document_id,
            )
        finally:
            qdrant_client.close()

        logger.info(
            "Document %s: completed Qdrant ingestion "
            "(%d chunks) in %.2fs",
            document_id,
            indexed_count,
            time.perf_counter() - stage_start,
        )

        # Stage 7: Persist extracted KPIs and mark document processed.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting final database status update",
            document_id,
        )

        if kpi_results is not None:
            db.execute(
                delete(FinancialKPI).where(
                    FinancialKPI.document_id == UUID(document_id)
                )
            )

            db.add_all(
                [
                    FinancialKPI(
                        document_id=UUID(document_id),
                        metric_key=item.metric_key,
                        metric_label=item.metric_label,
                        value=item.value,
                        raw_value=item.raw_value,
                        currency=item.currency,
                        unit=item.unit,
                        fiscal_period=item.fiscal_period,
                        reporting_basis=item.reporting_basis,
                        source_pdf_page=item.source_pdf_page,
                        source_printed_page=item.source_printed_page,
                        source_section=item.source_section,
                        source_text=item.source_text,
                        extraction_method=item.extraction_method,
                        review_required=item.review_required,
                    )
                    for item in kpi_results
                ]
            )

        document.status = "processed"
        db.commit()

        logger.info(
            "Document %s: completed final database status update "
            "(status=processed) in %.2fs",
            document_id,
            time.perf_counter() - stage_start,
        )

        logger.info(
            "Document %s processed successfully: %d pages, "
            "%d chunks in %.2fs",
            document_id,
            len(pages),
            len(chunks),
            time.perf_counter() - total_start,
        )

    except Exception:
        db.rollback()

        logger.exception(
            "Document processing failed after %.2fs: %s",
            time.perf_counter() - total_start,
            document_id,
        )

        try:
            document = db.scalar(
                select(Document).where(Document.id == UUID(document_id))
            )

            if document is not None:
                document.status = "failed"
                db.commit()

        except Exception:
            db.rollback()

            logger.exception(
                "Could not update failure status for document %s",
                document_id,
            )

    finally:
        db.close()


def delete_processed_artifacts(document_id: str) -> None:
    """Delete all generated files for a document."""

    safe_document_id = str(UUID(document_id))

    with get_document_lock(safe_document_id):
        output_dir = PROCESSED_DIR / safe_document_id

        if output_dir.is_dir():
            shutil.rmtree(output_dir)

        logger.info(
            "Processed artifacts deleted for document %s",
            safe_document_id,
        )

"""Background processing for uploaded financial documents."""

import logging
import shutil
import time
from threading import RLock
from uuid import UUID

import numpy as np
from sqlalchemy import delete, select

from app.db.database import SessionLocal
from app.ingestion.artifacts import (
    save_embeddings_and_metadata,
    validate_embeddings,
)
from app.ingestion.chunker import SemanticChunker
from app.ingestion.embeddings import EmbeddingGenerator
from app.ingestion.extractor import PDFExtractionPipeline
from app.ingestion.kpi_extractor import extract_financial_kpis
from app.models.document import Document
from app.models.financial_kpi import FinancialKPI
from app.services.file_storage import BACKEND_DIR, UPLOAD_DIR
from app.vectorstore.client import get_qdrant_client
from app.vectorstore.ingestion import upsert_document_chunks

logger = logging.getLogger(__name__)

PROCESSED_DIR = BACKEND_DIR / "storage" / "processed"

# Per-document locks coordinate processing and deletion within this process.
_lock_registry_guard = RLock()
_document_locks: dict[str, RLock] = {}


def get_document_lock(document_id: str) -> RLock:
    """Return the shared lock for a document."""

    safe_document_id = str(UUID(document_id))

    with _lock_registry_guard:
        if safe_document_id not in _document_locks:
            _document_locks[safe_document_id] = RLock()

        return _document_locks[safe_document_id]


def process_document(document_id: str, storage_key: str) -> None:
    """Process an uploaded PDF while holding its document lock."""

    safe_document_id = str(UUID(document_id))

    with get_document_lock(safe_document_id):
        _process_document(safe_document_id, storage_key)


def _process_document(
    document_id: str,
    storage_key: str,
    chunker: SemanticChunker | None = None,
    embedding_generator: EmbeddingGenerator | None = None,
) -> None:
    """Extract, chunk, embed, validate, and persist a document."""

    db = SessionLocal()
    total_start = time.perf_counter()

    try:
        document = db.scalar(
            select(Document).where(Document.id == UUID(document_id))
        )

        if document is None:
            logger.warning(
                "Document %s no longer exists; skipping processing",
                document_id,
            )
            return

        document.status = "processing"
        db.commit()

        pdf_path = UPLOAD_DIR / storage_key

        if not pdf_path.is_file():
            raise FileNotFoundError(
                f"Uploaded PDF not found: {storage_key}"
            )

        output_dir = PROCESSED_DIR / document_id
        output_dir.mkdir(parents=True, exist_ok=True)

        pipeline = PDFExtractionPipeline()

        def progress(current: int, total: int) -> None:
            if current % 25 == 0 or current == total:
                logger.info(
                    "Document %s: extracted %d/%d pages",
                    document_id,
                    current,
                    total,
                )

        # Stage 1: Extract PDF pages.
        stage_start = time.perf_counter()
        logger.info("Document %s: starting PDF extraction", document_id)

        pages = pipeline.extract_native(
            pdf_path,
            progress_callback=progress,
        )

        if not pages:
            raise ValueError("No pages could be extracted from the PDF")

        # Extract financial KPIs from native PDF pages.
        kpi_results = None

        try:
            kpi_results = extract_financial_kpis(pages)

            logger.info(
                "Document %s: extracted %d financial KPI records",
                document_id,
                len(kpi_results),
            )
        except Exception:
            logger.exception(
                "Document %s: KPI extraction failed; "
                "continuing with document ingestion",
                document_id,
            )

        pipeline.save_markdown(
            pages,
            output_dir / "extracted.md",
        )

        pipeline.save_quality_report(
            pages,
            output_dir / "quality_report.csv",
        )

        logger.info(
            "Document %s: completed PDF extraction (%d pages) in %.2fs",
            document_id,
            len(pages),
            time.perf_counter() - stage_start,
        )

        # Stage 2: Generate structure-aware chunks.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting semantic chunking (%d pages)",
            document_id,
            len(pages),
        )

        chunker = chunker or SemanticChunker()

        chunks = chunker.chunk_pages(
            pages,
            document_id=document_id,
        )

        if not chunks:
            raise ValueError("No chunks could be generated from the PDF")

        logger.info(
            "Document %s: completed semantic chunking (%d chunks) in %.2fs",
            document_id,
            len(chunks),
            time.perf_counter() - stage_start,
        )

        # Stage 3: Generate embeddings.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting embedding generation (%d chunks)",
            document_id,
            len(chunks),
        )

        embedding_generator = embedding_generator or EmbeddingGenerator()

        vectors = np.asarray(
            embedding_generator.generate(
                [chunk.content for chunk in chunks]
            ),
            dtype=np.float32,
        )

        logger.info(
            "Document %s: completed embedding generation (%d vectors) in %.2fs",
            document_id,
            len(vectors),
            time.perf_counter() - stage_start,
        )

        # Stage 4: Validate embeddings and metadata.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting embedding validation",
            document_id,
        )

        validation = validate_embeddings(chunks, vectors)

        failed_checks = [
            check
            for check, passed in validation.items()
            if not passed
        ]

        if failed_checks:
            raise ValueError(
                f"Embedding validation failed: {', '.join(failed_checks)}"
            )

        logger.info(
            "Document %s: completed embedding validation "
            "(%d dimensions) in %.2fs",
            document_id,
            vectors.shape[1],
            time.perf_counter() - stage_start,
        )

        # Stage 5: Persist vectors and chunk metadata.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting artifact saving",
            document_id,
        )

        save_embeddings_and_metadata(
            chunks=chunks,
            vectors=vectors,
            output_dir=output_dir,
            stem="document",
        )

        logger.info(
            "Document %s: completed artifact saving in %.2fs",
            document_id,
            time.perf_counter() - stage_start,
        )

        # Stage 6: Index document chunks in Qdrant.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting Qdrant ingestion (%d chunks)",
            document_id,
            len(chunks),
        )

        qdrant_client = get_qdrant_client()

        try:
            indexed_count = upsert_document_chunks(
                client=qdrant_client,
                chunks=chunks,
                vectors=vectors,
                user_id=str(document.user_id),
                document_id=document_id,
            )
        finally:
            qdrant_client.close()

        logger.info(
            "Document %s: completed Qdrant ingestion "
            "(%d chunks) in %.2fs",
            document_id,
            indexed_count,
            time.perf_counter() - stage_start,
        )

        # Stage 7: Persist extracted KPIs and mark document processed.
        stage_start = time.perf_counter()

        logger.info(
            "Document %s: starting final database status update",
            document_id,
        )

        if kpi_results is not None:
            db.execute(
                delete(FinancialKPI).where(
                    FinancialKPI.document_id == UUID(document_id)
                )
            )

            db.add_all(
                [
                    FinancialKPI(
                        document_id=UUID(document_id),
                        metric_key=item.metric_key,
                        metric_label=item.metric_label,
                        value=item.value,
                        raw_value=item.raw_value,
                        currency=item.currency,
                        unit=item.unit,
                        fiscal_period=item.fiscal_period,
                        reporting_basis=item.reporting_basis,
                        source_pdf_page=item.source_pdf_page,
                        source_printed_page=item.source_printed_page,
                        source_section=item.source_section,
                        source_text=item.source_text,
                        extraction_method=item.extraction_method,
                        review_required=item.review_required,
                    )
                    for item in kpi_results
                ]
            )

        document.status = "processed"
        db.commit()

        logger.info(
            "Document %s: completed final database status update "
            "(status=processed) in %.2fs",
            document_id,
            time.perf_counter() - stage_start,
        )

        logger.info(
            "Document %s processed successfully: %d pages, "
            "%d chunks in %.2fs",
            document_id,
            len(pages),
            len(chunks),
            time.perf_counter() - total_start,
        )

    except Exception:
        db.rollback()

        logger.exception(
            "Document processing failed after %.2fs: %s",
            time.perf_counter() - total_start,
            document_id,
        )

        try:
            document = db.scalar(
                select(Document).where(Document.id == UUID(document_id))
            )

            if document is not None:
                document.status = "failed"
                db.commit()

        except Exception:
            db.rollback()

            logger.exception(
                "Could not update failure status for document %s",
                document_id,
            )

    finally:
        db.close()


def delete_processed_artifacts(document_id: str) -> None:
    """Delete all generated files for a document."""

    safe_document_id = str(UUID(document_id))

    with get_document_lock(safe_document_id):
        output_dir = PROCESSED_DIR / safe_document_id

        if output_dir.is_dir():
            shutil.rmtree(output_dir)

        logger.info(
            "Processed artifacts deleted for document %s",
            safe_document_id,
        )
