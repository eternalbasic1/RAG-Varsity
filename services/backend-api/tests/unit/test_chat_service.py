import pytest
from unittest.mock import AsyncMock

async def test_ollama_returns_content():
    from backend.providers.ollama_llm import OllamaLLMProvider
    provider = OllamaLLMProvider(host="http://localhost:11434", model="mistral")
    provider._client = AsyncMock()
    provider._client.chat.return_value = {"message": {"content": "42 is the answer."}}
    result = await provider.complete("system", "user question")
    assert result == "42 is the answer."

async def test_ollama_wraps_connection_error():
    from backend.providers.ollama_llm import OllamaLLMProvider
    provider = OllamaLLMProvider(host="http://localhost:11434", model="mistral")
    provider._client = AsyncMock()
    provider._client.chat.side_effect = ConnectionError("refused")
    with pytest.raises(RuntimeError, match="LLM unavailable"):
        await provider.complete("s", "u")


from shared_contracts import ChatResponse

async def test_chat_returns_response():
    from backend.services.chat_service import ChatService
    mock_retrieval = AsyncMock()
    mock_retrieval.search.return_value = [
        {"content": "stocks are equity", "score": 0.9, "document_id": "d1", "page": 1, "chunk_id": "c1"}
    ]
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "Stocks are equity instruments."

    svc = ChatService(retrieval=mock_retrieval, llm=mock_llm)
    result = await svc.ask("What is a stock?")

    assert isinstance(result, ChatResponse)
    assert result.answer == "Stocks are equity instruments."
    assert len(result.chunks_used) == 1
    assert result.chunks_used[0] == "stocks are equity"

async def test_chat_deduplicates_chunks():
    from backend.services.chat_service import ChatService
    mock_retrieval = AsyncMock()
    mock_retrieval.search.return_value = [
        {"content": "dupe", "score": 0.9, "document_id": "d", "page": 1, "chunk_id": "c1"},
        {"content": "dupe", "score": 0.8, "document_id": "d", "page": 1, "chunk_id": "c2"},
        {"content": "unique", "score": 0.7, "document_id": "d", "page": 2, "chunk_id": "c3"},
    ]
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "ok"

    svc = ChatService(retrieval=mock_retrieval, llm=mock_llm)
    result = await svc.ask("q")
    assert len(result.chunks_used) == 2

async def test_chat_passes_context_to_llm():
    from backend.services.chat_service import ChatService
    mock_retrieval = AsyncMock()
    mock_retrieval.search.return_value = [
        {"content": "relevant context here", "score": 0.9, "document_id": "d", "page": 1, "chunk_id": "c1"}
    ]
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "answer"

    svc = ChatService(retrieval=mock_retrieval, llm=mock_llm)
    await svc.ask("my question")

    # Verify LLM was called with context in the user_prompt
    call_kwargs = mock_llm.complete.call_args
    user_prompt = call_kwargs.kwargs.get("user_prompt") or call_kwargs.args[1]
    assert "relevant context here" in user_prompt
    assert "my question" in user_prompt

async def test_chat_splits_query_on_and():
    from backend.services.chat_service import ChatService
    mock_retrieval = AsyncMock()
    mock_retrieval.search.return_value = [
        {"content": "result 1", "score": 0.9, "document_id": "d", "page": 1, "chunk_id": "c1"}
    ]
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = "answer"

    svc = ChatService(retrieval=mock_retrieval, llm=mock_llm, query_split_enabled=True, query_split_delimiter=" and ")
    await svc.ask("stocks and bonds")

    # Should have been called twice — once for "stocks", once for "bonds"
    assert mock_retrieval.search.call_count == 2
