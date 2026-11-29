# InvestorLens 2.0

> Enterprise-grade AI-powered financial intelligence & annual report analysis engine.

InvestorLens 2.0 transforms long, complex corporate financial documents (e.g., 300+ page integrated annual reports) into structured, verifiable financial intelligence using deterministic extraction quality checks, structure-aware semantic chunking, dense vector embeddings, and a full-stack authenticated research workspace.

---

## Key Features

- **Validated PDF Ingestion**: High-fidelity native PDF extraction via `pymupdf4llm` combined with selective OCR using `rapidocr-onnxruntime` for corrupted glyphs and font CMaps.
- **Extraction Quality Assurance**: Automated per-page anomaly detection flagging Unicode replacement characters, mojibake encoding issues, suspicious Greek-substituted digits, broken kerning/word spacing, and malformed tables.
- **Accurate Metadata Preservation**: Header/footer spatial bounding-box inspection mapping PDF pages to true printed report page numbers (resolving multi-page offsets) and document sections without hallucination.
- **Structure-Aware Semantic Chunking**: Strictly enforced chunk limits (`max_chars=3200`, `overlap_chars=400`) that repeat table headers/separators across splits, safely unpack complex layout-derived tables, prevent mid-word splits, and preserve full page provenance across every chunk.
- **Dense Vector Embedding & Validation**: Normalized 384-dimensional dense vectors generated via `sentence-transformers/all-MiniLM-L6-v2` with automated checks for count, dimensionality, finiteness, unit L2 norms, unique chunk IDs, and metadata preservation, persisted as compressed NumPy (`.npz`) and JSON artifacts.
- **Qdrant Vector Store Integration**: Dedicated `investorlens_chunks` collection (384-dim cosine similarity) with deterministic UUIDv5 point IDs and full page/quality metadata payloads.
- **Authenticated Document API & Background Processing**: FastAPI `/api/v1/documents` endpoints (`POST /upload`, `GET`, `GET /{document_id}`, `DELETE /{document_id}`) protected by Clerk JWT verification (JWKS), per-user document ownership enforcement, 25 MB PDF signature validation, and thread-safe background document processing.
- **PostgreSQL Persistence**: SQLAlchemy 2.x data models for `users`, `documents`, `conversations`, and `messages` (including JSONB citation storage).
- **Next.js Frontend & Clerk Auth**: Next.js 16 App Router workspace with Tailwind CSS v4, shadcn/ui components, Clerk sign-in/sign-up flows, route protection middleware (`src/proxy.ts`), and a responsive Financial Research Dashboard shell.

---

## Architecture & Technology Stack

| Component | Technology | Status / Description |
| :--- | :--- | :--- |
| **Backend API** | Python 3.12, FastAPI, Uvicorn | Async REST API with health checks & `/api/v1/documents` routes |
| **Authentication** | Clerk (`@clerk/nextjs`, `PyJWT[crypto]`) | Frontend auth UI/middleware + backend JWKS JWT verification & user sync |
| **PDF Extraction & OCR** | PyMuPDF (`pymupdf4llm`), RapidOCR ONNX | Native Markdown extraction & targeted fallback OCR |
| **Chunking & Embeddings** | Custom `SemanticChunker`, `sentence-transformers` | Structure-aware chunking & `all-MiniLM-L6-v2` (384-dim) vectors |
| **Vector Storage** | Qdrant (`qdrant-client`) | `investorlens_chunks` cosine collection & payload metadata |
| **Relational Storage** | PostgreSQL 17, SQLAlchemy 2, Psycopg 3 | Users, documents, conversations, and messages persistence |
| **Frontend** | Next.js 16.4, React 19, TypeScript, Tailwind CSS v4, shadcn/ui | Landing page, auth routes, and dashboard workspace UI |
| **Infrastructure** | Docker Compose | Local `qdrant/qdrant` and `postgres:17-alpine` services |
| **LLM Reasoning & RAG** | Groq / Llama 3, Retrieval & Analyst modules | Planned / in-progress (`analyst/`, `financial/`, `retrieval/` scaffolds) |

---

## Project Structure

