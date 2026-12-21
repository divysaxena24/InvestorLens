# InvestorLens 2.0

> Enterprise-grade AI-powered financial intelligence & annual report analysis engine.

InvestorLens 2.0 transforms long, complex corporate financial documents (e.g., 300+ page integrated annual reports) into structured, verifiable financial intelligence using deterministic extraction quality checks, structure-aware semantic chunking, dense vector embeddings, deterministic financial ratio/comparison engines, and citation-verified Retrieval-Augmented Generation (RAG).

---

## System Architecture

```mermaid
flowchart TD
    User["Analyst / Browser"] -->|"HTTPS + Clerk Session"| NextJS["Next.js 16 App Router (TypeScript + Tailwind v4 + Recharts)"]
    NextJS -->|"Middleware Auth (src/proxy.ts)"| Clerk["Clerk Auth & JWKS"]
    NextJS -->|"Bearer JWT + REST API"| FastAPI["FastAPI Backend (/api/v1)"]

    subgraph Core["Backend Core & Security"]
        FastAPI --> Auth["RS256 JWKS Verify & User Sync"]
        FastAPI --> RateLimit["Redis Lua Rate Limiter"]
        RateLimit <--> Redis[("Redis")]
    end

    subgraph Ingestion["Async Document Ingestion Worker"]
        FastAPI -->|"BackgroundTasks + RLock"| Extractor["PDFExtractionPipeline (pymupdf4llm use_ocr=False + RapidOCR)"]
        Extractor --> Chunker["SemanticChunker (max 3200 chars)"]
        Chunker --> Embedder["EmbeddingGenerator (all-MiniLM-L6-v2, 384d)"]
        Extractor --> IdentityKPI["Company & KPI Extractors"]
    end

    subgraph Intelligence["Financial & RAG Services"]
        FinEngine["Deterministic Financial Engine & Comparison"]
        RAG["Scope Guard + Qdrant Retrieval + Groq LLM + Citation Verifier"]
    end

    Auth --> Postgres[("PostgreSQL 17 (Users, Docs, KPIs, Runs, Chats)")]
    IdentityKPI --> Postgres
    Embedder --> Qdrant[("Qdrant Vector DB (investorlens_chunks)")]
    Embedder --> Storage[("Local Storage (PDFs, .npz, .json, .md)")]
    FinEngine <--> Postgres
    RAG <--> Qdrant
    RAG <--> Groq["Groq LLM API (openai/gpt-oss-20b)"]
```

---

## User Flow

```mermaid
flowchart LR
    A["Landing Page (/)"] -->|"Sign In / Sign Up (Clerk)"| B["Dashboard Overview (/dashboard)"]
    B -->|"Upload PDF (<= 25 MB)"| C["Reports (/dashboard/reports)"]
    C -->|"POST /documents/upload"| D["Background Processing"]
    D -->|"Status: processed"| E["Explore & Analyze"]
    E --> F["Overview: KPIs, Ratios & Anomalies"]
    E --> G["Companies (/dashboard/companies): Basis-Segregated Comparison & Charts"]
    E --> H["Chat (/dashboard/chat): Evidence-Grounded Q&A + Collapsible Sources"]
```

---

## End-to-End Workflow

1. **Authentication & Rate Limiting**
   - Clerk handles sign-in/sign-up on the frontend (`src/proxy.ts` protects `/dashboard/*`).
   - Every `/api/v1/*` request verifies the Clerk RS256 Bearer JWT against Clerk's JWKS endpoint, syncs the user in PostgreSQL, enforces per-user resource ownership, and applies Redis Lua-scripted rate limiting (`app/core/rate_limiter.py`).
2. **PDF Upload & Asynchronous Ingestion**
   - `POST /api/v1/documents/upload` validates `.pdf` extension, `application/pdf` MIME type, `%PDF-` magic bytes, and the 25 MB size cap, storing a UUID-keyed file and queuing `process_document` under a per-document `RLock`.
   - The background worker extracts pages natively (`pymupdf4llm`, `use_ocr=False`), resolves printed page numbers & section headers, runs per-page quality checks, chunks content (`max_chars=3200`), generates & validates 384-dim `all-MiniLM-L6-v2` embeddings, persists `.npz`/`.json` artifacts, upserts deterministic UUIDv5 points to Qdrant, extracts company identity & structured P&L/Balance Sheet KPIs into PostgreSQL, and marks the document `processed`.
