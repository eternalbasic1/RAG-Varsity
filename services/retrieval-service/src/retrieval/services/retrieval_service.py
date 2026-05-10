from typing import Any


def deduplicate(results: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for r in results:
        if r["content"] not in seen:
            seen.add(r["content"])
            out.append(r)
    return out


class RetrievalService:
    def __init__(self, embedder: Any, vector_store: Any, cache: Any, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._embedder = embedder
        self._store = vector_store
        self._cache = cache
        self._model_name = model_name

    async def search(self, query: str, top_k: int = 10) -> list[dict]:
        cache_key = self._cache.make_key(query, self._model_name, top_k)

        if cache_key:
            cached = await self._cache.get(cache_key)
            if cached is not None:
                return cached

        embedding = await self._embedder.embed_query(query)
        results = await self._store.search(query, embedding, top_k)
        deduped = deduplicate([r.model_dump() for r in results])

        if cache_key:
            await self._cache.set(cache_key, deduped)

        return deduped
