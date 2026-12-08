from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from task_scheduler.application.dto import TaskListFilter, TaskListNavigation, UserSettingsData, UserSettingsUpdateData
from task_scheduler.application.exceptions import AlreadyExistsError, ApplicationError
from task_scheduler.domain.entities import (
    Task,
    TaskCreatedDetails,
    TaskDeletedDetails,
    TaskEvent,
    TaskEventDetails,
    TaskUpdatedDetails,
    User,
)

from .orm import UserSettingsRow


class PgUserGateway:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_by_login(self, login: str) -> User | None:
        query = select(User).filter_by(login=login)
        result = await self.db_session.execute(query)
        user = result.scalar_one_or_none()
        return user

    async def get_by_id(self, user_id: str) -> User | None:
        user = await self.db_session.get(User, user_id)
        return user

    async def save(self, user: User) -> None:
        self.db_session.add(user)
        try:
            await self.db_session.flush()
        except IntegrityError as exc:
            constraint = getattr(
                getattr(exc.orig, "__cause__", None),
                "constraint_name",
                None,
            )
            match constraint:
                case "uq_users_login":
                    raise AlreadyExistsError(user.login)
                case "uq_users_email":
                    raise AlreadyExistsError(user.email)


class PgUserSettingsGateway:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_report_enabled_user_emails(self) -> dict[UUID, str]:
        statement = (
            select(UserSettingsRow.user_id, User.email)
            .join(User, User.id == UserSettingsRow.user_id)
            .where(UserSettingsRow.generate_report.is_(True))
            .order_by(UserSettingsRow.user_id)
        )
        rows = await self.db_session.execute(statement)
        return {row.user_id: row.email for row in rows}

    async def create(self, settings: UserSettingsData) -> None:
        await self.db_session.execute(insert(UserSettingsRow).values(**asdict(settings)))

    async def get_by_user_id(self, user_id: UUID) -> UserSettingsData | None:
        row = await self.db_session.get(UserSettingsRow, user_id)
        if row is None:
            return None
        return UserSettingsData(user_id=row.user_id, generate_report=row.generate_report, report_time=row.report_time)

    async def update(self, changes: UserSettingsUpdateData) -> UserSettingsData | None:
        values = {}
        if changes.generate_report is not None:
            values["generate_report"] = changes.generate_report
        if changes.report_time is not None:
            values["report_time"] = changes.report_time

        statement = (
            update(UserSettingsRow)
            .where(UserSettingsRow.user_id == changes.user_id)
            .values(**values)
            .returning(UserSettingsRow.user_id, UserSettingsRow.generate_report, UserSettingsRow.report_time)
        )
        result = await self.db_session.execute(statement)
        row = result.one_or_none()
        if row is None:
            return None
        return UserSettingsData(user_id=row.user_id, generate_report=row.generate_report, report_time=row.report_time)


class PgTaskGateway:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def get_by_id(self, task_id: str) -> Task | None:
        task = await self.db_session.get(Task, task_id, with_for_update=True)
        return task

    async def list_by(self, filters: TaskListFilter, navigation: TaskListNavigation) -> list[Task]:
        query = select(Task)
        if filters.user_id:
            query = query.where(Task.user_id == filters.user_id)
        if filters.name:
            query = query.where(Task.name.ilike(f"%{filters.name}%"))
        if filters.is_complete is not None:
            query = query.where(Task.is_complete == filters.is_complete)
        query = (
            query.limit(navigation.limit)
            .offset(navigation.offset)
            .order_by(navigation.sort_column.desc() if navigation.sort_desc else navigation.sort_column.asc())
        )
        result = await self.db_session.execute(query)
        return result.scalars().all()

    async def save(self, task: Task) -> None:
        self.db_session.add(task)
        try:
            await self.db_session.flush()
        except IntegrityError as exc:
            print(exc)
            raise ApplicationError()

    async def delete(self, task: Task) -> None:
        try:
            await self.db_session.delete(task)
        except IntegrityError as exc:
            print(exc)
            raise ApplicationError()


class PgTaskEventGateway:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def save(self, event: TaskEvent) -> None:
        await self.db_session.execute(
            insert(TaskEvent).values(
                id=event.id,
                task_id=event.task_id,
                user_id=event.user_id,
                action=event.action,
                details=asdict(event.details),
                event_ts=event.event_ts,
            )
        )

    async def list_grouped_by_user(
        self, user_ids: list[UUID], start_ts: datetime, end_ts: datetime
    ) -> dict[UUID, list[TaskEvent]]:
        statement = (
            select(
                TaskEvent.id,
                TaskEvent.task_id,
                TaskEvent.user_id,
                TaskEvent.action,
                TaskEvent.details,
                TaskEvent.event_ts,
            )
            .where(TaskEvent.user_id.in_(user_ids), TaskEvent.event_ts.between(start_ts, end_ts))
            .order_by(TaskEvent.event_ts, TaskEvent.id)
        )
        rows = await self.db_session.execute(statement)
        events_by_user: defaultdict[UUID, list[TaskEvent]] = defaultdict(list)
        for row in rows:
            event = TaskEvent(
                id=row.id,
                task_id=row.task_id,
                user_id=row.user_id,
                action=row.action,
                details=self._read_details(row.action, row.details),
                event_ts=row.event_ts,
            )
            events_by_user[event.user_id].append(event)
        return dict(events_by_user)

    @staticmethod
    def _read_details(action: str, details: dict) -> TaskEventDetails:
        if action == "created":
            return TaskCreatedDetails(**details)
        if action == "deleted":
            return TaskDeletedDetails()
        return TaskUpdatedDetails(
            field=details["field"],
            old_value=details.get("old_value"),
            new_value=details.get("new_value", details.get("value")),
        )
