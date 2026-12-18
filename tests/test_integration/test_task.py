from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import pytest_asyncio

from task_scheduler.application.dto import (
    TaskActivity,
    TaskActivityEvent,
    TaskCreateData,
    TaskListFilter,
    TaskListNavigation,
    TaskUpdateData,
    UserRegisterData,
)
from task_scheduler.application.exceptions import NotFoundError
from task_scheduler.application.interactors import (
    CollectUserActivityInteractor,
    CreateTaskInteractor,
    DeleteTaskInteractor,
    ListTaskInteractor,
    RegisterUserInteractor,
    UpdateTaskInteractor,
)
from task_scheduler.domain.entities import Task, TaskCreatedDetails, TaskDeletedDetails, TaskUpdatedDetails, User
from task_scheduler.domain.exceptions import DomainError


@pytest.fixture
def task_data(registered_user: User) -> TaskCreateData:
    return TaskCreateData(
        user_id=str(registered_user.id),
        name="Review the schedule",
        description="Check the upcoming deadlines",
        due_ts=datetime(2030, 5, 10, 12, tzinfo=timezone.utc),
    )


@pytest.fixture
def owner_filter(task_data: TaskCreateData) -> TaskListFilter:
    return TaskListFilter(user_id=task_data.user_id, name=None, is_complete=None)


@pytest_asyncio.fixture
async def task(create_task: CreateTaskInteractor, task_data: TaskCreateData) -> Task:
    return await create_task(task_data)


@pytest.fixture
def task_update(task: Task) -> TaskUpdateData:
    return TaskUpdateData(task_id=str(task.id), user_id=str(task.user_id), name=None, description=None, due_ts=None)


class TestCreateTask:
    async def test_persists_task(
        self, task: Task, task_data: TaskCreateData, list_tasks: ListTaskInteractor, owner_filter: TaskListFilter
    ):
        [saved] = await list_tasks(owner_filter, TaskListNavigation())

        assert saved.id == task.id
        assert str(saved.user_id) == task_data.user_id
        assert saved.name == task_data.name
        assert saved.description == task_data.description
        assert saved.due_ts == task_data.due_ts
        assert saved.is_complete is False

    async def test_rejects_short_name(
        self,
        create_task: CreateTaskInteractor,
        task_data: TaskCreateData,
        list_tasks: ListTaskInteractor,
        owner_filter: TaskListFilter,
    ):
        with pytest.raises(DomainError):
            await create_task(replace(task_data, name="ab"))

        assert await list_tasks(owner_filter, TaskListNavigation()) == []


class TestUpdateTask:
    async def test_updates_name_only(
        self,
        task: Task,
        task_update: TaskUpdateData,
        update_task: UpdateTaskInteractor,
        list_tasks: ListTaskInteractor,
        owner_filter: TaskListFilter,
    ):
        new_name = "Publish the schedule"
        expected = replace(task, name=new_name)
        await update_task(replace(task_update, name=new_name))

        [saved] = await list_tasks(owner_filter, TaskListNavigation())

        assert saved == replace(expected, updated_ts=saved.updated_ts)


class TestDeleteTask:
    async def test_removes_only_selected_task(
        self,
        delete_task: DeleteTaskInteractor,
        create_task: CreateTaskInteractor,
        task: Task,
        task_data: TaskCreateData,
        list_tasks: ListTaskInteractor,
        owner_filter: TaskListFilter,
    ):
        other_task = await create_task(replace(task_data, name="Send the schedule"))

        await delete_task(str(task.id), task_data.user_id)

        assert [saved.id for saved in await list_tasks(owner_filter, TaskListNavigation())] == [other_task.id]
        with pytest.raises(NotFoundError):
            await delete_task(str(task.id), task_data.user_id)


