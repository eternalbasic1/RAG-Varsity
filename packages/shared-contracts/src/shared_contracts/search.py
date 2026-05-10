from pydantic import BaseModel, ConfigDict, Field

class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1)
    top_k: int = Field(default=10, ge=1, le=50)
    use_cache: bool = True

class SearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    content: str
    score: float = Field(ge=0.0)
    document_id: str
    page: int = Field(ge=0)
