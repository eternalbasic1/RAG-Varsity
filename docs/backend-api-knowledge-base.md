# Backend API Service — Knowledge Base

Everything about the backend-api service: what it does, how it's structured, and all concepts discussed during the learning session.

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

**Role:** The user-facing gateway of the RAG platform. It receives a question from the user, fetches relevant document chunks from the retrieval-service, and passes them to Ollama (LLM) to generate a coherent answer.

**Responsibilities:**
- Expose `POST /chat` for users to ask questions
- Split complex queries (e.g. "What is a stock and what is a bond?") into sub-queries
- Call retrieval-service to get relevant document chunks
- Deduplicate chunks before sending to LLM
- Call Ollama with a system prompt + context + question
- Return the generated answer to the user

**What it does NOT do:**
- Does not talk to Azure Search directly
- Does not do embeddings
- Does not store or index any documents

**Port:** `8000`

---

## 2. Folder Structure and File Responsibilities

```
services/backend-api/src/backend/
├── main.py                      # App factory — wires everything together
├── config.py                    # Reads .env, holds all settings
├── middleware/
│   └── correlation.py           # Stamps every request with a unique trace ID
├── routers/
│   ├── chat.py                  # POST /chat endpoint
│   └── health.py                # GET /health, GET /ready endpoints
├── services/
│   └── chat_service.py          # The brain — orchestrates retrieval + LLM
├── clients/
│   └── retrieval_client.py      # HTTP bridge to retrieval-service
└── providers/
    └── ollama_llm.py            # Calls Ollama LLM to generate answers
```

**One-line summary per folder:**

| Folder | Job |
|--------|-----|
| `middleware/` | Runs before every request — stamps it with a correlation ID |
| `routers/` | HTTP entry points — receive request, return response, no business logic |
| `services/` | Business logic — decides what to do with the request |
| `clients/` | Outbound HTTP calls to other services (retrieval-service) |
| `providers/` | Outbound calls to external tools (Ollama LLM) |
| `config.py` | One place for all configuration, reads from `.env` |
| `main.py` | Assembles everything into a running FastAPI app |

---

## 3. End-to-End Request Flow

```
User sends: POST /chat {"question": "What is a stock?"}
         ↓
middleware/correlation.py
   Checks for X-Correlation-ID header
   If missing → generates a new UUID
   Attaches to logs and response headers
         ↓
routers/chat.py
   Validates request body using ChatRequest (Pydantic)
   Calls get_chat_service() via Depends()
   Calls service.ask("What is a stock?")
         ↓
services/chat_service.py  ← THE BRAIN
   1. Check if query contains " and " → split into sub-queries
      "What is a stock and what is a bond?" → ["What is a stock?", "what is a bond?"]
   2. For each sub-query → call retrieval-service
   3. Combine all results, deduplicate identical chunks
   4. Build context string from unique chunks
   5. Call Ollama with system prompt + context + question
         ↓
clients/retrieval_client.py
   HTTP POST → retrieval-service:8002/search
   {"query": "What is a stock?", "top_k": 10}
   ← returns list of relevant document chunks
         ↓
providers/ollama_llm.py
   Sends to Ollama:
     system: "Answer ONLY using the context below..."
     context: [the chunks from retrieval-service]
     question: "What is a stock?"
   ← Ollama generates a grounded answer
         ↓
routers/chat.py
   Returns ChatResponse {"answer": "...", "chunks_used": [...]}
         ↓
User receives the answer
```

---

## 4. Deep Dive — Each File Explained

### `main.py`

```python
def create_app(settings: BackendSettings | None = None) -> FastAPI:
    cfg = settings or BackendSettings()
    configure_logging(level=cfg.log_level)
    app = FastAPI(title="Backend API", version="1.0.0")
    app.add_middleware(BaseHTTPMiddleware, dispatch=correlation_id_middleware)
    app.add_middleware(CORSMiddleware, allow_origins=cfg.cors_origins, ...)
    app.include_router(health.router)
    app.include_router(chat.router)
    app.state.settings = cfg
    return app
```

**Why a factory function (`create_app`) instead of just `app = FastAPI()`?**
- Tests call `create_app()` to get a fresh app each time — no shared state between tests
- Settings can be injected: `create_app(settings=test_settings)` — no `.env` file needed in tests
- If you do `app = FastAPI()` at module level, every import of that module shares the same app instance

**Middleware order matters:**
```
Request →  correlation_id_middleware  →  CORSMiddleware  →  routes
Response ← correlation_id_middleware  ← CORSMiddleware  ← routes
```
Middlewares run in reverse registration order for responses. Correlation is outermost so it tags every response including CORS errors.

**`BaseHTTPMiddleware` vs `CORSMiddleware`:**
- `BaseHTTPMiddleware` is from Starlette (the framework FastAPI is built on top of) — it's a generic wrapper for writing custom middleware as a function
- `CORSMiddleware` is also from Starlette, built specifically for handling CORS headers
- Both are part of the Starlette/FastAPI ecosystem, not third-party packages

---