3. **Deterministic Financial Analysis & Basis-Segregated Comparison**
   - `GET /api/v1/documents/{id}/analysis` and `POST /api/v1/documents/{id}/analysis-runs` compute and snapshot standard financial ratios, YoY growth, and anomaly warnings while rejecting unverified (`review_required`) or incompatible inputs.
   - `POST /api/v1/comparison` and `/dashboard/companies` compare 2–4 processed reports across **Consolidated** and **Standalone** bases without ever mixing reporting bases, currencies, or units, rendering Recharts bar and YoY growth charts alongside full PDF/printed-page provenance.
4. **Evidence-Grounded RAG Chat**
   - `POST /api/v1/chat/conversations/{id}/messages` screens questions via the conservative scope guard (`app/llm/scope.py`), runs ownership-filtered Qdrant vector search, prompts Groq (`openai/gpt-oss-20b`), and verifies every `[Sn]` citation against retrieved sources before persisting the response and JSONB citations.

---

## Key Features

- **Validated PDF Ingestion**: High-fidelity native PDF extraction via `pymupdf4llm` (`use_ocr=False` in native mode to prevent unexpected OCR fallbacks) combined with selective OCR using `rapidocr-onnxruntime` for corrupted glyphs and font CMaps.
- **Extraction Quality Assurance**: Automated per-page anomaly detection flagging Unicode replacement characters, mojibake encoding issues, suspicious Greek-substituted digits, broken kerning/word spacing, and malformed tables.
- **Accurate Metadata Preservation**: Header/footer spatial bounding-box inspection mapping PDF pages to true printed report page numbers (resolving multi-page offsets) and document sections without hallucination.
- **Structure-Aware Semantic Chunking**: Strictly enforced chunk limits (`max_chars=3200`, `overlap_chars=400`) that repeat table headers/separators across splits, safely unpack complex layout-derived tables, prevent mid-word splits, and preserve full page provenance across every chunk.
- **Dense Vector Embedding & Validation**: Normalized 384-dimensional dense vectors generated via `sentence-transformers/all-MiniLM-L6-v2` with automated checks for count, dimensionality, finiteness, unit L2 norms, unique chunk IDs, and metadata preservation, persisted as compressed NumPy (`.npz`) and JSON artifacts.
- **Qdrant Vector Store & Ownership-Filtered Retrieval**: Dedicated `investorlens_chunks` collection (384-dim cosine similarity) with deterministic UUIDv5 point IDs, full page/quality metadata payloads, and `user_id`/`document_id`-scoped vector search.
- **Evidence-Grounded Financial Chat (RAG)**: Scope-guarded financial Q&A (`app/llm/` + `chat_service.py`) powered by Groq (`openai/gpt-oss-20b`), formatting retrieved chunks as `[Sn]` sources and verifying every citation before returning or persisting answers.
- **Deterministic Company Identity & KPI Extraction**: Extracts explicit company identity labels (`company_extractor.py`) and structured financial KPIs (`kpi_extractor.py`) with fiscal period, reporting basis, currency, unit, and source page provenance.
- **Deterministic Financial Analysis Engine & History**: Computes standard financial ratios, year-over-year (YoY) growth, and anomaly flags (`financial_engine.py`) with persisted `analysis_runs` snapshots (`analysis_history_service.py`).
- **Basis-Segregated Company Comparison**: Compares 2–4 processed reports via `POST /api/v1/comparison` and `/dashboard/companies` with Consolidated vs. Standalone segregation, fiscal-year filtering, Recharts bar/YoY growth charts, and full calculation provenance.
- **Authenticated APIs & Redis Rate Limiting**: FastAPI `/api/v1/documents`, `/api/v1/comparison`, `/api/v1/documents/{id}/kpis|analysis|analysis-runs`, and `/api/v1/chat` endpoints protected by Clerk RS256 JWT verification, per-user ownership checks, and Redis Lua-scripted rate limiting.
- **PostgreSQL Persistence**: SQLAlchemy 2.x data models for `users`, `documents`, `financial_kpis`, `analysis_runs`, `conversations`, and `messages` (including JSONB citation storage).
- **Next.js 16 Workspace & Clerk Auth**: High-signal Linear/Stripe-inspired dashboard with `tabular-nums` financial tables, `/dashboard`, `/dashboard/reports`, `/dashboard/companies`, and `/dashboard/chat` (collapsible `[Sn]` source chips and Markdown formatting).

