import ollama
from shared_contracts.interfaces import LLMProvider

class OllamaLLMProvider(LLMProvider):
    def __init__(self, host: str, model: str) -> None:
        self._model = model
        self._client = ollama.AsyncClient(host=host)

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = await self._client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response["message"]["content"]
        except Exception as e:
            raise RuntimeError(f"LLM unavailable: {e}") from e
