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

    async def upload(self, chunks: List[DocumentChunk]) -> None:
        docs = [
            {
                "id": c.id,
                "content": c.content,
                "embedding": c.embedding,
                "page": c.page,
                "document_id": c.document_id,
            }
            for c in chunks
        ]
        self._client.merge_or_upload_documents(documents=docs)

    async def search(
        self,
        query_text: str,
        query_embedding: List[float],
        top_k: int = 10,
    ) -> List[SearchResult]:
        raise NotImplementedError("Use retrieval-service for search operations")
