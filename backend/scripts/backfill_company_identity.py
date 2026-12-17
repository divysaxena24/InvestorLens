
"""Backfill company identity from an already extracted report."""

import argparse
import re
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.db.database import SessionLocal
from app.ingestion.company_extractor import extract_company_identity
from app.ingestion.models import PageExtraction
from app.models.document import Document

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROCESSED_DIR = BACKEND_DIR / "storage" / "processed"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--document-id", required=True)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist the identity in PostgreSQL.",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        document = db.scalar(
            select(Document).where(Document.id == UUID(args.document_id))
        )

        if document is None:
            raise SystemExit("Document not found.")

        if document.status != "processed":
            raise SystemExit("Document is not processed.")

        markdown_path = (
            PROCESSED_DIR / str(document.id) / "extracted.md"
        )

        if not markdown_path.is_file():
            raise SystemExit(f"Extracted report not found: {markdown_path}")

        content = markdown_path.read_text(encoding="utf-8")
        blocks = re.split(r"(?=<!-- Page \d+)", content)

        pages = []
        for block in blocks:
            match = re.search(r"<!-- Page (\d+)", block)
            if match:
                pages.append(
                    PageExtraction(
                        pdf_page=int(match.group(1)),
                        text=block,
                    )
                )

        identity = extract_company_identity(pages)

        print(f"Document: {document.filename}")
        print(f"Detected company: {identity.company_name}")
        print(f"Source PDF page: {identity.source_pdf_page}")
        print(f"Ambiguous: {identity.ambiguous}")

        if identity.ambiguous or not identity.company_name:
            raise SystemExit("No unambiguous company identity. No update made.")

        if (
            document.company_name
            and document.company_name.casefold()
            != identity.company_name.casefold()
        ):
            raise SystemExit(
                "Existing company identity conflicts with extracted identity. "
                "No update made."
            )

        if not args.apply:
            print("DRY RUN: Database unchanged. Use --apply to persist.")
            return

        document.company_name = identity.company_name
        document.company_name_source_pdf_page = identity.source_pdf_page
        db.commit()

        print("Company identity successfully saved to PostgreSQL.")


if __name__ == "__main__":
    main()