---

## Architecture & Technology Stack

| Component | Technology | Status / Description |
| :--- | :--- | :--- |
| **Backend API** | Python 3.12, FastAPI, Uvicorn | Async REST API with CORS, `/documents`, `/kpis`, `/analysis`, `/comparison` & `/chat` |
| **Authentication & Security** | Clerk (`@clerk/nextjs`, `PyJWT[crypto]`), Redis | Frontend auth middleware, JWKS JWT verification, ownership checks & Lua rate limiting |
| **PDF Extraction & OCR** | PyMuPDF (`pymupdf4llm`), RapidOCR ONNX | Native Markdown extraction (`use_ocr=False`) & targeted fallback OCR |
| **Chunking & Embeddings** | Custom `SemanticChunker`, `sentence-transformers` | Structure-aware chunking & `all-MiniLM-L6-v2` (384-dim) vectors |
| **Financial & Comparison Engine** | `company_extractor`, `kpi_extractor`, `financial_engine`, `comparison_service` | Deterministic identity, P&L/Balance Sheet KPIs, ratios, YoY growth & basis-segregated comparison |
| **Vector Storage** | Qdrant (`qdrant-client`) | `investorlens_chunks` cosine collection, UUIDv5 upserts & filtered search |
| **LLM Reasoning & RAG** | Groq SDK (`openai/gpt-oss-20b`), Custom Citation Verifier | Scope guard, `[Sn]` evidence retrieval & citation verification |
| **Relational Storage** | PostgreSQL 17, SQLAlchemy 2, Psycopg 3 | Users, documents, financial KPIs, analysis runs, conversations & messages |
| **Frontend** | Next.js 16.4, React 19, TypeScript, Tailwind CSS v4, Recharts, shadcn/ui | Landing page, auth routes, overview, reports upload, company comparison & RAG chat UI |
| **Infrastructure** | Docker Compose | Local `qdrant/qdrant` and `postgres:17-alpine` services |
| **Financial & Hybrid Modules** | `analyst/`, `financial/`, `retrieval/` | Planned / in-progress extension scaffolds |

---

## Project Structure

