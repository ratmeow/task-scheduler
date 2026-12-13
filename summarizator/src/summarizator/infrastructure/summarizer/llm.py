import json

import httpx
from summarizator.application.dto import UserTaskActivity
from summarizator.config import OpenRouterConfig

from .const import SYSTEM_PROMPT


class LLMSummarizer:
    def __init__(self, client: httpx.AsyncClient, config: OpenRouterConfig):
        self._client = client
        self._config = config

    async def summarize(self, activity: UserTaskActivity) -> str:
        tasks = [task.model_dump(mode="json") for task in activity.activity]
        response = await self._client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {self._config.api_key.get_secret_value()}"},
            json={
                "model": self._config.model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": json.dumps(tasks, ensure_ascii=False)},
                ],
            },
        )
        response.raise_for_status()

        content = response.json()["choices"][0]["message"]["content"]
        return content