```text
InvestorLens/
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   │   └── documents.py           # Authenticated document upload, list, get, delete routes
│   │   ├── core/
│   │   │   ├── authorization.py       # Document ownership & access control
│   │   │   ├── config.py              # Pydantic settings (CLERK_ISSUER, etc.)
│   │   │   ├── deps.py                # FastAPI auth dependency & Clerk-to-DB user sync
│   │   │   └── security.py            # Clerk RS256 JWKS JWT verification
│   │   ├── db/
│   │   │   └── database.py            # SQLAlchemy engine, SessionLocal, get_db dependency
│   │   ├── ingestion/
│   │   │   ├── artifacts.py           # Embedding validation & .npz / JSON persistence
│   │   │   ├── chunker.py             # Structure-aware semantic chunker
│   │   │   ├── compare.py             # Native vs OCR diff & discrepancy checker
│   │   │   ├── embeddings.py          # Dense vector embedding generator
│   │   │   ├── extractor.py           # End-to-end PDF extraction pipeline
│   │   │   ├── metadata.py            # Header/footer metadata & page offset extractor
│   │   │   ├── models.py              # Ingestion dataclasses (PageExtraction, DocumentChunk, etc.)
│   │   │   ├── quality.py             # Extraction quality heuristics & anomaly flags
│   │   │   └── report.py              # Quality audit CSV report generator
│   │   ├── models/                    # SQLAlchemy models (user, document, conversation, message)
│   │   ├── schemas/                   # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── document_processor.py  # Background extraction, chunking & embedding worker
│   │   │   └── file_storage.py        # PDF validation (25 MB limit, %PDF- header) & UUID storage
│   │   ├── vectorstore/
│   │   │   └── collections.py         # Qdrant collection setup (investorlens_chunks)
│   │   ├── analyst/                   # AI analyst module (scaffold)
│   │   ├── financial/                 # Financial metrics module (scaffold)
│   │   ├── retrieval/                 # Hybrid retrieval module (scaffold)
│   │   └── main.py                    # FastAPI app initialization & health endpoints
│   ├── data/
│   │   ├── raw/                       # Raw annual reports (e.g., TCS Annual Report 2024-25)
│   │   └── processed/                 # Extracted Markdown, CSV audits & compressed embeddings
│   ├── scripts/
│   │   ├── extract_pdf.py             # Native PDF extraction script
│   │   ├── compare_extraction.py      # Selective OCR comparison script
│   │   ├── embed_document.py          # End-to-end extraction -> chunking -> embedding pipeline
│   │   ├── ingest_qdrant.py           # Load precomputed .npz & JSON chunks into Qdrant
│   │   ├── render_pdf_page.py         # High-res PDF page renderer
│   │   ├── test_embeddings.py         # Standalone semantic similarity check
│   │   ├── test_ocr_batch.py          # Batch OCR verification script
│   │   └── test_ocr_page.py           # Single-page OCR verification script
│   ├── tests/                         # Pytest suite (61 tests across 10 test modules)
│   └── pyproject.toml                 # Backend dependencies managed with uv
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── dashboard/page.tsx     # Protected financial research workspace UI
│   │   │   ├── sign-in/[[...sign-in]]/
│   │   │   ├── sign-up/[[...sign-up]]/
│   │   │   ├── layout.tsx             # Root layout with ClerkProvider & typography
│   │   │   └── page.tsx               # Landing page with conditional auth controls
│   │   ├── components/
│   │   │   ├── dashboard/             # Sidebar, header, metric cards, recent reports, insights
│   │   │   └── ui/                    # Reusable shadcn/ui primitives
│   │   └── proxy.ts                   # Clerk middleware protecting /dashboard routes
│   └── package.json                   # Next.js 16, React 19, Tailwind CSS v4, Clerk
├── docs/                              # Architecture & Business Requirements (BRD.md)
├── docker-compose.yml                 # Local Qdrant & PostgreSQL 17 services
└── .env.example                       # Environment variable template
```

---

## Current Status & Real-World Validation

### TCS Integrated Annual Report 2024-25 (336 Pages)
- **Extraction**: Processed 336 pages to Markdown (~1.16M characters) with a complete quality audit CSV.
- **Selective OCR Validation**: PDF Page 307 (Printed Page 305, Standalone Financial Statements Note 25) validated against rendered high-res image; all 10 financial ratios verified with OCR recovering glyph-corrupted values without overwriting native output.
- **Chunking**: Generated **532 chunks** strictly bounded by `max_chars=3200` (min: 9, max: 3,200). Complex layout tables (e.g., Pages 66-67 AGM notices) safely unpacked with zero size violations.
- **Dense Embeddings**: Generated **532 normalized 384-dimensional vectors** (100% finite, unit L2 norm, unique chunk IDs) stored compactly in `tcs_annual_report_2025_vectors.npz` (732 KB) and `tcs_annual_report_2025_chunks.json`.
- **Automated Test Suite**: 61 tests in `backend/tests/` covering health endpoints, PDF extraction, metadata offsets, quality checks, chunking edge cases, embedding validation, document processor locking/error handling, and authenticated document API routes.

---

## Getting Started

### Prerequisites
- Python 3.12+ and [`uv`](https://github.com/astral-sh/uv)
- Node.js 20+ and `npm`
- Docker & Docker Compose (for local Qdrant and PostgreSQL)
- Clerk application keys for authentication

### 1. Environment Configuration
Copy `.env.example` to `.env` (and configure `backend/.env` and `frontend/.env.local` as needed) with your PostgreSQL, Qdrant, and Clerk credentials (`POSTGRES_PASSWORD`, `DATABASE_URL`, `CLERK_ISSUER`, `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`).

### 2. Start Infrastructure Services
```bash
docker compose up -d
```

### 3. Setup & Run Backend
```bash
cd backend
uv sync
uv run pytest
uv run uvicorn app.main:app --reload
```

#### Ingestion & Vector Store CLI Scripts
- **Extract PDF & generate quality audit**:
  ```bash
  uv run python scripts/extract_pdf.py --pdf data/raw/tcs_annual_report_2025.pdf
  ```
- **Run end-to-end extraction, chunking & embedding**:
  ```bash
  uv run python scripts/embed_document.py --pdf data/raw/tcs_annual_report_2025.pdf
  ```
- **Initialize Qdrant collection & ingest embeddings**:
  ```bash
  uv run python -m app.vectorstore.collections
  uv run python scripts/ingest_qdrant.py
  ```

### 4. Setup & Run Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000` (or your configured port) to view the landing page, sign in via Clerk, and access `/dashboard`.
