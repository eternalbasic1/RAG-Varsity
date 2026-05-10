from fastapi import APIRouter, Depends
from shared_contracts import ChatRequest, ChatResponse
from ..services.chat_service import ChatService
from ..config import BackendSettings
from ..providers.ollama_llm import OllamaLLMProvider
from ..clients.retrieval_client import HttpRetrievalClient

router = APIRouter(tags=["chat"])

def get_chat_service() -> ChatService:
    settings = BackendSettings()
    return ChatService(
        retrieval=HttpRetrievalClient(settings.retrieval_service_url),
        llm=OllamaLLMProvider(settings.ollama_host, settings.ollama_model),
    )

@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    return await service.ask(request.question)
