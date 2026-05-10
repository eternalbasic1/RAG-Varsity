import asyncio
import functools
from typing import List

from sentence_transformers import SentenceTransformer
from shared_contracts.interfaces import EmbedderProvider


class SentenceTransformerEmbedder(EmbedderProvider):
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model = SentenceTransformer(model_name)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, functools.partial(self._model.encode, texts, convert_to_numpy=True)
        )
        return result.tolist()

    async def embed_query(self, text: str) -> list[float]:
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, functools.partial(self._model.encode, [text], convert_to_numpy=True)
        )
        return result[0].tolist()
