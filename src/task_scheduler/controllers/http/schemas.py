from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel

from task_scheduler.domain.entities import Task


class UserRegisterRequest(BaseModel):
    email: str
    login: str
    password: str


class UserLoginRequest(BaseModel):
    login: str
    password: str


class UserSettingsUpdateRequest(BaseModel):
    generate_report: bool | None = None
    report_time: time | None = None


class UserSettingsResponse(BaseModel):
    generate_report: bool
    report_time: time


class UserResponse(BaseModel):
    login: str
    email: str
    settings: UserSettingsResponse


class TaskCreateRequest(BaseModel):
    name: str
    description: str | None
    due_ts: datetime


class TaskUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    due_ts: datetime | None = None
    is_complete: bool | None = None


class TaskResponse(BaseModel):
    task_id: str
    name: str
    description: str | None
    is_complete: bool
    due_ts: datetime
    created_ts: datetime
    updated_ts: datetime

    @classmethod
    def from_domain_model(cls, data: Task) -> "TaskResponse":
        result = TaskResponse(
            task_id=str(data.id),
            description=data.description,
            name=data.name,
            due_ts=data.due_ts,
            created_ts=data.created_ts,
            updated_ts=data.updated_ts,
            is_complete=data.is_complete,
        )
        return result


class TaskFiltersRequest(BaseModel):
    limit: int | None = 10
    offset: int | None = 0
    is_complete: bool | None = None
    name: str | None = None
    sort_desc: bool = True
    sort_by: Literal["updated_ts", "created_ts", "name", "due_ts"] = "updated_ts"