### `config.py`

```python
class BackendSettings(BaseServiceSettings):
    service_name: str = "backend-api"
    retrieval_service_url: str = "http://localhost:8002"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "mistral"
    cors_origins: list[str] = ["*"]
    query_split_enabled: bool = True
    query_split_delimiter: str = " and "
```

Inherits from `BaseServiceSettings` (in shared-utils) which reads from `.env` automatically via pydantic-settings.

All values have defaults so the service starts without a `.env` file in development. In production you'd override via environment variables in Docker Compose or Kubernetes.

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

**What is a Correlation ID?**
A unique identifier attached to a single request that flows through all services.

```
User → backend-api  X-Correlation-ID: "abc-123"
     → retrieval-service  X-Correlation-ID: "abc-123"  (forwarded)
     → logs in both services show "abc-123"
```

If something breaks, you search logs for "abc-123" and see the full journey across services.

**Is it always the same for a user?** No. It's generated fresh per request. Same user making two calls gets two different correlation IDs. It identifies a single request, not a user session.

---

### `routers/chat.py`

```python
@lru_cache(maxsize=1)
def _get_settings() -> BackendSettings:
    return BackendSettings()

def get_chat_service() -> ChatService:
    settings = _get_settings()
    return ChatService(
        retrieval=HttpRetrievalClient(settings.retrieval_service_url),
        llm=OllamaLLMProvider(settings.ollama_host, settings.ollama_model),
        ...
    )

@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    try:
        return await service.ask(request.question)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
```

**What is `Depends(get_chat_service)`?**
FastAPI's Dependency Injection system. Instead of creating `ChatService` inside the function (which couples the route to implementation), we declare "I need a ChatService — FastAPI, please call `get_chat_service()` and give me the result."

In tests, you override `get_chat_service` with a mock:
```python
app.dependency_overrides[get_chat_service] = lambda: mock_service
```
The route never changes — the test just swaps what gets injected.

**`response_model=ChatResponse`:** FastAPI uses this to:
1. Validate the response shape before sending
2. Auto-generate API docs (Swagger UI at `/docs`)
3. Strip any extra fields not in the model

**Error handling — why 503?**
`RuntimeError` from `OllamaLLMProvider` means Ollama is unreachable. HTTP 503 = "Service Unavailable" — the correct status code when a downstream dependency is down.

---

### `routers/health.py`

```python
@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}

@router.get("/ready")
async def ready() -> dict:
    return {"status": "ready"}
```

Two endpoints intentionally:
- `/health` — "Is the process alive?" (liveness probe in Kubernetes)
- `/ready` — "Is the service ready to handle traffic?" (readiness probe — could check DB connections, model loaded, etc.)

---

### `services/chat_service.py`

```python
class ChatService:
    def __init__(self, retrieval, llm, query_split_enabled, query_split_delimiter):
        ...

    async def ask(self, question: str, top_k: int = 10) -> ChatResponse:
        # 1. Split query if contains delimiter
        sub_queries = [q.strip() for q in question.split(" and ")] if split_enabled else [question]

        # 2. Retrieve chunks for each sub-query
        all_results = []
        for query in sub_queries:
            results = await self._retrieval.search(query=query, top_k=top_k)
            all_results.extend(results)

        # 3. Deduplicate
        seen = set()
        chunks = []
        for r in all_results:
            if r["content"] not in seen:
                seen.add(r["content"])
                chunks.append(r["content"])

        # 4. Build context and call LLM
        context = "\n\n".join(chunks)
        answer = await self._llm.complete(system_prompt=_SYSTEM_PROMPT, user_prompt=...)
        return ChatResponse(answer=answer, chunks_used=chunks)
```

**Why query splitting?**
"What is a stock and what is a bond?" is two questions. Sending it as one query to Azure Search gets mediocre results because the embedding tries to represent both. Splitting gives each sub-query a focused embedding → better retrieval for each topic.

**The system prompt:**
```python
_SYSTEM_PROMPT = (
    "You are a precise assistant. Answer questions using ONLY the provided context. "
    "If the answer is not in the context, reply: 'I don't know based on the provided context.'"
)
```
This is critical — it stops Ollama from making things up. Without it, Ollama would answer from its training data (which may be wrong or outdated) instead of your documents.

---

### `clients/retrieval_client.py`

```python
class RetrievalClientProtocol(Protocol):
    async def search(self, query: str, top_k: int = 10) -> List[dict]: ...

class HttpRetrievalClient:
    async def search(self, query: str, top_k: int = 10) -> List[dict]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(f"{self._base_url}/search", json={"query": query, "top_k": top_k})
            resp.raise_for_status()
            return resp.json()["results"]
```

**Why two classes?**

`RetrievalClientProtocol` is a contract — it defines the shape. `HttpRetrievalClient` is the real implementation.

In tests, you pass a mock that satisfies the protocol without making real HTTP calls:
```python
mock_retrieval = AsyncMock()
mock_retrieval.search.return_value = [{"content": "stocks are equity", ...}]
svc = ChatService(retrieval=mock_retrieval, llm=mock_llm)
```
`ChatService` doesn't care if it's a real HTTP client or a mock — as long as it has a `search()` method.

