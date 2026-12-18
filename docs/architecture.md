# InvestorLens 2.0 Architecture

InvestorLens 2.0 is a full-stack financial document intelligence and Retrieval-Augmented Generation (RAG) platform built for large corporate filings (such as 300+ page integrated annual reports).

---

## High-Level System Overview

```text
Next.js 16 Frontend (Clerk Auth + Dashboard, Reports & AI Chat UI)
        │  Bearer JWT (Clerk RS256) + CORS
        ▼
FastAPI Backend (/api/v1/documents, /api/v1/chat, /api/v1/documents/*/kpis|analysis)
        ├── Auth & Ownership: Clerk JWKS verification (app/core/security.py, deps.py, authorization.py)
        ├── Relational DB: PostgreSQL 17 + SQLAlchemy 2 (users, documents, financial_kpis, analysis_runs, conversations, messages)
        ├── File Storage: Local UUID-keyed PDF uploads & processed artifacts (backend/storage/)
        ├── Vector Store: Qdrant (investorlens_chunks, 384-dim cosine similarity)
        ├── Financial Engine: Deterministic ratio, YoY growth & anomaly analysis (app/services/financial_engine.py)
        └── LLM Inference: Groq API (openai/gpt-oss-20b default)
```

---

## Document Ingestion & Indexing Pipeline

When a user uploads a PDF via `POST /api/v1/documents/upload`:

1. **Validation & Storage (`app/services/file_storage.py`)**: Enforces `.pdf` extension, `application/pdf` MIME type, `%PDF-` magic header, and a 25 MB size limit, saving the file under `storage/uploads/<uuid>.pdf`.
2. **Background Processing (`app/services/document_processor.py`)**: Acquires a per-document `RLock`, marks the database record `processing`, and executes:
   - **Stage 1 — PDF Extraction (`app/ingestion/extractor.py`)**: Runs `pymupdf4llm.to_markdown(..., use_ocr=False)` for fast, strictly native extraction, resolves printed page numbers & section headers (`metadata.py`), runs anomaly checks (`quality.py`), and writes `extracted.md` and `quality_report.csv`.
   - **Stage 2 — Semantic Chunking (`app/ingestion/chunker.py`)**: Splits pages into structure-aware `DocumentChunk` records (`max_chars=3200`, `overlap_chars=400`) without crossing PDF page boundaries, repeating Markdown table headers across splits.
   - **Stage 3 — Embedding Generation (`app/ingestion/embeddings.py`)**: Encodes chunk text with `sentence-transformers/all-MiniLM-L6-v2` into normalized 384-dimensional vectors.
   - **Stage 4 — Validation (`app/ingestion/artifacts.py`)**: Verifies vector count, 384-dim shape, finiteness, unit L2 norms, unique chunk IDs, and metadata integrity.
   - **Stage 5 — Artifact Persistence (`app/ingestion/artifacts.py`)**: Saves compressed `document_vectors.npz` and `document_chunks.json`.
   - **Stage 6 — Qdrant Ingestion (`app/vectorstore/ingestion.py`)**: Upserts deterministic UUIDv5 points into `investorlens_chunks` with `user_id`, `document_id`, and provenance metadata payloads.
   - **Stage 7 — Company Identity & Financial KPI Extraction (`app/ingestion/company_extractor.py`, `app/ingestion/kpi_extractor.py`)**: Deterministically extracts explicit company identity labels (and source PDF page) plus structured financial KPIs (revenue, expenses, operating profit, EBIT, PBT, PAT, EPS, assets, liabilities) into PostgreSQL (`financial_kpis`).
   - **Stage 8 — Status Commit**: Marks the document `processed` (or `failed` on exception).

---

## Deterministic Financial Engine & Analysis Runs

Exposed via `/api/v1/documents/{document_id}/kpis`, `/analysis`, and `/analysis-runs`:

- **Financial Engine (`app/services/financial_engine.py`, `financial_analysis_service.py`)**: Validates reporting basis, currency, unit, fiscal period, and `review_required` flags before computing standard financial ratios, year-over-year (YoY) growth, and anomaly detections.
- **Analysis History (`app/services/analysis_history_service.py`, `app/models/analysis_run.py`)**: Persists immutable snapshots of financial analysis runs for historical auditing and comparison.

---

## Evidence-Grounded Financial Chat (RAG)

When a user posts a question to `POST /api/v1/chat/conversations/{conversation_id}/messages`:

1. **Ownership & Readiness Check (`app/api/routes/chat.py`)**: Verifies the user owns the conversation and the linked document is in `processed` status.
2. **Scope Guard (`app/llm/scope.py`)**: Classifies the question (`financial`, `non_financial`, `ambiguous`) and rejects off-topic non-financial queries early.
3. **Ownership-Filtered Vector Retrieval (`app/llm/retrieval.py`, `app/vectorstore/retrieval.py`)**: Embeds the query with `all-MiniLM-L6-v2` and searches Qdrant with a strict `must` filter on `user_id` and `document_id`.
4. **Grounded Generation (`app/llm/prompts.py`, `app/llm/groq_client.py`)**: Sends retrieved `[S1]`, `[S2]`, ... evidence blocks to Groq with strict citation instructions.
5. **Citation Verification (`app/llm/citations.py`)**: Resolves cited `[Sn]` IDs against the retrieved `source_map`. If any citation is unresolvable or no valid citations are present, the service returns a safe insufficient-evidence response rather than hallucinated claims.
6. **Persistence**: Stores both the user message and assistant message (with JSONB `citations`) in PostgreSQL.

