from typing import Protocol

from .dto import UserTaskActivity


class Summarizer(Protocol):
    async def summarize(self, activity: UserTaskActivity) -> str: ...
