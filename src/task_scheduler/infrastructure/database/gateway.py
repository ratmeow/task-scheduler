from dataclasses import asdict
from uuid import UUID

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from task_scheduler.application.dto import TaskListFilter, TaskListNavigation, UserSettingsData, UserSettingsUpdateData
from task_scheduler.application.exceptions import AlreadyExistsError, ApplicationError
from task_scheduler.domain.entities import Task, TaskEvent, User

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
        task = await self.db_session.get(Task, task_id)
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