```text
InvestorLens/
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   │   ├── chat.py                # Authenticated conversation & financial chat routes
│   │   │   ├── comparison.py          # Authenticated multi-company comparison route
│   │   │   ├── documents.py           # Authenticated document upload, list, get, delete routes
│   │   │   └── financial_kpis.py      # Document KPIs, financial analysis & analysis-runs routes
│   │   ├── core/
│   │   │   ├── authorization.py       # Document & conversation ownership access control
│   │   │   ├── config.py              # Pydantic settings (Clerk, Qdrant, Groq, Redis)
│   │   │   ├── deps.py                # FastAPI auth dependency & Clerk-to-DB user sync
│   │   │   ├── rate_limiter.py        # Redis Lua-scripted per-user route rate limiter
│   │   │   ├── redis.py               # Async Redis client & lifecycle health checks
│   │   │   └── security.py            # Clerk RS256 JWKS JWT verification
│   │   ├── db/
│   │   │   └── database.py            # SQLAlchemy engine, SessionLocal, get_db dependency
│   │   ├── ingestion/
│   │   │   ├── artifacts.py           # Embedding validation & .npz / JSON persistence
│   │   │   ├── chunker.py             # Structure-aware semantic chunker
│   │   │   ├── company_extractor.py   # Deterministic company identity extractor
│   │   │   ├── compare.py             # Native vs OCR diff & discrepancy checker
│   │   │   ├── embeddings.py          # Dense vector embedding generator
│   │   │   ├── extractor.py           # End-to-end PDF extraction pipeline
│   │   │   ├── kpi_extractor.py       # Deterministic financial KPI extractor
│   │   │   ├── metadata.py            # Header/footer metadata & page offset extractor
│   │   │   ├── models.py              # Ingestion dataclasses (PageExtraction, DocumentChunk, etc.)
│   │   │   ├── quality.py             # Extraction quality heuristics & anomaly flags
│   │   │   └── report.py              # Quality audit CSV report generator
│   │   ├── llm/
│   │   │   ├── citations.py           # Evidence formatting & [Sn] citation verification
│   │   │   ├── groq_client.py         # Cached Groq client & completion helper
│   │   │   ├── prompts.py             # Financial analyst system & user prompt builders
│   │   │   ├── retrieval.py           # Query embedding & Qdrant evidence retrieval
│   │   │   └── scope.py               # Financial vs non-financial scope classifier
│   │   ├── models/                    # SQLAlchemy models (user, document, financial_kpi, analysis_run, conversation, message)
│   │   ├── schemas/                   # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── analysis_history_service.py   # Persisted financial analysis run snapshots
│   │   │   ├── chat_service.py               # End-to-end evidence-grounded Q&A orchestration
│   │   │   ├── comparison_service.py         # Basis-segregated multi-company comparison engine
│   │   │   ├── document_processor.py         # Background extraction, chunking, embedding, KPI & Qdrant worker
│   │   │   ├── file_storage.py               # PDF validation (25 MB limit, %PDF- header) & UUID storage
│   │   │   ├── financial_analysis_service.py # Document-level KPI aggregation & analysis
│   │   │   └── financial_engine.py           # Deterministic ratios, YoY growth & anomaly engine
│   │   ├── vectorstore/
│   │   │   ├── client.py              # QdrantClient factory
│   │   │   ├── collections.py         # Qdrant collection setup (investorlens_chunks)
│   │   │   ├── ingestion.py           # Deterministic UUIDv5 point upserts
│   │   │   └── retrieval.py           # Ownership-filtered vector search & point deletion
│   │   ├── analyst/                   # AI analyst module (scaffold)
│   │   ├── financial/                 # Financial metrics module (scaffold)
│   │   ├── retrieval/                 # Hybrid retrieval module (scaffold)
│   │   └── main.py                    # FastAPI app initialization, logging & health endpoints
│   ├── data/
│   │   ├── raw/                       # Raw annual reports (e.g., TCS Annual Report 2024-25)
│   │   └── processed/                 # Extracted Markdown, CSV audits & compressed embeddings
│   ├── scripts/                       # Extraction, OCR, embedding, Qdrant & diagnostic scripts
│   ├── storage/                       # Runtime uploaded PDFs & per-document processed artifacts
│   ├── tests/                         # Pytest suite (25 test modules)
│   └── pyproject.toml                 # Backend dependencies managed with uv
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── dashboard/
│   │   │   │   ├── page.tsx           # Protected financial research workspace overview
│   │   │   │   ├── companies/page.tsx # Basis-segregated company comparison & Recharts UI
│   │   │   │   ├── reports/page.tsx   # PDF upload & report management page
│   │   │   │   └── chat/page.tsx      # RAG chat UI with collapsible source citation chips
│   │   │   ├── sign-in/[[...sign-in]]/
│   │   │   ├── sign-up/[[...sign-up]]/
│   │   │   ├── layout.tsx             # Root layout with ClerkProvider & typography
│   │   │   └── page.tsx               # Landing page with conditional auth controls
│   │   ├── components/
│   │   │   ├── dashboard/             # Sidebar, header, metric cards, reports, insights & comparison charts
│   │   │   └── ui/                    # Reusable shadcn/ui primitives
│   │   ├── lib/                       # API clients (api.ts, chat-api.ts, comparison-api.ts, dashboard-api.ts)
│   │   └── proxy.ts                   # Clerk middleware protecting /dashboard routes
│   └── package.json                   # Next.js 16, React 19, Tailwind CSS v4, Clerk
├── docs/
│   ├── architecture.md                # System, ingestion & RAG architecture documentation
│   └── BRD.md                         # Business Requirements Document
├── docker-compose.yml                 # Local Qdrant & PostgreSQL 17 services
└── .env.example                       # Environment variable template
```

---

## API Endpoints

All `/api/v1/*` endpoints require a Clerk `Bearer` JWT, enforce per-user resource ownership, and support Redis-backed per-user route rate limiting.

- **Health & Status**
  - `GET /` — API metadata & running status
  - `GET /health` — Service health check
