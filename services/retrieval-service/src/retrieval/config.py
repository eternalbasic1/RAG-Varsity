from typing import Optional
from shared_utils.config import BaseServiceSettings


class RetrievalSettings(BaseServiceSettings):
    service_name: str = "retrieval-service"
    azure_search_endpoint: str
    azure_search_key: str
    azure_search_index: str = "rag-index"
    embedding_model: str = "all-MiniLM-L6-v2"
    redis_url: Optional[str] = None
    cache_ttl_seconds: int = 300
