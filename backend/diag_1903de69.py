from uuid import UUID
from pathlib import Path

import pymupdf4llm
from sqlalchemy import select

from app.db.database import SessionLocal
from app.models.document import Document

document_id = UUID("1903de69-f490-4f4c-841a-b3b47ac63c49")

db = SessionLocal()

try:
    doc = db.scalar(
        select(Document).where(Document.id == document_id)
    )

    if doc is None:
        raise RuntimeError("Document not found in database")

    storage_key = doc.storage_key

    print("DB status:", doc.status)
    print("Storage key:", storage_key)

finally:
    db.close()

pdf = Path("storage/uploads") / storage_key

print("PDF exists:", pdf.is_file())

if not pdf.is_file():
    raise FileNotFoundError(pdf)

print("PDF size:", pdf.stat().st_size)

result = pymupdf4llm.to_markdown(
    str(pdf),
    pages=[0],
    page_chunks=True,
)

print("Page 1 characters:", len(result[0]["text"]))
print("DIAGNOSTIC PASSED")
