# RAG Platform — Project Knowledge Base

All questions asked during the build of this project, with full answers preserved for reference.

---

## Table of Contents

1. [What did we build and how to run all services](#1-what-did-we-build-and-how-to-run-all-services)
2. [Folder structure and file responsibilities](#2-folder-structure-and-file-responsibilities)
3. [What is the Makefile and how to use it](#3-what-is-the-makefile-and-how-to-use-it)
4. [What is pyproject.toml and how to use it](#4-what-is-pyprojecttoml-and-how-to-use-it)
5. [How is pyproject.toml generated — Poetry vs setuptools](#5-how-is-pyprojecttoml-generated--poetry-vs-setuptools)
6. [What tool was used in this project](#6-what-tool-was-used-in-this-project)
7. [What is setuptools and how is it different from Poetry](#7-what-is-setuptools-and-how-is-it-different-from-poetry)
8. [How to set up setuptools and Poetry side by side](#8-how-to-set-up-setuptools-and-poetry-side-by-side)
9. [requirements.txt vs pyproject.toml — what is the difference](#9-requirementstxt-vs-pyprojecttoml--what-is-the-difference)
10. [Primary difference — pip install -r vs pip install -e](#10-primary-difference--pip-install--r-vs-pip-install--e)

---

## 1. What did we build and how to run all services

### What Was Built

A production-grade RAG microservices platform at `rag-platform/` — a complete refactor of the original POC into 3 independent services.

### Architecture

```
rag-platform/
├── packages/
│   ├── shared-contracts/   # Pydantic v2 DTOs + abstract interfaces
│   └── shared-utils/       # JSON logger, correlation IDs, BaseServiceSettings
├── services/
│   ├── ingestion-service/  # Parses PDFs → chunks → embeds → uploads to Azure Search
│   ├── retrieval-service/  # Embeds query → hybrid search Azure → Redis cache → dedup
│   └── backend-api/        # Takes user question → calls retrieval → calls Ollama LLM → answer
└── infrastructure/docker/  # Dockerfiles for all 3
```

### Request Flow

```
User → POST /chat (backend-api:8000)
          → POST /search (retrieval-service:8002)
               → Azure Cognitive Search (hybrid BM25 + vector)
               → Redis cache (optional)
          → Ollama LLM (local, mistral)
          ← answer
```

### Running with Docker Compose

```bash
cd /Users/kancharakuntlavineethreddy/Developer/Project/rag-platform

# Step 1: copy env and fill in Azure credentials
cp .env.example .env

# Step 2: start everything
make dev

# Step 3: verify all services are healthy
curl http://localhost:8000/health        # backend-api
curl http://localhost:8001/ingest/health # ingestion-service
curl http://localhost:8002/health        # retrieval-service

# Step 4: ingest a PDF
curl -X POST http://localhost:8001/ingest/file \
  -F "file=@/path/to/your.pdf"

# Step 5: ask a question
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "What is a stock market?"}'

# Stop everything
make down
```

### Running Without Docker (tests only)

```bash
source .venv/bin/activate

PYTHONPATH=services/backend-api/src python -m pytest services/backend-api/tests/ -v
PYTHONPATH=services/ingestion-service/src python -m pytest services/ingestion-service/tests/unit/ -v
PYTHONPATH=services/retrieval-service/src python -m pytest services/retrieval-service/tests/ -v
```

### Key Improvements Over Original POC

| Before | After |
|---|---|
| 3 duplicate LLM+retrieval pipelines | Single `ChatService` wired once |
| Pickle file cache (`chunks.pkl`) | Redis with TTL + `NoOpCache` fallback |
| Global mutable state in embedder | Model loaded in `__init__`, no globals |
| Zero tests | 54 tests across all packages |
| No structured logging | JSON logs with correlation IDs on every request |
| No interfaces — can't swap providers | Abstract ABCs for VectorStore, Embedder, LLM |

---

## 2. Folder structure and file responsibilities

### Top Level

```
rag-platform/
├── packages/              ← Shared libraries used by all 3 services
├── services/              ← The 3 independent microservices
├── infrastructure/docker/ ← Build instructions for containers
├── docker-compose.yml     ← Runs everything together locally
├── Makefile               ← Shortcut commands
└── pyproject.toml         ← Root linting/type-checking config
```

---

### `packages/shared-contracts/`

**Responsibility:** Single source of truth for every data shape passed between services.

```
src/shared_contracts/
├── __init__.py       ← Re-exports everything for clean imports
├── documents.py      ← ProcessingStage enum, DocumentChunk, IngestionJob
├── search.py         ← SearchQuery, SearchResult
├── chat.py           ← ChatRequest, ChatResponse
└── interfaces.py     ← VectorStoreProvider, EmbedderProvider, LLMProvider ABCs
```

**`documents.py`**
- `ProcessingStage` — enum tracking where a document is in the pipeline: UPLOADED → PARSING → CHUNKING → EMBEDDING → INDEXING → COMPLETED / FAILED
- `DocumentChunk` — one piece of a parsed PDF. Has auto UUID id, content text, page number, document_id (which PDF), and embedding (384 floats)
- `IngestionJob` — tracks the status of a single upload. Has filename, current stage, error message, chunks_count

**`search.py`**
- `SearchQuery` — query string + top_k (how many results to return) + use_cache flag
- `SearchResult` — one result from Azure Search. Has chunk_id, content, score (0-1 relevance), document_id, page number

**`chat.py`**
- `ChatRequest` — just a question string (1–2000 chars)
- `ChatResponse` — answer string + chunks_used (the text passages the LLM used)

**`interfaces.py`**
- `VectorStoreProvider` ABC — any vector store must implement `upload(chunks)` and `search(query, embedding, top_k)`
- `EmbedderProvider` ABC — any embedder must implement `embed_texts(texts)` and `embed_query(text)`
- `LLMProvider` ABC — any LLM must implement `complete(system_prompt, user_prompt)`
- These let you swap Azure → FAISS or Ollama → OpenAI without changing any service code

---

### `packages/shared-utils/`

**Responsibility:** Operational infrastructure every service needs — logging and settings.

```
src/shared_utils/
├── __init__.py   ← Re-exports logging functions + BaseServiceSettings
├── logging.py    ← JSON structured logging + correlation ID tracking
└── config.py     ← BaseServiceSettings (reads from env vars / .env file)
```

**`logging.py`**
- `configure_logging(level, stream)` — sets up handler that writes every log line as JSON: `{"timestamp": "...", "level": "INFO", "message": "...", "correlation_id": "..."}`
- `get_logger(name)` — returns a standard Python logger
- `set_correlation_id(value)` — stores a request ID in a ContextVar (async-safe — each request has its own copy)
- `get_correlation_id()` — reads it back for inclusion in logs

**`config.py`**
- `BaseServiceSettings` — Pydantic Settings base class. All 3 services inherit from this and get: `service_name`, `environment` (must be local/dev/staging/production), `log_level` (default INFO)

---

### `services/backend-api/` — Port 8000

**Responsibility:** The only service the user talks to. Takes a question, gets relevant passages from retrieval-service, sends them to Ollama LLM, returns the answer.

```
src/backend/
├── main.py                      ← FastAPI app factory, wires all middleware and routers
├── config.py                    ← BackendSettings (RETRIEVAL_SERVICE_URL, OLLAMA_HOST, OLLAMA_MODEL)
├── middleware/
│   └── correlation.py           ← Stamps every request with X-Correlation-ID
├── routers/
│   ├── health.py                ← GET /health, GET /ready
│   └── chat.py                  ← POST /chat
├── services/
│   └── chat_service.py          ← Core logic: split query → retrieve → dedup → LLM → answer
├── clients/
│   └── retrieval_client.py      ← HTTP client calling retrieval-service POST /search
└── providers/
    └── ollama_llm.py            ← Implements LLMProvider using Ollama async client
```

**`chat_service.py`** — the brain of the service:
1. Optionally splits "what is X and Y?" into ["what is X", "Y"]
2. Calls retrieval-service for each sub-query
3. Deduplicates results (same text from multiple queries → keep once)
4. Builds a context string from unique passages
5. Calls LLM: "Answer using only this context: ..."
6. Returns `ChatResponse(answer, chunks_used)`

---

### `services/ingestion-service/` — Port 8001

**Responsibility:** Accepts a PDF upload, runs it through the full processing pipeline, stores the result in Azure Cognitive Search.

```
src/ingestion/
├── main.py                          ← FastAPI app factory
├── config.py                        ← IngestionSettings (Azure creds, chunk_size, overlap)
├── middleware/
│   └── correlation.py               ← Correlation ID stamping
├── routers/
│   └── ingest.py                    ← POST /ingest/file, GET /ingest/health
├── pipeline/
│   ├── orchestrator.py              ← IngestionPipeline — controls all pipeline stages
│   ├── loaders/
│   │   ├── pdf_loader.py            ← Extracts text elements from PDF using unstructured
│   │   └── table_loader.py          ← Extracts tables from PDF using camelot
│   ├── processors/
│   │   ├── normalizer.py            ← Cleans elements, merges consecutive titles
│   │   ├── classifier.py            ← Sorts elements into text / tables / images buckets
│   │   ├── table_processor.py       ← Filters empty/garbage tables
│   │   └── chunker.py               ← Splits text into 500-char chunks with 100-char overlap
│   └── embedder/
│       └── sentence_transformer.py  ← Converts text to 384-dim float vectors
└── providers/
    └── azure_vector_store.py        ← Upload-only Azure Search client
```

**`orchestrator.py`** — controls the pipeline stages in order:
- PARSING → load PDF, normalize elements, classify into text/tables
- CHUNKING → merge text and tables, split into chunks
- EMBEDDING → convert each chunk to a 384-float vector
- INDEXING → upload all DocumentChunk objects to Azure
- COMPLETED → set chunks_count on the job
- On any exception → set stage=FAILED, set job.error, re-raise

**`chunker.py`** — flush rules:
- Hit a Title element → start a new chunk (section boundary)
- Page changes → start a new chunk
- Accumulated ≥ 500 chars → emit chunk, carry last 100 chars into next (overlap for context)

---

### `services/retrieval-service/` — Port 8002

**Responsibility:** Given a search query, embed it, check Redis cache, hit Azure Search, deduplicate, cache results, return them.

```
src/retrieval/
├── main.py                          ← FastAPI app factory with lifespan (loads model on startup)
├── config.py                        ← RetrievalSettings (Azure creds, REDIS_URL, cache TTL)
├── middleware/
│   └── correlation.py               ← Correlation ID stamping
├── routers/
│   └── search.py                    ← POST /search, GET /health
├── embedder/
│   └── sentence_transformer.py      ← Same embedder as ingestion (separate copy)
├── providers/
│   └── azure_vector_store.py        ← Search-only Azure client (hybrid BM25 + vector)
├── cache/
│   └── redis_cache.py               ← RedisCache (real) + NoOpCache (when Redis not available)
└── services/
    └── retrieval_service.py         ← Orchestrates: cache check → embed → search → dedup → cache
```

**`retrieval_service.py`** — the search flow:
1. Build cache key from query + model name + top_k (SHA-256 hash)
2. Check Redis — if hit, return cached results immediately
3. If miss: embed the query text into a 384-dim vector
4. Call Azure hybrid search (text BM25 + vector similarity combined)
5. Deduplicate: if two results have identical content, keep only the highest-scored one
6. Store deduplicated results in Redis with TTL (default 5 minutes)
7. Return results

**`redis_cache.py`**:
- `RedisCache` — real Redis. `make_key()` generates deterministic SHA-256 hash. `get()` deserializes JSON or returns None on miss. `set()` serializes to JSON with TTL.
- `NoOpCache` — used when `REDIS_URL` is not set. `get()` always returns None, `set()` does nothing. Lets the service run without Redis in development.

---

### `infrastructure/docker/`

**Responsibility:** Build instructions for containerizing each service.

- `backend.Dockerfile` — `python:3.11-slim`, installs shared-contracts + shared-utils + backend-api, starts on port 8000
- `ingestion.Dockerfile` — same + installs `tesseract-ocr` and `ghostscript` (needed by unstructured for PDF parsing), port 8001
- `retrieval.Dockerfile` — installs shared-contracts + shared-utils + retrieval-service, port 8002

---

## 3. What is the Makefile and how to use it

The Makefile lives at the project root. Always run `make` commands from `/Users/kancharakuntlavineethreddy/Developer/Project/rag-platform/`.

### Commands

```bash
# Install all 5 packages into your Python environment (run once at setup)
make install

# Run all tests except live Azure/Ollama tests
make test

# Run only unit tests — fastest, no HTTP or PDF parsing
make test-unit

# Check code quality (ruff + mypy)
make lint

# Build Docker images for all 3 services
make build

# Start the full platform (Redis + all 3 services) in background
make dev

# Stop everything and wipe Redis data
make down
```

### Typical Daily Workflow

```bash
cd /Users/kancharakuntlavineethreddy/Developer/Project/rag-platform

# First time only
make install

# While coding — fast feedback
make test-unit

# Before committing
make test
make lint

# To run the full platform
make dev
# ... use the APIs ...
make down
```

---

## 4. What is pyproject.toml and how to use it

`pyproject.toml` is a standard Python file (PEP 518 / PEP 621). Think of it like `package.json` in Node.js. It's the official place Python stores:
- Project metadata (name, version, dependencies)
- Tool configuration (ruff, mypy, pytest settings)

You never run it directly. Tools like `ruff`, `mypy`, and `pytest` automatically read it when run from the project root.

### Root pyproject.toml sections explained

```toml
[tool.ruff]
line-length = 100        # lines must be ≤ 100 chars
target-version = "py311" # assume Python 3.11 syntax

[tool.ruff.lint]
select = ["E", "F", "I", "UP"]
# E  = PEP8 style errors
# F  = unused imports, undefined variables
# I  = imports must be sorted
# UP = use modern Python syntax (list[str] not List[str])

[tool.mypy]
python_version = "3.11"
strict = true                  # every function must have type annotations
ignore_missing_imports = true  # don't error on libs with no type stubs

[tool.pytest.ini_options]
asyncio_mode = "auto"              # async test functions work without extra decorator
testpaths = ["packages", "services"]  # where pytest looks for tests
markers = ["e2e: end-to-end tests requiring live services"]
```

### Why the root pyproject.toml has no dependencies

The root `pyproject.toml` only contains tool config — no `[project]` section, no dependencies. Each service has its own `pyproject.toml` for its own dependencies. The root one ensures all tools behave consistently across all 5 packages.

---

## 5. How is pyproject.toml generated — Poetry vs setuptools

`pyproject.toml` is a **standard Python file**, not specific to any tool. Different tools help create and manage it:

| Tool | What it does |
|---|---|
| **Poetry** | Generates + manages it. `poetry new myproject` creates it. `poetry add requests` updates it. |
| **setuptools** | Reads it to build/install. You write it manually. |
| **uv** | Modern fast alternative — can generate it. |
| **pip** | Just reads it to install. Doesn't create it. |

### Poetry-generated pyproject.toml (what you saw in your previous project)

```toml
[tool.poetry]
name = "my-project"
version = "0.1.0"

[tool.poetry.dependencies]
python = "^3.11"
fastapi = "^0.115"

[tool.poetry.dev-dependencies]
pytest = "^8.0"

[build-system]
requires = ["poetry-core"]
build-backend = "poetry.core.masonry.api"
```

### setuptools pyproject.toml (what this project uses)

```toml
[project]
name = "backend-api"
version = "0.1.0"
dependencies = ["fastapi>=0.115", "uvicorn>=0.30"]

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.backends.legacy:build"
```

Same file format — different build backend inside it.

---

## 6. What tool was used in this project

**setuptools + pip directly.** No Poetry, no uv, no Hatch.

| Tool | Role | Where you see it |
|---|---|---|
| **setuptools** | Builds/installs each package | `build-backend = "setuptools..."` in every `pyproject.toml` |
| **pip** | Installs dependencies | `pip install -e packages/shared-contracts` in Makefile |
| **pytest** | Runs tests | `make test` |
| **ruff** | Lints code | `make lint` |
| **mypy** | Type checking | `make lint` |

### Why not Poetry for this project

1. **Monorepo with internal packages** — `shared-contracts` and `shared-utils` are internal packages other services depend on. `pip install -e` handles this simply. Poetry's monorepo workspace support was more complex.
2. **Docker doesn't use Poetry anyway** — Dockerfiles just run `pip install`. Poetry adds an extra layer.
3. **setuptools is zero-installation** — comes with Python. Poetry needs installing first.

---

## 7. What is setuptools and how is it different from Poetry

### setuptools

Setuptools is a **packaging library** — its only job is to answer:
> "How do I take my Python code and make it installable?"

It doesn't manage your virtual environment, doesn't lock dependency versions, doesn't have a daily CLI. It sits in the background and makes `pip install` work.

### The mental model

```
setuptools = engine (makes your code installable)
pip        = installer (downloads and installs packages)
venv       = isolation (separate Python environment)
You manage all 3 manually.

─────────────────────────────────────────────────

Poetry = setuptools + pip + venv, all in one tool
         with a nicer interface on top
```

### Comparison table

| What you need to do | setuptools + pip | Poetry |
|---|---|---|
| Create a new project | Manually write `pyproject.toml` | `poetry new myproject` |
| Create a virtual env | `python -m venv .venv` manually | Automatic on first `poetry install` |
| Activate virtual env | `source .venv/bin/activate` every terminal | Not needed — `poetry run` handles it |
| Add a dependency | Edit `pyproject.toml` + `pip install` | `poetry add fastapi` |
| Remove a package | Edit `pyproject.toml` + `pip uninstall` | `poetry remove fastapi` |
| Lock exact versions | No lock file | `poetry.lock` — exact versions always |
| Run a command | activate venv first, then run | `poetry run python ...` |

---

## 8. How to set up setuptools and Poetry side by side

### Approach 1 — setuptools + pip

```bash
# 1. Create project folder and venv manually
mkdir my-api && cd my-api
python3 -m venv .venv
source .venv/bin/activate   # must do this every terminal session

# 2. Write pyproject.toml manually
# (see format in section 5 above)

# 3. Install
pip install -e .            # installs your code + its dependencies
pip install -e ".[dev]"     # installs dev dependencies too

# 4. Run
uvicorn my_api.main:app --reload
```

### Approach 2 — Poetry

```bash
# 0. Install Poetry once globally
curl -sSL https://install.python-poetry.org | python3 -

# 1. Create project — Poetry does everything
poetry new my-api
cd my-api

# 2. Add dependencies — Poetry updates pyproject.toml AND installs
poetry add fastapi uvicorn
poetry add --dev pytest httpx

# 3. Run — no activation needed
poetry run uvicorn my_api.main:app --reload

# Or drop into a shell where venv is always active
poetry shell
```

### When to use each

| Situation | Recommendation |
|---|---|
| New single service / side project | **Poetry** — less friction, lock file protects you |
| Monorepo with shared internal packages | **setuptools + pip** — simpler, Poetry monorepo support still maturing |
| Docker-heavy project | **setuptools + pip** — Dockerfiles just use pip anyway |
| Team project where consistent versions matter | **Poetry** — `poetry.lock` guarantees everyone gets identical packages |

---

## 9. requirements.txt vs pyproject.toml — what is the difference

They look similar but serve different purposes.

### `requirements.txt` — just a shopping list

```txt
fastapi==0.115.0
uvicorn==0.30.0
httpx==0.27.0
```

Just a plain text file. No structure, no metadata, no concept of your project.

```bash
pip install -r requirements.txt
# installs listed packages
# YOUR code is NOT registered anywhere
# Python doesn't know your package exists
```

### `pyproject.toml` — describes your project AND its dependencies

```toml
[project]
name = "backend-api"
version = "0.1.0"
dependencies = ["fastapi>=0.115"]
```

```bash
pip install -e .
# installs listed packages
# AND registers YOUR package so you can do:
import backend   # works from anywhere
```

### The core difference

With `requirements.txt`, your own code is not installable. With `pyproject.toml` + setuptools, your own code becomes a package that other code can import.

This is why `shared-contracts` uses `pyproject.toml` — because `backend-api`, `ingestion-service`, and `retrieval-service` all need to `import shared_contracts`. You cannot do that with `requirements.txt`.

### Comparison

| | `requirements.txt` | `pyproject.toml` |
|---|---|---|
| Installs dependencies | Yes | Yes |
| Makes YOUR code importable | No | Yes |
| Stores project name/version | No | Yes |
| Separate dev vs runtime deps | No (need two files) | Yes |
| Tool config (pytest, mypy, ruff) | No | Yes |
| Used by packaging/PyPI | No | Yes |

### When to use each

- **`requirements.txt`** — simple scripts/apps where you don't need other projects to import your code
- **`pyproject.toml`** — when your code is a package others import, monorepos with shared code, publishing to PyPI

### They can be used together

Many production projects have both:
- `pyproject.toml` defines loose version ranges for development
- `requirements.txt` pins exact versions for deployment

---

## 10. Primary difference — pip install -r vs pip install -e

```bash
# requirements.txt way
pip install -r requirements.txt
# "-r" means "read from this file"
# installs other people's packages only

# setuptools way
pip install -e .
# "-e" means "editable install"
# "." means "current directory" (reads pyproject.toml)
# installs other people's packages AND your own code
```

### What "-e" (editable) means

```bash
# Without -e
pip install .
# copies your code into site-packages
# if you edit main.py, the installed version doesn't update
# you'd have to reinstall every time you change code

# With -e
pip install -e .
# creates a link to your actual source folder
# if you edit main.py, the change is live immediately
# no reinstall needed
```

That's why during development everyone uses `-e`. In Docker/production you use `pip install .` without `-e` since the code doesn't change at runtime.

### Summary table

| | Command | What it does |
|---|---|---|
| requirements.txt | `pip install -r requirements.txt` | installs listed packages only |
| setuptools | `pip install -e .` | installs listed packages + registers your own code as a package |
