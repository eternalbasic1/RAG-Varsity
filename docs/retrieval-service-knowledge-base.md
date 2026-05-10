# Retrieval Service — Knowledge Base

Everything about the retrieval-service: what it does, how it's structured, and all concepts discussed during the learning session.

---

## Table of Contents

1. [What does this service do](#1-what-does-this-service-do)
2. [Folder structure and file responsibilities](#2-folder-structure-and-file-responsibilities)
3. [End-to-end request flow](#3-end-to-end-request-flow)
4. [Deep dive — each file explained](#4-deep-dive--each-file-explained)
5. [Key concepts discussed](#5-key-concepts-discussed)
6. [Q&A — questions asked during learning](#6-qa--questions-asked-during-learning)

---

## 1. What Does This Service Do

**Role:** The search engine of the RAG platform. It takes a text query, converts it to a vector, searches Azure Cognitive Search for the most relevant document chunks, deduplicates results, and returns them. Redis caches results so repeated queries are instant.

**Responsibilities:**
- Expose `POST /search` for backend-api to call
- Convert query text to a 384-dimensional vector using sentence-transformers
- Run hybrid search on Azure (keyword BM25 + vector similarity)
- Deduplicate identical chunks from results
- Cache results in Redis with TTL to avoid repeated Azure calls
- Return ranked list of relevant document chunks

**What it does NOT do:**
- Does not talk to Ollama (no LLM involvement here)
- Does not ingest or upload documents (that's ingestion-service)
- Does not answer questions — only finds relevant context

**Port:** `8002`

---

## 2. Folder Structure and File Responsibilities

```
services/retrieval-service/src/retrieval/
├── main.py                          # App factory + boot sequence (loads ML model once)
├── config.py                        # Reads .env, holds all settings
├── middleware/
│   └── correlation.py               # Stamps every request with a unique trace ID
├── routers/
│   └── search.py                    # POST /search and GET /health endpoints
├── services/
│   └── retrieval_service.py         # The brain — cache → embed → search → dedup
├── embedder/
│   └── sentence_transformer.py      # Converts text to 384-dim float vectors
├── providers/
│   └── azure_vector_store.py        # Talks to Azure Cognitive Search
└── cache/
    └── redis_cache.py               # Redis cache + NoOpCache fallback
```

**One-line summary per folder:**

| Folder | Job | Analogy |
|--------|-----|---------|
| `middleware/` | Stamps every request with a trace ID | Security guard at the door |
| `routers/` | Receives HTTP, returns HTTP, no logic | Receptionist |
| `services/` | Orchestrates the full search pipeline | Manager — tells everyone what to do |
| `embedder/` | Converts text to numbers (vectors) | Translator — English to math |
| `providers/` | Talks to Azure Search (external system) | Vendor call — goes outside the service |
| `cache/` | Remembers recent results | Short-term memory |
| `config.py` | One place for all settings | Settings panel |
| `main.py` | Boots everything at startup | Factory — assembles all pieces |

---

## 3. End-to-End Request Flow

```
backend-api sends: POST /search {"query": "What is a stock?", "top_k": 5}
         ↓
middleware/correlation.py
   Stamps request with X-Correlation-ID: "abc-123"
         ↓
routers/search.py
   Validates body using SearchQuery (Pydantic)
   Gets the RetrievalService instance (stored at startup)
   Calls svc.search("What is a stock?", 5)
         ↓
services/retrieval_service.py  ← THE BRAIN
   Step 1: Build cache key = SHA256("What is a stock?::all-MiniLM-L6-v2::5")
   Step 2: Check Redis → MISS (first time)
   Step 3: Call embedder → get [0.03, -0.12, 0.85, ...] (384 floats)
   Step 4: Call Azure Search with text + vector
   Step 5: Deduplicate results
   Step 6: Store in Redis for 300 seconds
   Step 7: Return list of chunks
         ↓
embedder/sentence_transformer.py
   "What is a stock?" → [0.03, -0.12, 0.85, ...]
   (CPU-bound work runs in thread pool, doesn't block the server)
         ↓
providers/azure_vector_store.py
   Sends: query text (BM25 keyword search) + query vector (similarity search)
   Azure compares query vector against all stored chunk vectors
   Returns top 5 most similar chunks
         ↓
cache/redis_cache.py
   Stores result under the SHA256 key with 300s TTL
         ↓
routers/search.py
   Returns {"results": [{content, score, page, document_id}, ...]}
         ↓
backend-api receives the chunks
```

**Second request (same query within 5 minutes):**
```
POST /search {"query": "What is a stock?", "top_k": 5}
         ↓
routers → services
         ↓
Redis → HIT ✓ → return immediately
(embedder and Azure Search never called)
```

---

## 4. Deep Dive — Each File Explained

### `main.py`

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = app.state.settings
    embedder = SentenceTransformerEmbedder(cfg.embedding_model)   # loads 90MB model
    store = AzureVectorStore(cfg.azure_search_endpoint, cfg.azure_search_key, cfg.azure_search_index)

    cache = NoOpCache()
    if cfg.redis_url:
        import redis.asyncio as aioredis
        client = aioredis.from_url(cfg.redis_url, decode_responses=True)
        cache = RedisCache(client=client, ttl=cfg.cache_ttl_seconds)

    svc = RetrievalService(embedder=embedder, vector_store=store, cache=cache)
    set_service(svc)
    yield  # server is running here

def create_app(settings=None) -> FastAPI:
    cfg = settings or RetrievalSettings()
    app = FastAPI(title="Retrieval Service", version="1.0.0", lifespan=lifespan)
    app.add_middleware(BaseHTTPMiddleware, dispatch=correlation_id_middleware)
    app.state.settings = cfg
    app.include_router(router)
    return app
```

**Why `lifespan` instead of creating everything per-request?**

The sentence-transformer model is 90MB and takes 3-5 seconds to load. If you loaded it for every request, your service would be unbearably slow. `lifespan` runs once at startup — model is loaded into memory and reused for every request.

**What does `yield` do in lifespan?**
```
everything before yield = startup code (runs once when server starts)
yield                   = server is running, handling requests
everything after yield  = shutdown code (runs once when server stops)
```

**What is `set_service(svc)`?**
Stores the built `RetrievalService` in a module-level variable in `routers/search.py`. This way the router can access it on every request without rebuilding it.

**Redis optional design:**
```python
cache = NoOpCache()           # default: always returns None (cache disabled)
if cfg.redis_url:             # only connect if REDIS_URL is set
    cache = RedisCache(...)   # real cache
```
This means the service works perfectly in development without Redis running. You only need Redis when you want caching.

---

### `config.py`

```python
class RetrievalSettings(BaseServiceSettings):
    service_name: str = "retrieval-service"
    azure_search_endpoint: str          # required — no default
    azure_search_key: str               # required — no default
    azure_search_index: str = "rag-index"
    embedding_model: str = "all-MiniLM-L6-v2"
    redis_url: Optional[str] = None     # optional — no cache if missing
    cache_ttl_seconds: int = 300        # 5 minutes default
```

`azure_search_endpoint` and `azure_search_key` have no defaults — the service will refuse to start if these aren't set in `.env`. Everything else has sensible defaults.

---

### `middleware/correlation.py`

```python
async def correlation_id_middleware(request: Request, call_next) -> Response:
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    set_correlation_id(correlation_id)
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = correlation_id
    return response
```

When backend-api calls retrieval-service, it forwards the same `X-Correlation-ID`. This means both services log the same ID for the same user request — making cross-service debugging possible.

---

### `routers/search.py`

```python
_service = None

def set_service(svc) -> None:
    global _service
    _service = svc

@router.post("/search")
async def search(query: SearchQuery, request: Request) -> JSONResponse:
    svc = _get_svc(request)
    results = await svc.search(query.query, query.top_k)
    return JSONResponse({"results": results})
```

**Why a module-level `_service` global?**
The `RetrievalService` holds the loaded ML model. You want exactly one instance shared across all requests. `set_service()` is called once at startup from `main.py` lifespan. Every request reuses that same instance.

This is different from `backend-api` which creates `ChatService` per request via `Depends()`. The difference: `ChatService` is lightweight (no ML model), so per-request is fine. `RetrievalService` holds a 90MB model — must be a singleton.

**`SearchQuery` validation:**
```python
class SearchQuery(BaseModel):
    query: str
    top_k: int = Field(default=10, ge=1, le=50)  # must be between 1 and 50
```
FastAPI automatically validates the request body. If `top_k=100` is sent, it rejects with HTTP 422 before reaching the service.

---

### `services/retrieval_service.py`

```python
def deduplicate(results: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for r in results:
        if r["content"] not in seen:
            seen.add(r["content"])
            out.append(r)
    return out

class RetrievalService:
    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        cache_key = self._cache.make_key(query, self._model_name, top_k)

        cached = await self._cache.get(cache_key)
        if cached is not None:
            return cached                      # fast path — skip everything else

        embedding = await self._embedder.embed_query(query)
        results = await self._store.search(query, embedding, top_k)
        deduped = deduplicate([r.model_dump() for r in results])

        await self._cache.set(cache_key, deduped)
        return deduped
```

**The search pipeline in order:**
1. Try cache first (cheapest)
2. Embed query (CPU cost — ML model)
3. Search Azure (network cost + Azure API cost)
4. Deduplicate
5. Store in cache
6. Return

**`r.model_dump()`:** Converts Pydantic `SearchResult` objects to plain dicts so they can be JSON-serialized and stored in Redis.

---

### `embedder/sentence_transformer.py`

```python
class SentenceTransformerEmbedder(EmbedderProvider):
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model = SentenceTransformer(model_name)  # loaded once in lifespan

    async def embed_query(self, text: str) -> list[float]:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, functools.partial(self._model.encode, [text], convert_to_numpy=True)
        )
        return result[0].tolist()
```

**Why `run_in_executor`?**
`model.encode()` is a synchronous CPU-heavy operation — it runs a neural network. If called directly in an `async def`, it blocks the entire server while calculating. No other requests can be handled during that time.

`run_in_executor` moves it to a thread pool — the event loop can process other requests while the embedding is computing in the background.

**What is `all-MiniLM-L6-v2`?**
A sentence-transformer model that produces 384-dimensional vectors. Chosen because:
- Small (90MB) — fast to load and run
- Good quality for semantic similarity
- Free, runs locally — no API calls needed

**Why `.tolist()`?**
`model.encode()` returns a numpy array. The rest of the codebase expects `list[float]`. `.tolist()` converts it. This conversion happens inside the embedder — no caller should call `.tolist()` again.

---

### `providers/azure_vector_store.py`

```python
class AzureVectorStore(VectorStoreProvider):
    async def search(self, query_text: str, query_embedding: list[float], top_k: int = 10) -> list[SearchResult]:
        vector_query = VectorizedQuery(
            vector=query_embedding, k_nearest_neighbors=top_k, fields="embedding"
        )

        def _search():
            return list(self._client.search(
                search_text=query_text,        # BM25 keyword search
                vector_queries=[vector_query], # vector similarity search
                select=["chunk_id", "content", "page", "document_id"],
                top=top_k,
            ))

        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, _search)
        ...
```

**Hybrid search — two signals combined:**
- `search_text=query_text` → BM25 keyword matching (classic full-text search, good for exact terms)
- `vector_queries=[vector_query]` → vector similarity (semantic understanding, finds related concepts)

Azure combines both scores to rank results. This beats pure keyword or pure vector search alone.

**Why `run_in_executor` here too?**
The Azure SDK's `search()` is synchronous. Same problem as embedder — wrapping in executor to avoid blocking the event loop.

**Why `upload()` raises `NotImplementedError`?**
This is the retrieval-service — it is read-only. Only the ingestion-service uploads to Azure. The split enforces that: if someone accidentally calls upload here, they get a clear error instead of corrupting data.

---

### `cache/redis_cache.py`

```python
class RedisCache:
    @staticmethod
    def make_key(query: str, model: str, top_k: int) -> str:
        raw = f"{query}::{model}::{top_k}"
        return "retrieval:" + hashlib.sha256(raw.encode()).hexdigest()

    async def get(self, key: str) -> Optional[list]:
        val = await self._client.get(key)
        return json.loads(val) if val else None

    async def set(self, key: str, value: list) -> None:
        await self._client.setex(key, self._ttl, json.dumps(value))

class NoOpCache:
    @staticmethod
    def make_key(...) -> str:
        return ""   # empty key

    async def get(self, key: str) -> None:
        return None   # always miss

    async def set(self, key: str, value: list) -> None:
        pass   # silently do nothing
```

**Why SHA256 for the key?**
The query string could be long ("Explain the concept of market capitalization and how it relates to stock prices"). Redis keys should be short. SHA256 produces a fixed 64-character hex string regardless of query length.

The key includes model name and top_k because:
- Same query + different model → different embeddings → different results → different cache entry
- Same query + different top_k → different number of results → different cache entry

**`NoOpCache` design pattern:**
Both `RedisCache` and `NoOpCache` have the same methods. The service calls `cache.get()` and `cache.set()` without knowing which one it has. This is the Null Object pattern — instead of checking `if cache is not None` everywhere, `NoOpCache` silently does nothing.

**Cache TTL (Time To Live):**
Default 300 seconds (5 minutes). After that, Redis automatically deletes the key. Next request goes back to Azure. This ensures cached results don't get stale forever.

---

## 5. Key Concepts Discussed

### How Vectors Work

Documents are stored in Azure as vectors during ingestion:
```
PDF chunk: "A stock is an equity instrument..."
                ↓  sentence-transformer encodes it
           [0.02, -0.14, 0.87, ...]   ← stored in Azure
```

At query time, the question is also converted to a vector:
```
Query: "What is a stock?"
                ↓
           [0.03, -0.12, 0.85, ...]
```

Azure computes mathematical similarity between the query vector and every stored chunk vector. Vectors that are close = semantically similar content.

```
query vector:    [0.03, -0.12, 0.85]
chunk 1 vector:  [0.02, -0.14, 0.87]  → similarity: 0.95 ✓  (about stocks)
chunk 2 vector:  [0.91,  0.44, 0.01]  → similarity: 0.12 ✗  (about something else)
```

### What Deduplication Means

Azure hybrid search (BM25 + vector) can return the same chunk twice — once from keyword matching and once from vector matching. Sending duplicates to the LLM wastes context and can confuse the answer.

```
Azure returns:
  "Stocks are equity instruments."   score: 0.95  (from vector search)
  "Stocks are equity instruments."   score: 0.88  (from keyword search) ← DUPLICATE
  "Stock markets allow trading..."   score: 0.81

After deduplication:
  "Stocks are equity instruments."   ← kept (first seen)
  "Stock markets allow trading..."   ← kept
```

The dedup logic uses a Python `set` for O(1) lookups — fast even with many results.

### Cache HIT vs MISS

```
MISS (first time query is seen):
  1. Redis → key not found
  2. Run sentence-transformer → get vector
  3. Call Azure Search → get results
  4. Store results in Redis
  5. Return results

HIT (same query, same top_k, within TTL):
  1. Redis → key found → return immediately
  (steps 2, 3, 4 completely skipped)
```

This matters because step 2 (embedding) takes ~50-100ms and step 3 (Azure) takes ~200-500ms. A cache hit goes from ~300ms to ~5ms.

### Why Retrieval Service Is Separate From Backend API

Single Responsibility Principle in practice:
- retrieval-service: "find relevant chunks" — could be used by any consumer
- backend-api: "answer questions using chunks + LLM"

If you want to build a second consumer (e.g. a document summarizer), it can call retrieval-service directly without going through backend-api. The retrieval logic doesn't change.

---

## 6. Q&A — Questions Asked During Learning

**Q: Where is Ollama involved in the retrieval-service?**

Ollama is not involved at all. The retrieval-service only finds relevant chunks — it has no concept of generating answers or calling an LLM. Ollama is exclusively in backend-api.

```
retrieval-service:  query → embedder → Azure → dedup → return chunks
backend-api:        chunks → Ollama → answer
```

**Q: Is "Call Azure → get chunks" happening in providers/?**

Yes. `providers/azure_vector_store.py` is exactly where the Azure Cognitive Search API is called. The `services/` layer calls `self._store.search()`, which delegates to the provider. The service itself never touches the Azure SDK directly.

**Q: What is deduplication?**

Removing identical chunks from Azure results before passing them to the LLM. Azure hybrid search can return the same text chunk twice (once from BM25, once from vector). Dedup ensures each unique chunk appears only once in the context sent to Ollama.

**Q: In a cache HIT, does it still call Azure?**

No. That's the entire point of caching. On a HIT, the stored result from Redis is returned immediately — the embedder, Azure, and deduplication steps are all skipped completely.

**Q: How does the router know about the RetrievalService? There is no import.**

Through the `set_service()` function. At startup, `main.py` lifespan builds the `RetrievalService` and calls `set_service(svc)` which stores it in a module-level `_service` variable inside `routers/search.py`. Every request then calls `_get_svc()` which returns that stored instance.

This is different from backend-api which uses `Depends()` to create a new `ChatService` per request. The reason: `RetrievalService` holds the loaded ML model (90MB) — it must be a singleton. `ChatService` is lightweight — per-request is fine.

**Q: If we are already getting vectors from the query, what is the point of Ollama?**

Azure finds text chunks that are semantically similar to the question — but they are raw paragraphs from your PDF, not an answer. Ollama reads those paragraphs and synthesizes a coherent, human-readable answer.

```
Azure returns:  "A stock is an equity instrument representing ownership in a company..."
                "Common stocks provide voting rights to shareholders..."
                "Stock prices are determined by supply and demand..."

Ollama reads all three and writes:
                "A stock represents ownership in a company. Stockholders hold common
                 or preferred shares, with common shares typically providing voting
                 rights. Prices are set by market supply and demand."
```

Azure finds the right pages. Ollama explains them.

**Q: Can this be called fine-tuning?**

No. RAG and fine-tuning are fundamentally different:
- Fine-tuning: permanently changes the model's weights through training. The knowledge is baked in.
- RAG: the model never changes. Relevant documents are handed to it at query time.

RAG is giving the model the right reference material before answering. Fine-tuning is teaching the model to have that knowledge permanently. RAG is cheaper, updatable (re-ingest new PDFs), and produces more verifiable answers because the source context is explicit.
