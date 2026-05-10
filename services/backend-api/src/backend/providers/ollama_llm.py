import ollama
from shared_contracts.interfaces import LLMProvider

class OllamaLLMProvider(LLMProvider):
    def __init__(self, host: str, model: str) -> None:
        self._host = host
        self._model = model

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        try:
            client = ollama.AsyncClient(host=self._host)
            response = await client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            return response["message"]["content"]
        except Exception as e:
            raise RuntimeError(f"LLM unavailable: {e}") from e
