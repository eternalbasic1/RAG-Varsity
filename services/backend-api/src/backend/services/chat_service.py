from typing import List
from shared_contracts import ChatResponse
from shared_contracts.interfaces import LLMProvider
from ..clients.retrieval_client import RetrievalClientProtocol

_SYSTEM_PROMPT = (
    "You are a precise assistant. Answer questions using ONLY the provided context. "
    "If the answer is not in the context, reply: "
    "'I don't know based on the provided context.'"
)

def _build_user_prompt(context: str, question: str) -> str:
    return f"Context:\n{context}\n\nQuestion: {question}"

class ChatService:
    def __init__(
        self,
        retrieval: RetrievalClientProtocol,
        llm: LLMProvider,
        query_split_enabled: bool = True,
        query_split_delimiter: str = " and ",
    ) -> None:
        self._retrieval = retrieval
        self._llm = llm
        self._split_enabled = query_split_enabled
        self._split_delimiter = query_split_delimiter

    async def ask(self, question: str, top_k: int = 10) -> ChatResponse:
        sub_queries = (
            [q.strip() for q in question.split(self._split_delimiter) if q.strip()]
            if self._split_enabled and self._split_delimiter in question
            else [question]
        )

        all_results: list[dict] = []
        for query in sub_queries:
            results = await self._retrieval.search(query=query, top_k=top_k)
            all_results.extend(results)

        seen: set[str] = set()
        chunks: List[str] = []
        for r in all_results:
            c = r["content"]
            if c not in seen:
                seen.add(c)
                chunks.append(c)

        context = "\n\n".join(chunks)
        answer = await self._llm.complete(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=_build_user_prompt(context, question),
        )
        return ChatResponse(answer=answer, chunks_used=chunks)
