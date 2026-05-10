from shared_utils.config import BaseServiceSettings

class BackendSettings(BaseServiceSettings):
    service_name: str = "backend-api"
    # environment is NOT re-declared here — inherits Literal constraint from parent
    retrieval_service_url: str = "http://localhost:8002"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "mistral"
    cors_origins: list[str] = ["*"]
    query_split_enabled: bool = True
    query_split_delimiter: str = " and "
