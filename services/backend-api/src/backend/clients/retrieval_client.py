from typing import Protocol, List
import httpx

class RetrievalClientProtocol(Protocol):
    async def search(self, query: str, top_k: int = 10) -> List[dict]: ...

class HttpRetrievalClient:
    def __init__(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    async def search(self, query: str, top_k: int = 10) -> List[dict]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{self._base_url}/search",
                    json={"query": query, "top_k": top_k},
                )
                resp.raise_for_status()
                return resp.json()["results"]
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Retrieval service error: {e.response.status_code}") from e
        except httpx.TransportError as e:
            raise RuntimeError(f"Retrieval service unavailable: {e}") from e
