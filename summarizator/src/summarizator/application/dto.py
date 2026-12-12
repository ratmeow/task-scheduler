from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, JsonValue


class TaskActivityEvent(BaseModel):
    action: Literal["created", "updated", "deleted"]
    details: dict[str, JsonValue]


class TaskActivity(BaseModel):
    task_id: UUID
    events: list[TaskActivityEvent]


class UserInfo(BaseModel):
    email: str
    name: str


class TaskCompleteStatistics(BaseModel):
    completed: int
    remaining: int
    overdue: int


class TaskDeadline(BaseModel):
    name: str
    due_ts: datetime


class UserTaskActivityMetadata(BaseModel):
    report_date: date
    user: UserInfo
    monthly_statistics: TaskCompleteStatistics
    overdue_tasks: list[TaskDeadline]
    upcoming_tasks: list[TaskDeadline]


class UserTaskActivity(UserTaskActivityMetadata):
    activity: list[TaskActivity]


class UserTaskActivityReport(UserTaskActivityMetadata):
    activity: str
