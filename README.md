# RAG Platform

A production-grade Retrieval Augmented Generation (RAG) platform built as a Python microservices monorepo. Upload PDF documents, ask questions in plain English, and get answers grounded in your document content.

---

## What Is RAG?

RAG (Retrieval Augmented Generation) is a pattern that combines a search engine with a language model:

```
1. Ingest   — Parse PDFs, split into chunks, convert to vectors, store in Azure Search
2. Retrieve — When a question is asked, find the most relevant chunks from Azure
3. Generate — Feed those chunks to an LLM (Ollama) to produce a grounded answer
```

The LLM only answers from your documents — not from its training data. This prevents hallucination and keeps answers accurate to your content.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                        User                             │
└───────────────────────────┬─────────────────────────────┘
                            │  POST /chat
                            ▼
                ┌───────────────────────┐
                │      backend-api      │  :8000
                │  Receives question    │
                │  Calls retrieval svc  │
                │  Calls Ollama LLM     │
                │  Returns answer       │
                └───────────┬───────────┘
                            │  POST /search
                            ▼
                ┌───────────────────────┐
                │   retrieval-service   │  :8002
                │  Embeds query         │
                │  Searches Azure       │
                │  Redis cache          │
                │  Returns chunks       │
                └───────────┬───────────┘
                            │
               ┌────────────┴────────────┐
               ▼                         ▼
    ┌─────────────────┐       ┌─────────────────┐
    │  Azure Cognitive│       │  Redis Cache    │
    │  Search         │       │  (optional)     │
    └─────────────────┘       └─────────────────┘

                ┌───────────────────────┐
                │   ingestion-service   │  :8001
                │  Accepts PDF uploads  │
                │  Parses + chunks      │
                │  Embeds chunks        │
                │  Uploads to Azure     │
                └───────────────────────┘
```

---

## Services

| Service | Port | Job |
|---------|------|-----|
| `backend-api` | 8000 | User-facing API — receives questions, calls retrieval, calls Ollama, returns answers |
| `ingestion-service` | 8001 | Document intake — parses PDFs, chunks, embeds, uploads to Azure Search |
| `retrieval-service` | 8002 | Search engine — embeds queries, searches Azure, caches results in Redis |

### Shared Packages

| Package | Job |
|---------|-----|
| `shared-contracts` | Pydantic v2 DTOs and abstract interfaces shared across all services |
| `shared-utils` | JSON structured logging, correlation ID, base settings class |

---

## Project Structure

```
rag-platform/
├── packages/
│   ├── shared-contracts/       # DocumentChunk, SearchResult, ChatRequest, ABCs
│   └── shared-utils/           # JSON logger, correlation IDs, BaseServiceSettings
├── services/
│   ├── backend-api/            # FastAPI — POST /chat
│   ├── ingestion-service/      # FastAPI — POST /ingest/file
│   └── retrieval-service/      # FastAPI — POST /search
├── infrastructure/
│   └── docker/                 # Dockerfiles for all 3 services
├── docs/                       # Knowledge base docs for each service
├── docker-compose.yml
├── Makefile
├── pyproject.toml              # Root ruff + mypy config
└── .env.example
```

---

## Prerequisites

- Python 3.11+
- Docker + Docker Compose (for running via containers)
- [Ollama](https://ollama.ai) running locally with a model pulled
- Azure Cognitive Search instance with an index

### Pull Ollama model

```bash
ollama pull mistral
```

---

## Quick Start

### 1. Clone and set up environment

```bash
git clone <repo-url>
cd rag-platform
cp .env.example .env
```

Edit `.env` and fill in your Azure credentials:

```bash
AZURE_SEARCH_ENDPOINT=https://your-search.search.windows.net
AZURE_SEARCH_KEY=your-api-key
AZURE_SEARCH_INDEX=rag-index
```

### 2. Run with Docker Compose

```bash
make build   # build all service images
make dev     # start all services + Redis
```

### 3. Verify all services are up

```bash
curl http://localhost:8000/health      # backend-api
curl http://localhost:8001/ingest/health   # ingestion-service
curl http://localhost:8002/health      # retrieval-service
```

All should return `{"status": "ok"}`.

### 4. Upload a document

```bash
curl -X POST http://localhost:8001/ingest/file \
  -F "file=@/path/to/your/document.pdf"
```

Response:
```json
{
  "job_id": "abc-123",
  "status": "completed",
  "chunks_indexed": 42,
  "filename": "document.pdf"
}
```

### 5. Ask a question

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the main topic of the document?"}'
```

Response:
```json
{
  "answer": "The document covers...",
  "chunks_used": ["chunk 1 text...", "chunk 2 text..."]
}
```

---

## Running Locally Without Docker

### Install all packages

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
make install
```

### Run each service individually

```bash
# Terminal 1 — ingestion-service
cd services/ingestion-service
python -m ingestion.main

# Terminal 2 — retrieval-service
cd services/retrieval-service
python -m retrieval.main

