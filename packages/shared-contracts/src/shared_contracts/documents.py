from __future__ import annotations
from enum import Enum
from typing import List, Optional
import uuid
from pydantic import BaseModel, Field, field_validator

class ProcessingStage(str, Enum):
    UPLOADED = "uploaded"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"

class DocumentChunk(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    content: str
    page: int
    document_id: str
    embedding: Optional[List[float]] = None

    @field_validator("content")
    @classmethod
    def content_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("content must not be empty")
        return v

class IngestionJob(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    filename: str
    stage: ProcessingStage = ProcessingStage.UPLOADED
    error: Optional[str] = None
    chunks_count: Optional[int] = None
