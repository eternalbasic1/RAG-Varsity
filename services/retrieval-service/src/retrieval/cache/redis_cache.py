import hashlib
import json
from typing import Any, Optional


class RedisCache:
    def __init__(self, client: Any, ttl: int = 300) -> None:
        self._client = client
        self._ttl = ttl

    @staticmethod
    def make_key(query: str, model: str, top_k: int) -> str:
        raw = f"{query}::{model}::{top_k}"
        return "retrieval:" + hashlib.sha256(raw.encode()).hexdigest()

    async def get(self, key: str) -> Optional[list]:
        val = await self._client.get(key)
        if val is None:
            return None
        return json.loads(val)

    async def set(self, key: str, value: list) -> None:
        await self._client.setex(key, self._ttl, json.dumps(value))


class NoOpCache:
    @staticmethod
    def make_key(query: str, model: str, top_k: int) -> str:
        return ""

    async def get(self, key: str) -> None:
        return None

    async def set(self, key: str, value: list) -> None:
        pass
