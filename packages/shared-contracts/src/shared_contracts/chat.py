from pydantic import BaseModel, ConfigDict, Field
from typing import List

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2000)

class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    chunks_used: List[str] = []
