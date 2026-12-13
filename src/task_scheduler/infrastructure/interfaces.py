from typing import Literal, Protocol

from task_scheduler.application.dto import UserTaskActivity

type NotificationType = Literal["welcome", "report"]


class EmailPublisher(Protocol):
    async def publish(self, notification_type: NotificationType, recipient: str, context: dict) -> str:
        pass


class EmailSender(Protocol):
    async def send(self, recipient: str, content: str) -> None:
        pass


class UserTaskActivityPublisher(Protocol):
    async def publish(self, activity: UserTaskActivity) -> None:
        pass
