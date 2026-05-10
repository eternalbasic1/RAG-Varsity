import asyncio
import functools
from typing import List

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient

from shared_contracts.documents import DocumentChunk
from shared_contracts.interfaces import VectorStoreProvider
from shared_contracts.search import SearchResult


class AzureVectorStore(VectorStoreProvider):
    def __init__(self, endpoint: str, key: str, index: str) -> None:
        self._client = SearchClient(
            endpoint=endpoint,
            index_name=index,
            credential=AzureKeyCredential(key),
        )

    async def upload(self, chunks: list[DocumentChunk]) -> None:
        docs = [
            {
                "chunk_id": c.id,
                "content": c.content,
                "embedding": c.embedding,
                "page": c.page,
                "document_id": c.document_id,
            }
            for c in chunks
        ]
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None, functools.partial(self._client.merge_or_upload_documents, documents=docs)
        )

    async def search(
        self,
        query_text: str,
        query_embedding: list[float],
        top_k: int = 10,
    ) -> list[SearchResult]:
        raise NotImplementedError("Ingestion store is write-only — use retrieval-service for search")
