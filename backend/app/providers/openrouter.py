import httpx


class OpenRouterClient:
    def __init__(self, base_url: str = "https://openrouter.ai/api/v1") -> None:
        self.base_url = base_url.rstrip("/")

    async def complete(
        self,
        model: str,
        messages: list[dict[str, str]],
        api_key: str | None,
    ) -> str:
        if not api_key:
            raise ValueError("OpenRouter API key is not configured")
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages},
            )
            response.raise_for_status()
            payload = response.json()

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ValueError("OpenRouter returned an invalid chat response") from error
        if not isinstance(content, str):
            raise ValueError("OpenRouter returned a non-text chat response")
        return content