class TestListTask:
    @pytest_asyncio.fixture
    async def named_tasks(self, create_task: CreateTaskInteractor, task_data: TaskCreateData) -> None:
        for name in ("Review budget", "Draft agenda", "Publish notes"):
            await create_task(replace(task_data, name=name))

    async def test_empty_list(self, list_tasks: ListTaskInteractor, owner_filter: TaskListFilter):
        assert await list_tasks(owner_filter, TaskListNavigation()) == []

    async def test_lists_only_selected_users_tasks(
        self,
        register_user: RegisterUserInteractor,
        create_task: CreateTaskInteractor,
        task: Task,
        task_data: TaskCreateData,
        list_tasks: ListTaskInteractor,
        owner_filter: TaskListFilter,
    ):
        other_user = await register_user(UserRegisterData(email="bob@example.com", login="bob", password="Strong123!"))
        await create_task(replace(task_data, user_id=str(other_user.id)))

        assert [saved.id for saved in await list_tasks(owner_filter, TaskListNavigation())] == [task.id]

    @pytest.mark.usefixtures("named_tasks")
    async def test_searches_by_case_insensitive_substring(
        self, list_tasks: ListTaskInteractor, owner_filter: TaskListFilter
    ):
        tasks = await list_tasks(replace(owner_filter, name="fT aG"), TaskListNavigation())

        assert [task.name for task in tasks] == ["Draft agenda"]

    @pytest.mark.parametrize("is_complete", [False, True], ids=["open", "complete"])
    async def test_filters_by_completion_status(
        self,
        is_complete: bool,
        create_task: CreateTaskInteractor,
        update_task: UpdateTaskInteractor,
        task: Task,
        task_data: TaskCreateData,
        task_update: TaskUpdateData,
        list_tasks: ListTaskInteractor,
        owner_filter: TaskListFilter,
    ):
        open_task = await create_task(replace(task_data, name="Send the schedule"))
        await update_task(replace(task_update, is_complete=True))

        tasks = await list_tasks(replace(owner_filter, is_complete=is_complete), TaskListNavigation())

        assert [saved.id for saved in tasks] == [task.id if is_complete else open_task.id]

    @pytest.mark.usefixtures("named_tasks")
    @pytest.mark.parametrize(
        ("sort_desc", "expected_names"),
        [
            pytest.param(False, ["Draft agenda", "Publish notes", "Review budget"], id="ascending"),
            pytest.param(True, ["Review budget", "Publish notes", "Draft agenda"], id="descending"),
        ],
    )
    async def test_sorts_by_name(
        self, sort_desc: bool, expected_names: list[str], list_tasks: ListTaskInteractor, owner_filter: TaskListFilter
    ):
        tasks = await list_tasks(owner_filter, TaskListNavigation(sort_by="name", sort_desc=sort_desc))

        assert [task.name for task in tasks] == expected_names

    @pytest.mark.usefixtures("named_tasks")
    async def test_applies_limit_and_offset(self, list_tasks: ListTaskInteractor, owner_filter: TaskListFilter):
        tasks = await list_tasks(owner_filter, TaskListNavigation(sort_by="name", limit=1, offset=1))

        assert [task.name for task in tasks] == ["Publish notes"]


class TestTaskActivity:
    async def test_collects_task_lifecycle_without_duplicate_rename(
        self,
        task: Task,
        task_data: TaskCreateData,
        task_update: TaskUpdateData,
        update_task: UpdateTaskInteractor,
        delete_task: DeleteTaskInteractor,
        registered_user: User,
        collect_user_activity: CollectUserActivityInteractor,
    ):
        new_name = "Publish the schedule"
        changes = replace(task_update, name=new_name)
        await update_task(changes)
        await update_task(changes)
        await delete_task(str(task.id), task_data.user_id)

        [report] = await collect_user_activity()

        assert report.user.email == registered_user.email
        assert report.activity == [
            TaskActivity(
                task_id=task.id,
                events=[
                    TaskActivityEvent("created", TaskCreatedDetails(task_data.name, task_data.description)),
                    TaskActivityEvent("updated", TaskUpdatedDetails("name", task_data.name, new_name)),
                    TaskActivityEvent("deleted", TaskDeletedDetails()),
                ],
            )
        ]
