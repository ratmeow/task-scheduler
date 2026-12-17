import re
import uuid
from datetime import datetime, time, timedelta, timezone

from task_scheduler.domain.entities import (
    Task,
    TaskCreatedDetails,
    TaskDeletedDetails,
    TaskEvent,
    TaskUpdatedDetails,
    User,
)

from .dto import (
    TaskActivity,
    TaskActivityEvent,
    TaskCompleteStatistics,
    TaskCreateData,
    TaskDeadline,
    TaskEventListFilter,
    TaskListFilter,
    TaskListNavigation,
    TaskUpdateData,
    UserData,
    UserLoginData,
    UserRegisterData,
    UserSettingsData,
    UserSettingsListFilter,
    UserSettingsUpdateData,
    UserTaskActivity,
)
from .exceptions import NotFoundError, PasswordRequirementError, UserNotFoundError, WrongPasswordError
from .interfaces import (
    DBSession,
    Hasher,
    TaskEventGateway,
    TaskGateway,
    UserGateway,
    UserSettingsGateway,
)


class RegisterUserInteractor:
    def __init__(
        self, user_gateway: UserGateway, settings_gateway: UserSettingsGateway, hasher: Hasher, db_session: DBSession
    ):
        self.user_gateway = user_gateway
        self.settings_gateway = settings_gateway
        self.hasher = hasher
        self.db_session = db_session

    async def __call__(self, register_data: UserRegisterData) -> User:
        if not self._is_strong_password(password=register_data.password):
            raise PasswordRequirementError()

        user = User(
            email=register_data.email,
            login=register_data.login,
            hashed_password=self.hasher.hash(text=register_data.password),
        )

        await self.user_gateway.save(user=user)
        await self.settings_gateway.create(
            settings=UserSettingsData(user_id=user.id, generate_report=True, report_time=time(23, 59)),
        )
        await self.db_session.commit()
        return user

    @staticmethod
    def _is_strong_password(password: str) -> bool:
        pattern = r"^[A-Za-z\d!@#$%^&*_]{8,}$"
        has_required_char = bool(re.search(r"[\d!@#$%^&*_]", password))
        return bool(re.fullmatch(pattern, password)) and has_required_char


class GetUserInteractor:
    def __init__(self, user_gateway: UserGateway, settings_gateway: UserSettingsGateway):
        self.user_gateway = user_gateway
        self.settings_gateway = settings_gateway

    async def __call__(self, user_id: uuid.UUID) -> UserData:
        user = await self.user_gateway.get_by_id(user_id=user_id)
        if user is None:
            raise NotFoundError(spec="User")

        settings = await self.settings_gateway.get_by_user_id(user_id=user_id)
        if settings is None:
            raise NotFoundError(spec="User settings")
        return UserData(login=user.login, email=user.email, settings=settings)


class UpdateUserSettingsInteractor:
    def __init__(self, settings_gateway: UserSettingsGateway, db_session: DBSession):
        self.settings_gateway = settings_gateway
        self.db_session = db_session

    async def __call__(self, changes: UserSettingsUpdateData) -> UserSettingsData:
        settings = await self.settings_gateway.update(changes=changes)
        if settings is None:
            raise NotFoundError(spec="User settings")
        await self.db_session.commit()
        return settings


class LoginUserInteractor:
    def __init__(self, user_gateway: UserGateway, hasher: Hasher):
        self.user_gateway = user_gateway
        self.hasher = hasher

    async def __call__(self, login_data: UserLoginData) -> str:
        exist_user = await self.user_gateway.get_by_login(login=login_data.login)
        if not exist_user:
            raise UserNotFoundError(info=login_data.login)

        if not self.hasher.verify_hash(original_text=login_data.password, hashed_text=exist_user.hashed_password):
            raise WrongPasswordError()
        return str(exist_user.id)


class CreateTaskInteractor:
    def __init__(self, task_gateway: TaskGateway, task_event_gateway: TaskEventGateway, db_session: DBSession):
        self.task_gateway = task_gateway
        self.task_event_gateway = task_event_gateway
        self.db_session = db_session

    async def __call__(self, task_data: TaskCreateData) -> Task:
        event_ts = datetime.now(timezone.utc)
        task = Task(
            name=task_data.name,
            description=task_data.description,
            is_complete=False,
            created_ts=event_ts,
            updated_ts=event_ts,
            due_ts=task_data.due_ts,
            user_id=uuid.UUID(task_data.user_id),
        )
        event = TaskEvent(
            task_id=task.id,
            user_id=task.user_id,
            action="created",
            details=TaskCreatedDetails(name=task.name, description=task.description),
            event_ts=event_ts,
        )
        await self.task_gateway.save(task=task)
        await self.task_event_gateway.save(event=event)
        await self.db_session.commit()
        return task


