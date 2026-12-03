from datetime import datetime
from typing import Protocol
from uuid import UUID

from task_scheduler.application.dto import (
    TaskListFilter,
    TaskListNavigation,
    UserSettingsData,
    UserSettingsUpdateData,
    UserTaskActivity,
)
from task_scheduler.domain.entities import Task, TaskEvent, User


class Hasher(Protocol):
    def hash(self, text: str) -> str:
        pass

    def verify_hash(self, original_text: str, hashed_text: str) -> bool:
        pass


class DBSession(Protocol):
    async def commit(self) -> None:
        pass

    async def rollback(self) -> None:
        pass

    async def flush(self) -> None:
        pass


class UserGateway(Protocol):
    async def get_by_id(self, user_id: str) -> User | None:
        pass

    async def get_by_login(self, login: str) -> User | None:
        pass

    async def save(self, user: User) -> None:
        pass


class UserSettingsGateway(Protocol):
    async def list_report_enabled_user_ids(self) -> list[UUID]:
        pass

    async def create(self, settings: UserSettingsData) -> None:
        pass

    async def get_by_user_id(self, user_id: UUID) -> UserSettingsData | None:
        pass

    async def update(self, changes: UserSettingsUpdateData) -> UserSettingsData | None:
        pass


class TaskGateway(Protocol):
    async def get_by_id(self, task_id: str) -> Task | None:
        pass

    async def list_by(self, filters: TaskListFilter, navigation: TaskListNavigation) -> list[Task]:
        pass

    async def save(self, task: Task) -> None:
        pass

    async def delete(self, task: Task) -> None:
        pass


class TaskEventGateway(Protocol):
    async def save(self, event: TaskEvent) -> None:
        pass

    async def list_grouped_by_user(
        self, user_ids: list[UUID], start_ts: datetime, end_ts: datetime
    ) -> dict[UUID, list[TaskEvent]]:
        pass


class UserTaskActivityPublisher(Protocol):
    async def publish(self, activity: UserTaskActivity) -> None:
        pass
