from typing import List

from sentence_transformers import SentenceTransformer
from shared_contracts.interfaces import EmbedderProvider


class SentenceTransformerEmbedder(EmbedderProvider):
    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model = SentenceTransformer(model_name)

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        return self._model.encode(texts, convert_to_numpy=True).tolist()

    async def embed_query(self, text: str) -> List[float]:
        return self._model.encode([text], convert_to_numpy=True)[0].tolist()
