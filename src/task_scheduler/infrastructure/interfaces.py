from typing import Protocol

from task_scheduler.application.dto import UserTaskActivity


class EmailPublisher(Protocol):
    async def publish(self, email: str, text: str) -> str:
        pass


class EmailSender(Protocol):
    async def send(self, email: str, text: str) -> None:
        pass


class UserTaskActivityPublisher(Protocol):
    async def publish(self, activity: UserTaskActivity) -> None:
        pass