# Terminal 3 — backend-api
cd services/backend-api
python -m backend.main
```

---

## Running Tests

```bash
make test        # all tests except e2e
make test-unit   # unit tests only (no integration)
```

Run tests for a specific service:

```bash
pytest services/ingestion-service/ -v
pytest services/retrieval-service/ -v
pytest services/backend-api/ -v
pytest packages/ -v
```

---

## Makefile Commands

| Command | What it does |
|---------|-------------|
| `make install` | Install all packages in editable mode |
| `make test` | Run all tests (excluding e2e) |
| `make test-unit` | Run unit tests only |
| `make lint` | Run ruff + mypy |
| `make build` | Build Docker images |
| `make dev` | Start all services via Docker Compose |
| `make down` | Stop and remove all containers |

---

## Configuration

All configuration is via environment variables (or `.env` file). See `.env.example` for the full list.

| Variable | Service | Default | Description |
|----------|---------|---------|-------------|
| `AZURE_SEARCH_ENDPOINT` | ingestion, retrieval | required | Azure Cognitive Search endpoint |
| `AZURE_SEARCH_KEY` | ingestion, retrieval | required | Azure Search API key |
| `AZURE_SEARCH_INDEX` | ingestion, retrieval | `rag-index` | Azure Search index name |
| `EMBEDDING_MODEL` | ingestion, retrieval | `all-MiniLM-L6-v2` | sentence-transformers model name |
| `CHUNK_SIZE` | ingestion | `500` | Characters per chunk |
| `OVERLAP` | ingestion | `100` | Overlap characters between chunks |
| `REDIS_URL` | retrieval | none | Redis URL — cache disabled if not set |
| `OLLAMA_HOST` | backend-api | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | backend-api | `mistral` | Ollama model to use |
| `LOG_LEVEL` | all | `INFO` | Logging level |

---

## Key Design Decisions

**Why three separate services?**
Single responsibility — each service can be scaled, deployed, and updated independently. The retrieval-service can be scaled horizontally without touching ingestion or the chat API.

**Why sentence-transformers instead of OpenAI embeddings?**
Free, runs locally, no API cost during development. The same model (`all-MiniLM-L6-v2`) is used in both ingestion and retrieval — they must match or Azure search returns empty results.

**Why Ollama instead of ChatGPT/Claude API?**
Free, runs locally, no API cost. In production you can swap `OllamaLLMProvider` for an OpenAI or Anthropic provider — the `LLMProvider` interface is the only thing `ChatService` depends on.

**Why Redis is optional?**
`NoOpCache` is the default — the service works perfectly without Redis. Redis is an optional performance layer. When enabled, repeated identical queries skip the embedding and Azure Search calls entirely.

**Why the same embedding model must be used everywhere?**
Vectors produced by different models live in different mathematical spaces — they cannot be compared. If you switch models, you must re-ingest all documents to regenerate compatible vectors.

---

## API Reference

### backend-api (:8000)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/chat` | Ask a question — returns answer + chunks used |
| `GET` | `/health` | Liveness check |
| `GET` | `/ready` | Readiness check |

**POST /chat**
```json
// Request
{"question": "What is a stock market?"}

// Response
{"answer": "A stock market is...", "chunks_used": ["..."]}
```

### ingestion-service (:8001)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/ingest/file` | Upload a PDF for ingestion |
| `GET` | `/ingest/health` | Liveness check |

**POST /ingest/file**
```bash
curl -X POST http://localhost:8001/ingest/file -F "file=@document.pdf"

# Response
{"job_id": "...", "status": "completed", "chunks_indexed": 42, "filename": "document.pdf"}
```

### retrieval-service (:8002)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/search` | Search for relevant chunks |
| `GET` | `/health` | Liveness check |

**POST /search**
```json
// Request
{"query": "What is a stock?", "top_k": 10}

// Response
{"results": [{"content": "...", "score": 0.95, "page": 1, "document_id": "..."}]}
```

---

## Documentation

Detailed knowledge bases for each service are in `docs/`:

| File | Contents |
|------|----------|
| `docs/project-knowledge-base.md` | Project overview, setup, tooling (pyproject.toml, Makefile, setuptools) |
| `docs/ingestion-service-knowledge-base.md` | PDF parsing pipeline, chunking, embedding, all bugs fixed |
| `docs/retrieval-service-knowledge-base.md` | Vector search, Redis caching, deduplication, hybrid search |
| `docs/backend-api-knowledge-base.md` | RAG pattern, ChatService, Ollama, query splitting, Dependency Injection |

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Web framework | FastAPI 0.115 + Starlette |
| Data validation | Pydantic v2 |
| Settings | pydantic-settings |
| Embeddings | sentence-transformers 3.x (`all-MiniLM-L6-v2`) |
| Vector search | Azure Cognitive Search 11.x |
| LLM | Ollama (Mistral) |
| Cache | Redis 7 |
| HTTP client | httpx |
| Testing | pytest 8, pytest-asyncio, fakeredis, respx |
| Linting | ruff |
| Type checking | mypy |
| Containers | Docker Compose 3.9 |
| Python | 3.11 |
