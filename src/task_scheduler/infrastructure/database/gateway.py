from dataclasses import asdict
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from task_scheduler.application.dto import (
    TaskEventListFilter,
    TaskListFilter,
    TaskListNavigation,
    UserInfo,
    UserSettingsData,
    UserSettingsListFilter,
    UserSettingsUpdateData,
    UserSettingsWithUser,
)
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

    async def get_by_id(self, user_id: UUID) -> User | None:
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

    async def list_by(self, filters: UserSettingsListFilter) -> list[UserSettingsWithUser]:
        statement = select(UserSettingsRow, User.email, User.login).join(User, User.id == UserSettingsRow.user_id)
        if filters.generate_report is not None:
            statement = statement.where(UserSettingsRow.generate_report.is_(filters.generate_report))
        rows = await self.db_session.execute(statement.order_by(UserSettingsRow.user_id))
        return [
            UserSettingsWithUser(
                user_id=settings.user_id,
                generate_report=settings.generate_report,
                report_time=settings.report_time,
                user=UserInfo(email=email, name=login),
            )
            for settings, email, login in rows
        ]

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
        if filters.user_ids is not None:
            query = query.where(Task.user_id.in_(filters.user_ids))
        if filters.name:
            query = query.where(Task.name.ilike(f"%{filters.name}%"))
        if filters.is_complete is not None:
            query = query.where(Task.is_complete == filters.is_complete)
        if filters.due_ts_from is not None:
            query = query.where(Task.due_ts >= filters.due_ts_from)
        if filters.due_ts_before is not None:
            query = query.where(Task.due_ts < filters.due_ts_before)
        query = (
            query.limit(navigation.limit)
            .offset(navigation.offset)
            .order_by(
                navigation.sort_column.desc() if navigation.sort_desc else navigation.sort_column.asc(),
                Task.id,
            )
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

    async def list_by(self, filters: TaskEventListFilter) -> list[TaskEvent]:
        statement = select(
            TaskEvent.id,
            TaskEvent.task_id,
            TaskEvent.user_id,
            TaskEvent.action,
            TaskEvent.details,
            TaskEvent.event_ts,
        )
        if filters.user_ids is not None:
            statement = statement.where(TaskEvent.user_id.in_(filters.user_ids))
        if filters.event_ts_from is not None:
            statement = statement.where(TaskEvent.event_ts >= filters.event_ts_from)
        if filters.event_ts_through is not None:
            statement = statement.where(TaskEvent.event_ts <= filters.event_ts_through)
        rows = await self.db_session.execute(statement.order_by(TaskEvent.event_ts, TaskEvent.id))
        return [
            TaskEvent(
                id=row.id,
                task_id=row.task_id,
                user_id=row.user_id,
                action=row.action,
                details=self._read_details(row.action, row.details),
                event_ts=row.event_ts,
            )
            for row in rows
        ]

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