class UpdateTaskInteractor:
    def __init__(self, task_gateway: TaskGateway, task_event_gateway: TaskEventGateway, db_session: DBSession):
        self.task_gateway = task_gateway
        self.task_event_gateway = task_event_gateway
        self.db_session = db_session

    async def __call__(self, task_data: TaskUpdateData) -> Task:
        task = await self.task_gateway.get_by_id(task_id=task_data.task_id)
        if task is None:
            raise NotFoundError(spec="Task")

        changes = self._apply_changes(task=task, task_data=task_data)
        if changes:
            user_id = uuid.UUID(task_data.user_id)
            task.updated_ts = datetime.now(timezone.utc)
            await self.task_gateway.save(task=task)
            for details in changes:
                await self.task_event_gateway.save(
                    event=TaskEvent(
                        task_id=task.id,
                        user_id=user_id,
                        action="updated",
                        details=details,
                        event_ts=task.updated_ts,
                    )
                )
        await self.db_session.commit()
        return task

    @staticmethod
    def _apply_changes(task: Task, task_data: TaskUpdateData) -> list[TaskUpdatedDetails]:
        changes = []
        if task_data.name and task_data.name != task.name:
            changes.append(TaskUpdatedDetails(field="name", old_value=task.name, new_value=task_data.name))
            task.name = task_data.name

        description = task_data.description or None
        if task_data.description is not None and description != task.description:
            changes.append(TaskUpdatedDetails(field="description", old_value=task.description, new_value=description))
            task.description = description

        due_ts = task_data.due_ts
        if due_ts is not None and due_ts.astimezone(timezone.utc) != task.due_ts.astimezone(timezone.utc):
            changes.append(
                TaskUpdatedDetails(field="due_ts", old_value=task.due_ts.isoformat(), new_value=due_ts.isoformat())
            )
            task.due_ts = due_ts

        if task_data.is_complete is not None and task_data.is_complete != task.is_complete:
            changes.append(
                TaskUpdatedDetails(field="is_complete", old_value=task.is_complete, new_value=task_data.is_complete)
            )
            task.is_complete = task_data.is_complete
        return changes


class DeleteTaskInteractor:
    def __init__(self, task_gateway: TaskGateway, task_event_gateway: TaskEventGateway, db_session: DBSession):
        self.task_gateway = task_gateway
        self.task_event_gateway = task_event_gateway
        self.db_session = db_session

    async def __call__(self, task_id: str, user_id: str) -> None:
        task = await self.task_gateway.get_by_id(task_id=task_id)
        if task is None:
            raise NotFoundError(spec="Task")
        event = TaskEvent(
            task_id=task.id,
            user_id=uuid.UUID(user_id),
            action="deleted",
            details=TaskDeletedDetails(),
            event_ts=datetime.now(timezone.utc),
        )
        await self.task_gateway.delete(task=task)
        await self.task_event_gateway.save(event=event)
        await self.db_session.commit()


class ListTaskInteractor:
    def __init__(self, task_gateway: TaskGateway, db_session: DBSession):
        self.task_gateway = task_gateway
        self.db_session = db_session

    async def __call__(self, filters: TaskListFilter, navigation: TaskListNavigation) -> list[Task]:
        return await self.task_gateway.list_by(filters=filters, navigation=navigation)


class CollectUserActivityInteractor:
    def __init__(
        self,
        settings_gateway: UserSettingsGateway,
        task_event_gateway: TaskEventGateway,
        task_gateway: TaskGateway,
    ):
        self.settings_gateway = settings_gateway
        self.task_event_gateway = task_event_gateway
        self.task_gateway = task_gateway

    async def __call__(self) -> list[UserTaskActivity]:
        now = datetime.now(timezone.utc)
        previous_day = now - timedelta(hours=24)
        next_day = now + timedelta(hours=24)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_end = (month_start + timedelta(days=31)).replace(day=1)

        user_settings = await self.settings_gateway.list_by(filters=UserSettingsListFilter(generate_report=True))
        if not user_settings:
            return []

        user_ids = [settings.user_id for settings in user_settings]
        events = await self.task_event_gateway.list_by(
            filters=TaskEventListFilter(user_ids=user_ids, event_ts_from=previous_day, event_ts_through=now)
        )
        events_by_user = {}
        for event in events:
            events_by_user.setdefault(event.user_id, []).append(event)

        tasks = await self.task_gateway.list_by(
            filters=TaskListFilter(
                user_id=None,
                name=None,
                is_complete=None,
                user_ids=user_ids,
                due_ts_from=min(previous_day, month_start),
                due_ts_before=max(next_day, month_end),
            ),
            navigation=TaskListNavigation(sort_by="due_ts", limit=None, offset=None),
        )
        tasks_by_user = {}
        for task in tasks:
            tasks_by_user.setdefault(task.user_id, []).append(task)

        activities = []
        for settings in user_settings:
            user_id = settings.user_id
            events_by_task = {}
            for event in events_by_user.get(user_id, []):
                events_by_task.setdefault(event.task_id, []).append(
                    TaskActivityEvent(action=event.action, details=event.details)
                )

            completed = 0
            remaining = 0
            overdue = 0
            overdue_tasks = []
            upcoming_tasks = []
            for task in tasks_by_user.get(user_id, []):
                due_ts = task.due_ts.astimezone(timezone.utc)
                due_this_month = month_start <= due_ts < month_end
                if task.is_complete:
                    if due_this_month:
                        completed += 1
                    continue
                if due_this_month:
                    remaining += 1
                    if due_ts < now:
                        overdue += 1
                if previous_day <= due_ts < now:
                    overdue_tasks.append(TaskDeadline(name=task.name, due_ts=due_ts))
                elif now <= due_ts < next_day:
                    upcoming_tasks.append(TaskDeadline(name=task.name, due_ts=due_ts))

            activities.append(
                UserTaskActivity(
                    report_date=now.date(),
                    user=settings.user,
                    monthly_statistics=TaskCompleteStatistics(
                        completed=completed, remaining=remaining, overdue=overdue
                    ),
                    activity=[
                        TaskActivity(task_id=task_id, events=events) for task_id, events in events_by_task.items()
                    ],
                    overdue_tasks=overdue_tasks,
                    upcoming_tasks=upcoming_tasks,
                )
            )
        return activities
