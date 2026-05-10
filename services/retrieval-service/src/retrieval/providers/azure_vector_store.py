import asyncio
import functools
from typing import List

from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from azure.core.credentials import AzureKeyCredential

from shared_contracts.interfaces import VectorStoreProvider
from shared_contracts.documents import DocumentChunk
from shared_contracts.search import SearchResult


class AzureVectorStore(VectorStoreProvider):
    def __init__(self, endpoint: str, key: str, index: str) -> None:
        self._client = SearchClient(
            endpoint=endpoint,
            index_name=index,
            credential=AzureKeyCredential(key),
        )

    async def upload(self, chunks: list[DocumentChunk]) -> None:
        raise NotImplementedError("Retrieval store is read-only — use ingestion-service to upload")

    async def search(
        self, query_text: str, query_embedding: list[float], top_k: int = 10
    ) -> list[SearchResult]:
        vector_query = VectorizedQuery(
            vector=query_embedding, k_nearest_neighbors=top_k, fields="embedding"
        )

        def _search():
            return list(self._client.search(
                search_text=query_text,
                vector_queries=[vector_query],
                select=["chunk_id", "content", "page", "document_id"],
                top=top_k,
            ))

        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, _search)

        return [
            SearchResult(
                chunk_id=r.get("chunk_id", r.get("id", "")),
                content=r["content"],
                score=r.get("@search.score", 0.0),
                document_id=r.get("document_id", ""),
                page=r.get("page", 0),
            )
            for r in results
        ]