**Protocol vs ABC:**
- ABC requires explicit inheritance: `class MyClient(EmbedderProvider)`
- Protocol uses structural typing: if your class has the right methods, it qualifies automatically — no inheritance needed

**httpx vs requests:**
- `requests` is synchronous — blocks the whole server while waiting for the network response
- `httpx` is async — the server can handle other requests while waiting
- In a FastAPI async app, always use async HTTP clients

**`raise_for_status()`:** If retrieval-service returns HTTP 500, this raises an exception immediately instead of silently returning broken data.

**Two exception types:**
```python
except httpx.HTTPStatusError:    # got a response, but it was 4xx/5xx
except httpx.TransportError:     # couldn't even connect (service is down)
```
Both become `RuntimeError` which the router catches and converts to HTTP 503.

---

### `providers/ollama_llm.py`

```python
class OllamaLLMProvider(LLMProvider):
    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        response = await self._client.chat(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        return response["message"]["content"]
```

Sends two messages to Ollama:
- `system` — the rules ("answer only from context")
- `user` — the actual content (chunks + question)

Ollama processes both and returns a single string answer.

Wrapped in `try/except` — any failure raises `RuntimeError("LLM unavailable: ...")` which propagates up to the router and becomes HTTP 503.

---

## 5. Key Concepts Discussed

### RAG Pattern (Retrieval Augmented Generation)

```
Without RAG:  User question → Ollama → answer (from training data, may hallucinate)
With RAG:     User question → Azure Search → relevant chunks → Ollama → grounded answer
```

Three steps:
1. **Ingest:** Store documents as vectors in Azure (ingestion-service)
2. **Retrieve:** Find relevant chunks for the question (retrieval-service)
3. **Generate:** Give chunks + question to LLM, get coherent answer (backend-api)

### RAG vs Fine-tuning

| | RAG | Fine-tuning |
|---|---|---|
| Model changes? | No, never | Yes, permanently |
| Data updates? | Re-ingest the PDF | Retrain the model |
| Cost | Low | Very high (GPU training) |
| Hallucination risk | Lower (grounded in context) | Still possible |
| Good for | Q&A over your documents | Teaching new skills/style |

**Analogy:** RAG is giving a doctor the latest research paper before a consultation. Fine-tuning is sending the doctor back to medical school.

### top_k Retrieval

`top_k` controls how many chunks Azure returns. Default is 10.

```
Azure returns 10 chunks
      ↓
deduplication removes identical ones
      ↓
remaining chunks all sent as context to Ollama
```

Ollama reads all of them to generate the answer. The better the chunks, the better the answer.

### Why Vectors?

Text can't be compared mathematically. Vectors can.

```
"What is a stock?"     → [0.03, -0.12, 0.85, ...]   (query vector)
"A stock is equity..." → [0.02, -0.14, 0.87, ...]   (chunk vector, very similar)
"Today's weather..."   → [0.91,  0.44, 0.01, ...]   (chunk vector, very different)
```

Azure computes similarity between the query vector and all chunk vectors, returns the closest ones.

---

## 6. Q&A — Questions Asked During Learning

**Q: What is `@router.post("/chat", response_model=ChatResponse)`?**

`@router.post` is a decorator — it registers the function below it as the handler for `POST /chat`. `response_model=ChatResponse` tells FastAPI to validate the return value and use `ChatResponse` to generate Swagger docs.

**Q: Is the Correlation ID always the same for a user?**

No. It's generated fresh per request. If the same user makes 5 requests, they get 5 different correlation IDs. It tracks a single request journey, not a user session.

**Q: Are `CORSMiddleware` and `BaseHTTPMiddleware` part of FastAPI?**

They're part of Starlette, which FastAPI is built on top of. FastAPI adds the routing and Pydantic validation layer on top of Starlette's HTTP handling. So technically Starlette, but installed automatically when you install FastAPI.

**Q: What does `Depends(get_chat_service)` actually do?**

FastAPI calls `get_chat_service()` before the route function runs, and passes its return value as the `service` argument. This is Dependency Injection — the route declares what it needs, FastAPI provides it. Makes testing easy because you can override what gets injected.

**Q: Why does `ChatService` split queries on " and "?**

"What is a stock and what is a bond?" is two different questions. One combined embedding gives mediocre retrieval for both. Splitting into two queries gives focused embeddings → better chunk retrieval for each topic separately.

**Q: Where does Ollama fit in the whole flow?**

Ollama is only in backend-api. The retrieval-service knows nothing about Ollama. The flow is:
```
retrieval-service → finds relevant text chunks (no LLM involved)
backend-api       → hands chunks to Ollama → Ollama writes the answer
```

**Q: Is RAG the same as fine-tuning?**

No. RAG never changes the model. You just give the model the right pages to read before answering. Fine-tuning permanently changes the model's weights by training it on your data — expensive, slow, and requires GPUs.
