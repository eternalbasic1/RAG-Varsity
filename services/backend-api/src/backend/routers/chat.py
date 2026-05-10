from fastapi import APIRouter, Depends, HTTPException
from shared_contracts import ChatRequest, ChatResponse
from ..services.chat_service import ChatService
from ..config import BackendSettings
from ..providers.ollama_llm import OllamaLLMProvider
from ..clients.retrieval_client import HttpRetrievalClient
from functools import lru_cache

router = APIRouter(tags=["chat"])

@lru_cache(maxsize=1)
def _get_settings() -> BackendSettings:
    return BackendSettings()

def get_chat_service() -> ChatService:
    settings = _get_settings()
    return ChatService(
        retrieval=HttpRetrievalClient(settings.retrieval_service_url),
        llm=OllamaLLMProvider(settings.ollama_host, settings.ollama_model),
        query_split_enabled=settings.query_split_enabled,
        query_split_delimiter=settings.query_split_delimiter,
    )

@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    service: ChatService = Depends(get_chat_service), #We could have add this inside function but just to make tests easier so that we can make mockfunction to return directly without HTTPCalls
) -> ChatResponse:
    try:
        return await service.ask(request.question)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
