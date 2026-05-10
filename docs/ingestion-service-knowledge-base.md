# Ingestion Service — Knowledge Base

Everything about the ingestion-service: what it does, how it's structured, and all concepts discussed during the learning session.

---

## Table of Contents

1. [What does this service do](#1-what-does-this-service-do)
2. [Folder structure and file responsibilities](#2-folder-structure-and-file-responsibilities)
3. [End-to-end request flow](#3-end-to-end-request-flow)
4. [Deep dive — each file explained](#4-deep-dive--each-file-explained)
5. [Key concepts discussed](#5-key-concepts-discussed)
6. [Bugs found and fixed during build](#6-bugs-found-and-fixed-during-build)

---

## 1. What Does This Service Do

**Role:** The document intake pipeline of the RAG platform. It accepts a PDF file upload, parses it, splits the text into chunks, converts those chunks to vectors, and uploads everything to Azure Cognitive Search — making the content searchable by the retrieval-service.

**Responsibilities:**
- Accept PDF file uploads via `POST /ingest/file`
- Parse PDF text and table content using `unstructured` and `camelot`
- Normalize raw parser output into clean, consistent dicts
- Classify elements by type (text, table, image)
- Split long text into overlapping chunks of configurable size
- Convert every chunk into a 384-dimensional float vector using sentence-transformers
- Upload all chunks + vectors to Azure Cognitive Search

**What it does NOT do:**
- Does not answer questions (that's backend-api)
- Does not search Azure (that's retrieval-service)
- Does not use Redis or any cache — ingestion is a one-time write operation
- Does not process images (classified but not further processed in v1)

**Port:** `8001`

---

## 2. Folder Structure and File Responsibilities

```
services/ingestion-service/src/ingestion/
├── main.py                              # App factory — creates the FastAPI app
├── config.py                            # Reads .env, holds all settings
├── middleware/
│   └── correlation.py                   # Stamps every request with a trace ID
├── routers/
│   └── ingest.py                        # POST /ingest/file and GET /ingest/health
├── pipeline/                            # The actual ingestion work lives here
│   ├── orchestrator.py                  # Master coordinator — runs all stages in order
│   ├── loaders/
│   │   ├── pdf_loader.py               # Parses PDF into raw unstructured elements
│   │   └── table_loader.py             # Extracts tables from PDF using camelot
│   ├── processors/
│   │   ├── normalizer.py               # Cleans and normalizes raw elements
│   │   ├── classifier.py               # Sorts elements into text / table / image buckets
│   │   ├── chunker.py                  # Splits text into fixed-size overlapping chunks
│   │   └── table_processor.py          # Converts raw table markdown into readable rows
│   └── embedder/
│       └── sentence_transformer.py     # Converts text chunks to float vectors
└── providers/
    └── azure_vector_store.py           # Uploads chunks + vectors to Azure Search
```

**One-line summary per folder:**

| Folder | Job | Analogy |
|--------|-----|---------|
| `middleware/` | Tags every request with a trace ID | Security guard at the door |
| `routers/` | Receives HTTP file upload, returns job status | Receptionist — takes your file, gives you a receipt |
| `pipeline/` | Does the actual document processing work | The factory floor |
| `pipeline/loaders/` | Reads the raw PDF file | Scanner — reads the document |
| `pipeline/processors/` | Cleans, classifies, and splits the content | Editors — tidy and organise the content |
| `pipeline/embedder/` | Converts text to numbers | Translator — English to math |
| `providers/` | Uploads to Azure Search | Delivery driver — sends the result to storage |
| `config.py` | One place for all settings | Settings panel |
| `main.py` | Assembles the FastAPI app | Factory manager |

---

## 3. End-to-End Request Flow

```
User uploads: POST /ingest/file  (multipart PDF)
         ↓
middleware/correlation.py
   Stamps request with X-Correlation-ID: "abc-123"
         ↓
routers/ingest.py
   Validates file is a PDF (rejects anything else with HTTP 400)
   Saves the upload to a temp file on disk
   Calls pipeline.run(file_path, filename)
         ↓
pipeline/orchestrator.py  ← MASTER COORDINATOR
   Generates a unique document_id (UUID)
   Creates an IngestionJob to track progress
         ↓
   Stage: PARSING
   loaders/pdf_loader.py
      → unstructured parses PDF into raw elements
        (Title, NarrativeText, Table, Image, etc.)
   processors/normalizer.py
      → strips short junk elements (< 3 chars)
      → buffers consecutive Title elements into one
      → fixes page attribution for titles
   loaders/table_loader.py  (if enable_table_extraction=True)
      → camelot extracts tables as DataFrames
      → converts to markdown format
   processors/table_processor.py
      → filters junk rows (separators, empty, numeric-only)
      → converts "col0 | col1" rows to "col0 refers to col1"
         ↓
   Stage: CHUNKING
   processors/chunker.py
      → merge_elements: combines text + tables, sorted by page
      → chunk_elements: slides a window over content
        - flushes on Title elements (section boundary)
        - flushes on page boundary
        - flushes when accumulated text >= chunk_size (default 500 chars)
        - carries overlap (default 100 chars) into next chunk
        - drops chunks shorter than 20 chars
         ↓
   Stage: EMBEDDING
   pipeline/embedder/sentence_transformer.py
      → batch encodes all chunk texts in one model.encode() call
      → returns list of 384-float vectors, one per chunk
         ↓
   Stage: INDEXING
   providers/azure_vector_store.py
      → builds document dicts: {chunk_id, content, embedding, page, document_id}
      → uploads to Azure Search via merge_or_upload_documents
         ↓
   Stage: COMPLETED
   job.chunks_count = number of chunks uploaded
         ↓
routers/ingest.py
   Deletes the temp file (always, even on error — via finally)
   Returns: {"job_id": "...", "status": "completed", "chunks_indexed": 42, "filename": "..."}
```

**On any error:**
```
Exception raised anywhere in pipeline
         ↓
orchestrator catches it:
   job.stage = ProcessingStage.FAILED
   job.error = str(exc)
   re-raises the exception
         ↓
router catches it:
   deletes temp file
   returns HTTP 500 with error detail
```

---

## 4. Deep Dive — Each File Explained

### `main.py`

```python
def create_app(settings: IngestionSettings | None = None) -> FastAPI:
    cfg = settings or IngestionSettings()
    configure_logging(level=cfg.log_level)
    app = FastAPI(title="Ingestion Service", version="1.0.0")
    app.add_middleware(BaseHTTPMiddleware, dispatch=correlation_id_middleware)
    app.include_router(router)
    app.state.settings = cfg
    return app
```

Simpler than retrieval-service — no `lifespan` needed here. The sentence-transformer model is created fresh per request inside `IngestionPipeline`. This is acceptable because ingestion is an infrequent, long-running operation (seconds, not milliseconds) — the model load time is negligible compared to PDF parsing.

Compare with retrieval-service: it loads the model once in `lifespan` because search requests must respond in milliseconds.

---

### `config.py`

```python
class IngestionSettings(BaseServiceSettings):
    service_name: str = "ingestion-service"
    azure_search_endpoint: str        # required
    azure_search_key: str             # required
    azure_search_index: str = "rag-index"
    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 500             # characters per chunk
    overlap: int = 100                # characters carried into next chunk
    enable_table_extraction: bool = True
```

`chunk_size` and `overlap` are tunable without changing code — set them in `.env`. Smaller chunks = more precise retrieval but more Azure documents. Larger chunks = more context per chunk but less precise matching.

---

### `middleware/correlation.py`

Identical pattern to the other services. Every request gets stamped with `X-Correlation-ID`. If the upload request originates from a user who also gets a chat answer, both the ingestion log and the backend-api log share the same ID — making debugging across services possible.

---

### `routers/ingest.py`

```python
@router.post("/file")
async def ingest_file(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    try:
        pipeline = _get_pipeline()
        job = await pipeline.run(file_path=tmp_path, filename=file.filename)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        os.unlink(tmp_path)     # always delete temp file
    ...
```

**Why a temp file?**
`unstructured` and `camelot` need a file path on disk — they can't work with an in-memory byte stream. So the upload is written to a temp file first, then the path is handed to the pipeline.

**Why `finally: os.unlink(tmp_path)`?**
`finally` runs whether or not an exception occurred. This guarantees the temp file is always deleted — no disk leaks even if the pipeline crashes halfway.

**`UploadFile = File(...)`:**
FastAPI's way of accepting multipart file uploads. The `...` means the field is required — request fails with HTTP 422 if no file is attached.

---

### `pipeline/orchestrator.py` — The Master Coordinator

```python
class IngestionPipeline:
    def __init__(self, ..., vector_store_override=None):
        self._pdf_loader = PDFLoader()
        self._table_loader = TableLoader()
        self._embedder = SentenceTransformerEmbedder(model_name)
        self._vector_store = vector_store_override or AzureVectorStore(...)
```

**`vector_store_override`:**
The escape hatch for testing. In tests, you pass a mock:
```python
mock_store = AsyncMock()
pipeline = IngestionPipeline(..., vector_store_override=mock_store)
```
The pipeline runs the full PDF parsing + chunking + embedding pipeline but calls your mock instead of hitting real Azure. This makes integration tests possible without Azure credentials.

**Stage tracking:**
```python
job.stage = ProcessingStage.PARSING    # → CHUNKING → EMBEDDING → INDEXING → COMPLETED
```
`IngestionJob` tracks which stage is currently running. If the job fails, `job.stage` tells you exactly where it broke — no guessing.

**Error handling pattern:**
```python
try:
    # all pipeline stages
except Exception as exc:
    job.stage = ProcessingStage.FAILED
    job.error = str(exc)
    raise    # re-raises so the router sees it too
```
The job is marked FAILED AND the exception re-raised. The router handles the HTTP response (500 + error message). Both pieces of information are preserved.

---

### `pipeline/loaders/pdf_loader.py`

```python
class PDFLoader:
    def load(self, file_path: str) -> list:
        return partition_pdf(
            filename=file_path,
            strategy="fast",
            infer_table_structure=True,
            extract_images_in_pdf=False,
        )
```

Uses the `unstructured` library which understands PDF structure. It doesn't just extract raw text — it identifies the semantic role of each piece of content:

```
Raw PDF text:           "Introduction to Stock Markets"
                        "A stock market is a place where..."
                        "| Company | Price |"
                        "| Apple   | $180  |"

unstructured output:
  Element(category="Title",         text="Introduction to Stock Markets", page=1)
  Element(category="NarrativeText", text="A stock market is a place where...", page=1)
  Element(category="Table",         text="| Company | Price |...", page=1)
```

`strategy="fast"` — uses pdfminer for text extraction (no OCR). Fast but won't read scanned images. `strategy="hi_res"` would use OCR but is much slower.

---

### `pipeline/loaders/table_loader.py`

```python
class TableLoader:
    def extract(self, file_path: str) -> list[dict]:
        import camelot   # lazy import — only when needed
        tables = camelot.read_pdf(file_path, pages="all", flavor="stream")
        for table in tables:
            df = table.df
            if df.shape[0] < 2 or df.shape[1] < 2: continue  # too small
            if df.isna().sum().sum() > (df.size * 0.5): continue  # mostly empty
            result.append({"type": "Table", "content": df.to_markdown(...), "page": table.page})
```

`camelot` is a dedicated table extraction library that treats tables as grids. It's separate from `unstructured` because it's better at structured table detection.

**`flavor="stream"`:** Works for tables without visible borders (whitespace-delimited). `flavor="lattice"` works for tables with visible grid lines.

**Filtering logic:**
- Skip tables smaller than 2×2 (probably not a real table)
- Skip tables that are >50% empty cells (probably junk)

**Why lazy import (`import camelot` inside the function)?**
`camelot` has heavy system dependencies (ghostscript, opencv). If camelot isn't installed, you still want the service to start — table extraction just won't work. Lazy import defers the `ImportError` until `extract()` is actually called, rather than crashing at module import time.

---

### `pipeline/processors/normalizer.py`

```python
def normalize_elements(elements: list[Any]) -> list[dict]:
    title_buffer = ""
    title_page = 0

    for el in elements:
        text = el.text.strip() if el.text else ""
        if len(text) < 3:
            continue                    # drop junk (page numbers, single chars)
        page = el.metadata.page_number or 0

        if el.category == "Title":
            title_buffer += " " + text  # accumulate consecutive titles
            title_page = page
            continue
        else:
            if title_buffer:
                normalized.append({"type": "Title", "content": title_buffer.strip(), "page": title_page})
                title_buffer = ""       # flush the buffered titles

        normalized.append({"type": el.category, "content": text, "page": page})

    if title_buffer:                    # flush any trailing titles at end of document
        normalized.append(...)
```

**What it normalizes:**
1. Drops elements with fewer than 3 characters (page numbers like "1", stray punctuation)
2. Converts `unstructured` Element objects → plain Python dicts (consistent structure for downstream)
3. Buffers consecutive Title elements — a chapter heading sometimes appears as multiple adjacent Title elements; they get merged into one

**Bugs fixed during build:**
- **EOF title flush bug:** Original code never flushed the title buffer if the document ended with a Title element. Fixed by adding the `if title_buffer:` block after the loop.
- **Page attribution bug:** Original code used the next non-title element's page number for the title (wrong). Fixed by adding `title_page` that tracks the page of the title itself.

---

### `pipeline/processors/classifier.py`

```python
def classify_elements(elements: list[dict]) -> Classified:
    result = {"text": [], "tables": [], "images": []}
    for el in elements:
        t = el.get("type", "")
        if t == "Table":   result["tables"].append(el)
        elif t == "Image": result["images"].append(el)
        else:              result["text"].append(el)
    return result
```

Simple sorting function. Separates elements into three buckets so downstream steps can handle each type differently:
- `text` — NarrativeText, Title, ListItem, etc. → goes to chunker
- `tables` → goes to table_processor, then chunker
- `images` → currently not further processed (v1 limitation)

Returns a `TypedDict` (a dict with typed keys) so callers know exactly what keys to expect.

---

### `pipeline/processors/table_processor.py`

```python
def process_tables(tables: list[dict]) -> list[dict]:
    for table in tables:
        lines = content.split("\n")
        for line in lines:
            if _SEPARATOR_RE.match(line): continue      # skip "---" separator rows
            cells = [c.strip() for c in line.split("|") if c.strip()]
            if all(c.replace(".", "").isdigit() for c in cells): continue  # skip pure numbers
            if len(" ".join(cells)) < 5: continue       # skip junk rows

            if len(cells) >= 2:
                rows.append(f"{cells[0]} refers to {cells[1]}")  # make it semantic
            elif len(cells) == 1:
                rows.append(cells[0])
```

Raw table content looks like:
```
| Company | Sector  |
|---------|---------|
| Apple   | Tech    |
| Ford    | Auto    |
```

After processing:
```
"Company refers to Sector"
"Apple refers to Tech"
"Ford refers to Auto"
```

This makes table content readable as natural language, which the embedder can better represent as a meaningful vector.

**Bug fixed during build:**
- `"---" in line` was too broad — it matched cells containing dashes (e.g. a company named "Coca-Cola"). Fixed by using `re.compile(r'^[\s|:\-]+$')` which only matches lines that are entirely made of separator characters.

---

### `pipeline/processors/chunker.py`

```python
def chunk_elements(elements, chunk_size=500, overlap=100) -> list[dict]:
    # Three flush triggers:
    # 1. Title element encountered → new section, start fresh
    # 2. Page boundary crossed → start fresh
    # 3. Accumulated text >= chunk_size → emit chunk, carry overlap

    for el in elements:
        if el["type"] == "Title":
            if current_tokens: chunks.append(_flush(...))   # flush before title

        if page changed:
            if current_tokens: chunks.append(_flush(...))   # flush on page change

        # accumulate words until chunk_size
        # when full: emit chunk, carry last `overlap` chars into next chunk
```

**Why overlap?**
If you split "The stock market crashed in 1929 | causing massive unemployment", the answer to "what caused unemployment?" is split across two chunks. With overlap, both chunks contain "causing massive unemployment" — the retrieval-service has a chance to find it either way.

```
Chunk 1: "The stock market crashed in 1929 causing"
Chunk 2: "causing massive unemployment"   ← 'causing' carried over as overlap
```

**Why flush on Title?**
A Title marks a new section (e.g. "Chapter 3: Risk Management"). Content from different sections should not be mixed in one chunk — that would produce incoherent context for the LLM.

**Why flush on page boundary?**
Page breaks usually align with topic changes. Mixing content from different pages in one chunk risks combining unrelated ideas.

**Minimum chunk length (20 chars):**
Very short chunks like "See Figure 1." or "Continued..." are useless context. They're dropped after chunking.

---

### `pipeline/embedder/sentence_transformer.py`

```python
class SentenceTransformerEmbedder(EmbedderProvider):
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model = SentenceTransformer(model_name)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, functools.partial(self._model.encode, texts, convert_to_numpy=True)
        )
        return result.tolist()
```

**`embed_texts` vs `embed_query`:**
- `embed_texts` — takes a **list** of texts, encodes all in one batch call (efficient — one GPU/CPU pass for all chunks)
- `embed_query` — takes a **single** text (used in retrieval-service at search time)

Ingestion uses `embed_texts` because you have many chunks at once. Retrieval uses `embed_query` because you have one query at a time.

**Why `run_in_executor`?**
`model.encode()` is synchronous and CPU-heavy. If called directly in an `async def`, it freezes the entire event loop — no other requests can run during that time. Moving it to a thread pool lets other requests proceed while embedding computes in the background.

**`.tolist()` conversion:**
`model.encode()` returns a numpy array. The rest of the codebase (Pydantic models, JSON serialization, Azure upload) expects `list[float]`. `.tolist()` converts it. This happens inside the embedder — no caller should call `.tolist()` again.

---

### `providers/azure_vector_store.py`

```python
class AzureVectorStore(VectorStoreProvider):
    async def upload(self, chunks: list[DocumentChunk]) -> None:
        docs = [
            {
                "chunk_id": c.id,
                "content": c.content,
                "embedding": c.embedding,   # list[float] — the vector
                "page": c.page,
                "document_id": c.document_id,
            }
            for c in chunks
        ]
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, functools.partial(self._client.merge_or_upload_documents, documents=docs)
        )

    async def search(self, ...) -> list[SearchResult]:
        raise NotImplementedError("Ingestion store is write-only — use retrieval-service for search")
```

**`merge_or_upload_documents`:**
If a document with the same `chunk_id` already exists in Azure, it updates it. If not, it creates it. This means re-ingesting the same PDF is safe — it overwrites existing chunks rather than creating duplicates.

**Why `run_in_executor` here?**
The Azure SDK's upload call is synchronous. Same problem as embedder — wrapped to avoid blocking the event loop.

**Why `search()` raises `NotImplementedError`?**
This is the ingestion-service — it is write-only. Only retrieval-service searches Azure. The split enforces clear ownership:
- ingestion-service → writes to Azure
- retrieval-service → reads from Azure

**Bug fixed during build:**
- Key was `"id"` but Azure index expected `"chunk_id"`. Results came back empty because the field name didn't match the index schema. Fixed by changing to `"chunk_id"`.

---

## 5. Key Concepts Discussed

### The Full Ingestion Pipeline in Order

```
PDF file
   ↓  PDFLoader (unstructured)
Raw elements [Title, NarrativeText, Table, Image, ...]
   ↓  normalize_elements
Clean dicts [{type, content, page}, ...]  (junk removed, titles merged)
   ↓  classify_elements
Separated: {text: [...], tables: [...], images: [...]}
   ↓  TableLoader + process_tables (parallel to text pipeline)
Table rows as semantic strings ["Company refers to Sector", ...]
   ↓  merge_elements
Combined and sorted by page [{type, content, page}, ...]
   ↓  chunk_elements
Chunks [{content: "...", page: N}, ...]  (500 chars, 100 overlap)
   ↓  SentenceTransformerEmbedder.embed_texts()
Embeddings [[0.02, -0.14, ...], [0.91, 0.44, ...], ...]  (one per chunk)
   ↓  AzureVectorStore.upload()
Azure Cognitive Search index (ready for retrieval-service to query)
```

### Why Chunks Instead of Whole Documents?

Sending an entire PDF to the LLM as context is impractical:
- LLMs have token limits (typically 4k-32k tokens)
- A 100-page PDF is far too long
- Irrelevant content dilutes the signal — the LLM's attention spreads across useless paragraphs

Chunks solve this: only the 10 most relevant 500-character passages are sent to Ollama, not the whole document.

### Why Overlap Between Chunks?

```
Without overlap:          chunk1: "The market crashed in 1929 causing"
                          chunk2: "massive unemployment across America"

User asks: "What caused unemployment?"
Azure returns chunk2 only — but the cause ("market crashed") is in chunk1!

With overlap:             chunk1: "The market crashed in 1929 causing"
                          chunk2: "causing massive unemployment across America"
                                   ^^^^^^^^
                                   overlap carries 'causing' into chunk2

Now chunk2 contains both the cause and the effect — better answer.
```

### Ingestion vs Retrieval — Azure Split

Both services have an `AzureVectorStore` but they do opposite things:

| | ingestion-service | retrieval-service |
|---|---|---|
| `upload()` | uploads chunks to Azure | raises NotImplementedError |
| `search()` | raises NotImplementedError | searches Azure |

This enforces clear ownership. If you accidentally call upload in retrieval-service, you get a clear error instead of corrupting data silently.

### ProcessingStage — Job Tracking

```python
class ProcessingStage(str, Enum):
    UPLOADED  = "uploaded"    # file received, pipeline not started
    PARSING   = "parsing"     # PDF parsing in progress
    CHUNKING  = "chunking"    # splitting text into chunks
    EMBEDDING = "embedding"   # converting chunks to vectors
    INDEXING  = "indexing"    # uploading to Azure
    COMPLETED = "completed"   # done
    FAILED    = "failed"      # something went wrong
```

The stage is updated throughout the pipeline. If the job fails, `job.stage` and `job.error` tell you exactly where and why it broke.

---

## 6. Bugs Found and Fixed During Build

### Bug 1 — Normalizer EOF title flush

**Problem:** If a PDF ended with Title elements (e.g. a section header at the very end), the title buffer was never flushed — those titles were silently dropped.

**Root cause:** The flush logic only ran when a non-title element was encountered. Documents ending with titles never triggered it.

**Fix:** Added a `if title_buffer:` flush after the loop ends:
```python
for el in elements:
    ...

if title_buffer:   # ← this was missing
    normalized.append({"type": "Title", "content": title_buffer.strip(), "page": title_page})
```

---

### Bug 2 — Normalizer wrong page for titles

**Problem:** The page attributed to a Title element was the page of the next non-title element, not the title itself.

**Root cause:** The code used `page` from the next element that triggered the flush, not from the title elements themselves.

**Fix:** Added `title_page` variable that captures the page when a Title is first seen:
```python
if el.category == "Title":
    title_buffer += " " + text
    title_page = page    # ← capture the title's own page
    continue
```

---

### Bug 3 — Blocking async calls in embedder

**Problem:** `model.encode()` is synchronous CPU-heavy code called inside `async def embed_texts()`. This froze the entire FastAPI event loop while encoding — no other requests could be served during that time.

**Fix:** Moved to thread pool via `run_in_executor`:
```python
result = await loop.run_in_executor(
    None, functools.partial(self._model.encode, texts, convert_to_numpy=True)
)
```

---

### Bug 4 — Blocking Azure upload call

**Problem:** `self._client.merge_or_upload_documents()` is synchronous but called inside `async def upload()`. Same event loop blocking problem as the embedder.

**Fix:**
```python
await loop.run_in_executor(
    None, functools.partial(self._client.merge_or_upload_documents, documents=docs)
)
```

---

### Bug 5 — Wrong Azure field key ("id" vs "chunk_id")

**Problem:** Upload dict used `"id"` as the key but the Azure Search index schema expected `"chunk_id"`. Documents were uploaded but retrieval queries returned empty results because the field name didn't match.

**Fix:** Changed upload dict key from `"id"` to `"chunk_id"`:
```python
{"chunk_id": c.id, "content": c.content, ...}
```

---

### Bug 6 — Table separator regex too broad

**Problem:** `"---" in line` matched any line containing three dashes, including valid table cell content like company names with hyphens ("Coca-Cola") or negative numbers ("-1.5").

**Fix:** Used a compiled regex that only matches lines made entirely of separator characters:
```python
_SEPARATOR_RE = re.compile(r'^[\s|:\-]+$')
if _SEPARATOR_RE.match(line): continue
```

---

### Bug 7 — camelot import crashed service at startup

**Problem:** `import camelot` at module level failed on machines without camelot's system dependencies (ghostscript, opencv). This crashed the entire service even if table extraction was disabled.

**Fix:** Made the import lazy — it only runs when `extract()` is actually called:
```python
def extract(self, file_path: str) -> list[dict]:
    import camelot   # ← inside the function, not at top of file
    ...
```

---

### Bug 8 — Chunk size accumulation off-by-one

**Problem:** Building the chunk string with `current_chunk += " " + text` accumulated spaces incorrectly, causing chunk size calculations to be off and producing chunks slightly over the target size.

**Fix:** Used a token list and joined at emit time:
```python
current_tokens: list[str] = []
# accumulate words
current_tokens.append(word)
# emit
{"content": " ".join(current_tokens), "page": current_page}
```
Length calculated as sum of token lengths plus separators between them, matching the actual joined string exactly.

---

## 7. Additional Q&A — Follow-up Questions

**Q: Who is responsible for converting text to chunks and chunks to vectors — is it Ollama?**

No, Ollama has nothing to do with chunking or embedding. That's all done inside the ingestion-service itself.

```
PDF text → chunks     pipeline/processors/chunker.py          (pure Python, no AI)
chunks   → vectors    pipeline/embedder/sentence_transformer.py  (sentence-transformers library)
vectors  → Azure      providers/azure_vector_store.py
```

Ollama's only job is at query time in backend-api — it reads the retrieved chunks and writes a human-readable answer. Ollama never sees a PDF, never chunks anything, and never produces vectors.

---

**Q: The same sentence-transformers model is used in both ingestion-service and retrieval-service — is that correct?**

Yes, exactly right. Same model, same library, both places.

```
Ingestion-service:
PDF chunks → sentence-transformers (all-MiniLM-L6-v2) → vectors → stored in Azure

Retrieval-service:
User query → sentence-transformers (all-MiniLM-L6-v2) → vector → search Azure
```

They **must** be the same model. If you used different models, the vectors would live in different mathematical spaces and Azure would find zero similarity even for a perfect match — you'd get empty results every time.

```
Ingestion used model A:   "A stock is equity"  →  [0.02, -0.14, 0.87, ...]
Retrieval used model B:   "What is a stock?"   →  [0.55,  0.91, 0.03, ...]  ← incompatible
```

The model name comes from config in both services. If you ever switch models, change it in one place and re-ingest all documents — all existing Azure vectors are now incompatible with the new model.

---

**Q: What does "normalize raw parser output into clean, consistent dicts" and "classify elements by type" actually mean?**

`unstructured` returns its own custom Python objects, not plain dicts. `normalize_elements` converts them:

```python
# Before normalize — unstructured custom objects
Element(category="NarrativeText", text="  A stock is equity.  ", metadata=Metadata(page_number=1))
Element(category="Title", text="Chapter 1", metadata=Metadata(page_number=1))
Element(category="Title", text="Introduction", metadata=Metadata(page_number=1))
Element(category="NarrativeText", text="2", ...)   # junk page number

# After normalize — plain Python dicts
{"type": "Title",         "content": "Chapter 1 Introduction", "page": 1}  # titles merged
{"type": "NarrativeText", "content": "A stock is equity.",     "page": 1}  # whitespace stripped
# "2" dropped — less than 3 characters
```

After normalizing, `classify_elements` sorts them into three buckets:

```python
{
    "text":   [{"type": "NarrativeText", ...}, {"type": "Title", ...}],
    "tables": [{"type": "Table", ...}],
    "images": [{"type": "Image", ...}],
}
```

Why separate? Each type needs different treatment — text goes straight to the chunker, tables go through `table_processor` first, images are not processed in v1.

---

**Q: Images are "not processed in v1" — what does that mean and how would v2 work?**

In v1, the classifier puts images into `classified["images"]` but the orchestrator never reads that key:

```python
# orchestrator.py (v1)
classified = classify_elements(normalized)
merged = merge_elements(classified["text"], raw_tables)
#                       classified["images"] is never touched — sits idle
```

For v2, you'd add one new processor and two lines in the orchestrator:

```python
# pipeline/processors/image_processor.py (new file)
def process_images(images: list[dict]) -> list[dict]:
    import pytesseract
    # run OCR on each image → extract text → return as dicts
    results = []
    for img in images:
        text = pytesseract.image_to_string(img["image_data"])
        if text.strip():
            results.append({"type": "Image", "content": text.strip(), "page": img["page"]})
    return results

# orchestrator.py (v2 change — two new lines)
image_texts = process_images(classified["images"])
merged = merge_elements(classified["text"], raw_tables + image_texts)
```

The rest of the pipeline — chunker, embedder, Azure upload — needs zero changes. Image content becomes just another `{type, content, page}` dict, same shape as everything else. The classifier was written to separate images even in v1 precisely so v2 only needs to plug in one new processor.
