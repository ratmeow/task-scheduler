from dataclasses import replace
from datetime import time
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from task_scheduler.application.dto import (
    UserData,
    UserLoginData,
    UserRegisterData,
    UserSettingsData,
    UserSettingsUpdateData,
)
from task_scheduler.application.exceptions import (
    AlreadyExistsError,
    NotFoundError,
    PasswordRequirementError,
    UserNotFoundError,
    WrongPasswordError,
)
from task_scheduler.application.interactors import (
    GetUserInteractor,
    LoginUserInteractor,
    RegisterUserInteractor,
    UpdateUserSettingsInteractor,
)
from task_scheduler.domain.entities import User
from task_scheduler.infrastructure.database.gateway import PgUserGateway, PgUserSettingsGateway
from task_scheduler.infrastructure.database.orm import UserSettingsRow
from task_scheduler.infrastructure.hasher import BcryptHasher


@pytest.fixture
def register_user(pg_session: AsyncSession) -> RegisterUserInteractor:
    return RegisterUserInteractor(
        user_gateway=PgUserGateway(pg_session),
        settings_gateway=PgUserSettingsGateway(pg_session),
        hasher=BcryptHasher(),
        db_session=pg_session,
    )


@pytest.fixture
def login_user(pg_session: AsyncSession) -> LoginUserInteractor:
    return LoginUserInteractor(user_gateway=PgUserGateway(pg_session), hasher=BcryptHasher())


@pytest.fixture
def get_user(pg_session: AsyncSession) -> GetUserInteractor:
    return GetUserInteractor(user_gateway=PgUserGateway(pg_session), settings_gateway=PgUserSettingsGateway(pg_session))


@pytest.fixture
def update_user_settings(pg_session: AsyncSession) -> UpdateUserSettingsInteractor:
    return UpdateUserSettingsInteractor(settings_gateway=PgUserSettingsGateway(pg_session), db_session=pg_session)


@pytest.fixture
def registration_data() -> UserRegisterData:
    return UserRegisterData(email="alice@example.com", login="alice", password="Strong123!")


@pytest_asyncio.fixture
async def registered_user(register_user: RegisterUserInteractor, registration_data: UserRegisterData) -> User:
    return await register_user(registration_data)


class TestRegisterUser:
    async def test_persists_user_and_default_settings(
        self,
        registered_user: User,
        registration_data: UserRegisterData,
        session_maker_pg: async_sessionmaker[AsyncSession],
    ):
        async with session_maker_pg() as session:
            user = (await session.scalars(select(User))).one()
            settings = (await session.scalars(select(UserSettingsRow))).one()

        assert user.id == registered_user.id
        assert user.login == registration_data.login
        assert user.email == registration_data.email
        assert settings.user_id == user.id
        assert settings.generate_report is True
        assert settings.report_time == time(23, 59)

    async def test_weak_password(self, register_user: RegisterUserInteractor, registration_data: UserRegisterData):
        with pytest.raises(PasswordRequirementError):
            await register_user(replace(registration_data, password="weak"))

    @pytest.mark.usefixtures("registered_user")
    async def test_duplicate_login(self, register_user: RegisterUserInteractor, registration_data: UserRegisterData):
        with pytest.raises(AlreadyExistsError):
            await register_user(replace(registration_data, email="bob@example.com"))

    @pytest.mark.usefixtures("registered_user")
    async def test_duplicate_email(self, register_user: RegisterUserInteractor, registration_data: UserRegisterData):
        with pytest.raises(AlreadyExistsError):
            await register_user(replace(registration_data, login="bob"))


class TestLoginUser:
    async def test_valid_credentials(
        self, login_user: LoginUserInteractor, registered_user: User, registration_data: UserRegisterData
    ):
        user_id = await login_user(UserLoginData(login=registration_data.login, password=registration_data.password))

        assert user_id == str(registered_user.id)

    @pytest.mark.usefixtures("registered_user")
    async def test_wrong_password(self, login_user: LoginUserInteractor, registration_data: UserRegisterData):
        with pytest.raises(WrongPasswordError):
            await login_user(UserLoginData(login=registration_data.login, password="Wrong123!"))

    async def test_unknown_login(self, login_user: LoginUserInteractor, registration_data: UserRegisterData):
        with pytest.raises(UserNotFoundError):
            await login_user(UserLoginData(login=registration_data.login, password=registration_data.password))


class TestGetUser:
    async def test_returns_profile(
        self, get_user: GetUserInteractor, registered_user: User, registration_data: UserRegisterData
    ):
        profile = await get_user(registered_user.id)

        assert profile == UserData(
            login=registration_data.login,
            email=registration_data.email,
            settings=UserSettingsData(user_id=registered_user.id, generate_report=True, report_time=time(23, 59)),
        )

    async def test_unknown_user_id(self, get_user: GetUserInteractor):
        with pytest.raises(NotFoundError):
            await get_user(uuid4())


class TestUpdateUserSettings:
    async def test_updates_generate_report_only(
        self,
        update_user_settings: UpdateUserSettingsInteractor,
        registered_user: User,
        session_maker_pg: async_sessionmaker[AsyncSession],
    ):
        user_id = registered_user.id
        report_time = time(8, 30)
        await update_user_settings(UserSettingsUpdateData(user_id=user_id, report_time=report_time))

        result = await update_user_settings(UserSettingsUpdateData(user_id=user_id, generate_report=False))

        assert result == UserSettingsData(user_id=user_id, generate_report=False, report_time=report_time)
        async with session_maker_pg() as session:
            settings = await session.get(UserSettingsRow, user_id)
        assert settings is not None
        assert settings.generate_report == result.generate_report
        assert settings.report_time == result.report_time

    async def test_updates_report_time_only(
        self,
        update_user_settings: UpdateUserSettingsInteractor,
        registered_user: User,
        session_maker_pg: async_sessionmaker[AsyncSession],
    ):
        user_id = registered_user.id
        await update_user_settings(UserSettingsUpdateData(user_id=user_id, generate_report=False))

        result = await update_user_settings(UserSettingsUpdateData(user_id=user_id, report_time=time(9, 15)))

        assert result == UserSettingsData(user_id=user_id, generate_report=False, report_time=time(9, 15))
        async with session_maker_pg() as session:
            settings = await session.get(UserSettingsRow, user_id)
        assert settings is not None
        assert settings.generate_report == result.generate_report
        assert settings.report_time == result.report_time

    async def test_unknown_user_id(self, update_user_settings: UpdateUserSettingsInteractor):
        with pytest.raises(NotFoundError):
            await update_user_settings(UserSettingsUpdateData(user_id=uuid4(), generate_report=False))
