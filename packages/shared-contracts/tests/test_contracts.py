import pytest
from shared_contracts.documents import DocumentChunk, IngestionJob, ProcessingStage
from shared_contracts.search import SearchQuery, SearchResult
from shared_contracts.chat import ChatRequest, ChatResponse
from shared_contracts.interfaces import VectorStoreProvider, EmbedderProvider, LLMProvider


def test_chunk_generates_uuid():
    chunk = DocumentChunk(content="hello", page=1, document_id="doc-1")
    assert len(chunk.id) == 36  # uuid4

def test_chunk_embedding_optional():
    chunk = DocumentChunk(content="x", page=1, document_id="d")
    assert chunk.embedding is None

def test_chunk_rejects_empty_content():
    with pytest.raises(Exception):
        DocumentChunk(content="", page=1, document_id="d")

def test_ingestion_job_default_stage():
    job = IngestionJob(filename="test.pdf")
    assert job.stage == ProcessingStage.UPLOADED
    assert job.chunks_count is None

def test_search_query_default_top_k():
    q = SearchQuery(query="test")
    assert q.top_k == 10

def test_search_result_fields():
    r = SearchResult(content="ctx", score=0.9, document_id="d", page=1, chunk_id="chunk-1")
    assert r.score == 0.9
    assert r.chunk_id == "chunk-1"

def test_chat_request_required_question():
    with pytest.raises(Exception):
        ChatRequest()  # question required

def test_chat_request_validates_length():
    with pytest.raises(Exception):
        ChatRequest(question="")  # min_length=1

def test_interfaces_are_abstract():
    with pytest.raises(TypeError):
        VectorStoreProvider()

def test_can_implement_vector_store():
    class Fake(VectorStoreProvider):
        async def upload(self, chunks): pass
        async def search(self, query_text, query_embedding, top_k=10): return []
    assert isinstance(Fake(), VectorStoreProvider)
