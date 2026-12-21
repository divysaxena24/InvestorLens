# InvestorLens Backend

The FastAPI-powered backend API, document ingestion pipeline, vector store integration, and evidence-grounded RAG chat engine for InvestorLens.

---

## Ingestion & RAG Architecture

```text
Raw PDF (uploaded via /api/v1/documents/upload or CLI)
       │
       ▼
[ PDFExtractionPipeline ] ──► Native extraction (use_ocr=False) + Quality Checks
       │                       ├── Printed page vs PDF page offset resolution
       │                       └── Quality Flags (replacements, mojibake, spacing, tables)
       ▼
[ SemanticChunker ] ────────► Structure-Aware Chunking (max_chars=3200, overlap_chars=400)
       │                       ├── Table header repetition across multi-row splits
       │                       ├── Safe unpacking of complex layout tables
       │                       └── Zero page-boundary crossing
       ▼
[ EmbeddingGenerator ] ─────► all-MiniLM-L6-v2 (384-dimensional normalized vectors)
       │
       ▼
[ Persistence & Qdrant ] ───► Compressed NumPy (.npz) + JSON + Qdrant Upsert (UUIDv5)
       │
       ▼
[ RAG Chat Engine ] ────────► Scope Guard -> Qdrant Search -> Groq LLM -> Citation Check
```

---

## Directory Layout

```text
backend/
├── app/
│   ├── api/routes/
│   │   ├── documents.py       # /api/v1/documents (upload, list, get, delete)
│   │   ├── chat.py            # /api/v1/chat (conversations & grounded messages)
│   │   ├── comparison.py      # /api/v1/comparison (basis-segregated company comparison)
│   │   └── financial_kpis.py  # /api/v1/documents/{id}/kpis, /analysis & /analysis-runs
│   ├── core/
│   │   ├── authorization.py   # Document & conversation ownership checks
│   │   ├── config.py          # Pydantic settings (Clerk, Qdrant, Groq, Redis)
│   │   ├── deps.py            # Auth dependency & Clerk-to-DB user sync
│   │   ├── rate_limiter.py    # Redis Lua-scripted per-user route rate limiter
│   │   ├── redis.py           # Async Redis client & health check
│   │   └── security.py        # Clerk RS256 JWKS JWT verification
│   ├── db/
│   │   └── database.py        # SQLAlchemy engine, SessionLocal, get_db
│   ├── ingestion/
│   │   ├── artifacts.py       # Embedding validation & .npz / JSON persistence
│   │   ├── chunker.py         # Structure-aware semantic chunker
│   │   ├── company_extractor.py  # Deterministic company identity extractor
│   │   ├── compare.py         # Non-destructive native-vs-OCR diff checker
│   │   ├── embeddings.py      # Dense vector embedding generator
│   │   ├── extractor.py       # Native extraction & selective OCR coordinator
│   │   ├── kpi_extractor.py   # Deterministic financial KPI table/metric extractor
│   │   ├── metadata.py        # Spatial header/footer metadata extractor
│   │   ├── models.py          # PageExtraction, DocumentChunk, PageComparison
│   │   ├── quality.py         # Quality heuristic checker & anomaly detection
│   │   └── report.py          # Extraction quality CSV generator
│   ├── llm/
│   │   ├── citations.py       # [Sn] evidence formatting & citation verification
│   │   ├── groq_client.py     # Cached Groq client & completion helper
│   │   ├── prompts.py         # Financial analyst system & user prompt builders
│   │   ├── retrieval.py       # Query embedding & Qdrant evidence retrieval
│   │   └── scope.py           # Financial vs non-financial question classifier
│   ├── models/                # SQLAlchemy models (user, document, financial_kpi, analysis_run, conversation, message)
│   ├── schemas/               # Pydantic schemas (user, document, financial_kpi, analysis_run, conversation, message)
│   ├── services/
│   │   ├── analysis_history_service.py   # Persisted financial analysis run snapshots
│   │   ├── chat_service.py               # End-to-end financial Q&A orchestration
│   │   ├── comparison_service.py         # Basis-segregated multi-company comparison engine
│   │   ├── document_processor.py         # Thread-safe background ingestion worker
│   │   ├── file_storage.py               # PDF validation (25 MB limit, %PDF-) & UUID storage
│   │   ├── financial_analysis_service.py # Document-level KPI aggregation & analysis
│   │   └── financial_engine.py           # Deterministic ratios, YoY growth & anomaly engine
│   ├── vectorstore/
│   │   ├── client.py          # QdrantClient factory
│   │   ├── collections.py     # Qdrant collection setup (investorlens_chunks)
│   │   ├── ingestion.py       # Deterministic UUIDv5 point upserts
│   │   └── retrieval.py       # Ownership-filtered Qdrant vector search
│   └── main.py                # FastAPI app initialization, CORS, logging & routers
├── data/
│   ├── raw/                   # Source documents
│   └── processed/             # CLI extraction outputs, quality reports & embeddings
├── scripts/                   # Extraction, OCR, embedding, Qdrant & backfill scripts
├── storage/                   # Runtime uploaded PDFs & per-document processed artifacts
├── tests/                     # Pytest suite (25 test modules)
└── pyproject.toml             # Python 3.12 dependencies managed with uv
```

---

## Setup & Running

### 1. Environment Setup

```bash
uv sync
```

### 2. Run Test Suite

```bash
uv run pytest
```

### 3. Run API Server

```bash
uv run uvicorn app.main:app --reload --reload-exclude "storage/*"
```

### 4. Pipeline CLI Commands

- **Run Full Native Extraction & Quality Audit**:
  ```bash
  uv run python scripts/extract_pdf.py --pdf data/raw/tcs_annual_report_2025.pdf
  ```

- **Run Selective OCR & Verification on Page 307**:
  ```bash
  uv run python scripts/compare_extraction.py --pages 307
  ```

- **Run Complete End-to-End Ingestion & Embedding Pipeline**:
  ```bash
  uv run python scripts/embed_document.py --pdf data/raw/tcs_annual_report_2025.pdf
  ```

- **Initialize Qdrant Collection & Ingest Embeddings**:
  ```bash
  uv run python -m app.vectorstore.collections
  uv run python scripts/ingest_qdrant.py
  ```
