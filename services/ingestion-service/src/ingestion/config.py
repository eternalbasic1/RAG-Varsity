from shared_utils.config import BaseServiceSettings


class IngestionSettings(BaseServiceSettings):
    service_name: str = "ingestion-service"
    azure_search_endpoint: str
    azure_search_key: str
    azure_search_index: str = "rag-index"
    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 500
    overlap: int = 100
    enable_table_extraction: bool = True
