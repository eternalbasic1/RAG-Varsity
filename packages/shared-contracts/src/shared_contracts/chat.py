from pydantic import BaseModel, Field
from typing import List

class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

class ChatResponse(BaseModel):
    answer: str
    chunks_used: List[str] = []
