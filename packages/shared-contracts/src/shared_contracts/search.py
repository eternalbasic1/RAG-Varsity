from pydantic import BaseModel, Field

class SearchQuery(BaseModel):
    query: str
    top_k: int = Field(default=10, ge=1, le=50)
    use_cache: bool = True

class SearchResult(BaseModel):
    content: str
    score: float
    document_id: str
    page: int
