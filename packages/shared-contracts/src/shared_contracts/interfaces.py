from abc import ABC, abstractmethod
from typing import List
from .documents import DocumentChunk
from .search import SearchResult

class VectorStoreProvider(ABC):
    @abstractmethod
    async def upload(self, chunks: List[DocumentChunk]) -> None: ...

    @abstractmethod
    async def search(
        self, query_text: str, query_embedding: List[float], top_k: int = 10
    ) -> List[SearchResult]: ...

class EmbedderProvider(ABC):
    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]: ...

    @abstractmethod
    async def embed_query(self, text: str) -> List[float]: ...

class LLMProvider(ABC):
    @abstractmethod
    async def complete(self, system_prompt: str, user_prompt: str) -> str: ...