- **Documents (`/api/v1/documents`)**
  - `POST /api/v1/documents/upload` — Upload a PDF (<= 25 MB, `%PDF-` validated) and trigger background ingestion + Qdrant indexing
  - `GET /api/v1/documents` — List documents owned by the authenticated user
  - `GET /api/v1/documents/{document_id}` — Retrieve metadata & processing status for an owned document
  - `DELETE /api/v1/documents/{document_id}` — Delete document record, uploaded PDF, and processed artifacts
- **Company Comparison (`/api/v1/comparison`)**
  - `POST /api/v1/comparison` — Compare 2–4 owned, `processed` reports by metric, fiscal year, and reporting basis (Consolidated vs. Standalone) with calculation provenance
- **Financial KPIs & Analysis (`/api/v1/documents/{document_id}`)**
  - `GET /api/v1/documents/{document_id}/kpis` — Retrieve extracted structured financial KPIs for a processed document
  - `GET /api/v1/documents/{document_id}/analysis` — Compute deterministic financial ratios, YoY growth, and anomaly detections
  - `POST /api/v1/documents/{document_id}/analysis-runs` — Persist a snapshot of the financial analysis run
  - `GET /api/v1/documents/{document_id}/analysis-runs` — List saved analysis run summaries
  - `GET /api/v1/documents/{document_id}/analysis-runs/{run_id}` — Retrieve a specific saved analysis run detail
- **Financial Chat (`/api/v1/chat`)**
  - `POST /api/v1/chat/conversations` — Create a conversation for an owned, `processed` document
  - `GET /api/v1/chat/conversations` — List conversations owned by the authenticated user
  - `POST /api/v1/chat/conversations/{conversation_id}/messages` — Submit a question and receive a citation-verified answer
  - `GET /api/v1/chat/conversations/{conversation_id}/messages` — Retrieve message history with persisted citations

---

## Current Status & Real-World Validation

### TCS Integrated Annual Report 2024-25 (336 Pages)
- **Extraction**: Processed 336 pages to Markdown (~1.16M characters) with a complete quality audit CSV.
- **Selective OCR Validation**: PDF Page 307 (Printed Page 305, Standalone Financial Statements Note 25) validated against rendered high-res image; all 10 financial ratios verified with OCR recovering glyph-corrupted values without overwriting native output.
- **Chunking**: Generated **532 chunks** strictly bounded by `max_chars=3200` (min: 9, max: 3,200). Complex layout tables (e.g., Pages 66-67 AGM notices) safely unpacked with zero size violations.
- **Dense Embeddings**: Generated **532 normalized 384-dimensional vectors** (100% finite, unit L2 norm, unique chunk IDs) stored compactly in `tcs_annual_report_2025_vectors.npz` (732 KB) and `tcs_annual_report_2025_chunks.json`.
- **Automated Test Suite**: 25 test modules in `backend/tests/` covering health endpoints, PDF extraction, metadata offsets, quality checks, chunking edge cases, embedding validation, company identity & KPI extraction, deterministic financial engine & analysis history, company comparison, document processor locking/error handling, Qdrant ingestion/retrieval, LLM scope/citation verification, RAG evaluation, Redis rate limiting, and authenticated document, KPI, comparison & chat API routes.

---

## Getting Started

### Prerequisites
- Python 3.12+ and [`uv`](https://github.com/astral-sh/uv)
- Node.js 20+ and `npm`
- Docker & Docker Compose (for local Qdrant and PostgreSQL)
- Clerk application keys and Groq API key

### 1. Environment Configuration
Copy `.env.example` to `.env` (and configure `backend/.env` and `frontend/.env.local` as needed) with your PostgreSQL, Qdrant, Redis, Groq, and Clerk credentials (`POSTGRES_PASSWORD`, `DATABASE_URL`, `QDRANT_URL`, `REDIS_URL`, `GROQ_API_KEY`, `CLERK_ISSUER`, `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`, `CLERK_SECRET_KEY`).

### 2. Start Infrastructure Services
```bash
docker compose up -d
```

### 3. Setup & Run Backend
```bash
cd backend
uv sync
uv run pytest
uv run uvicorn app.main:app --reload --reload-exclude "storage/*"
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
