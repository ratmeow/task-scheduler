import ssl
from smtplib import SMTP_SSL
from typing import AsyncIterable, Iterator

from celery import Celery
from dishka import AnyOf, Provider, Scope, from_context, provide
from faststream.kafka import KafkaBroker
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import registry

from task_scheduler.application.interactors import (
    CollectUserTaskActivitiesInteractor,
    CreateTaskInteractor,
    DeleteTaskInteractor,
    GetUserSettingsInteractor,
    ListTaskInteractor,
    LoginUserInteractor,
    RegisterUserInteractor,
    UpdateTaskInteractor,
    UpdateUserSettingsInteractor,
)
from task_scheduler.application.interfaces import (
    DBSession,
    Hasher,
    TaskEventGateway,
    TaskGateway,
    UserGateway,
    UserSettingsGateway,
    UserTaskActivityPublisher,
)
from task_scheduler.config import Config
from task_scheduler.infrastructure.database.gateway import (
    PgTaskEventGateway,
    PgTaskGateway,
    PgUserGateway,
    PgUserSettingsGateway,
)
from task_scheduler.infrastructure.database.orm import create_mapper_registry
from task_scheduler.infrastructure.database.session import pg_session_maker
from task_scheduler.infrastructure.hasher import BcryptHasher
from task_scheduler.infrastructure.idp.interfaces import TokenStorage
from task_scheduler.infrastructure.idp.provider import IdentityProvider
from task_scheduler.infrastructure.idp.redis_storage import RedisTokenStorage
from task_scheduler.infrastructure.interfaces import EmailPublisher, EmailSender
from task_scheduler.infrastructure.messaging.email_publisher import CeleryEmailPublisher
from task_scheduler.infrastructure.messaging.email_sender import ResendEmailSender
from task_scheduler.infrastructure.messaging.user_task_activity_publisher import KafkaUserTaskActivityPublisher
from task_scheduler.presentation.cookie_manager import TokenCookieManager


class AppProvider(Provider):
    config = from_context(provides=Config, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def get_hasher(self) -> Hasher:
        return BcryptHasher()

    @provide(scope=Scope.APP)
    def get_mapper_registry(self) -> registry:
        return create_mapper_registry()

    @provide(scope=Scope.APP)
    def get_session_maker(self, config: Config, mapper_registry: registry) -> async_sessionmaker[AsyncSession]:
        return pg_session_maker(pg_config=config.postgres)

    @provide(scope=Scope.APP)
    async def get_redis_client(self, config: Config) -> AsyncIterable[Redis]:
        redis = Redis(host=config.redis.host, port=config.redis.port)
        try:
            yield redis
        finally:
            await redis.aclose()

    @provide(scope=Scope.APP)
    def get_redis_token_storage(self, redis_client: Redis) -> TokenStorage:
        return RedisTokenStorage(redis_client=redis_client)

    @provide(scope=Scope.APP)
    def get_idp(self, config: Config, token_storage: TokenStorage) -> IdentityProvider:
        return IdentityProvider(auth_config=config.auth, token_storage=token_storage)

    @provide(scope=Scope.APP)
    def get_cookie_manager(self, config: Config) -> TokenCookieManager:
        return TokenCookieManager(auth_config=config.auth)

    @provide(scope=Scope.REQUEST)
    async def get_session(
        self, session_maker: async_sessionmaker[AsyncSession]
    ) -> AsyncIterable[AnyOf[AsyncSession, DBSession]]:
        async with session_maker() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def get_user_gateway(self, session: AsyncSession) -> UserGateway:
        return PgUserGateway(db_session=session)

    @provide(scope=Scope.REQUEST)
    def get_user_settings_gateway(self, session: AsyncSession) -> UserSettingsGateway:
        return PgUserSettingsGateway(db_session=session)

    @provide(scope=Scope.REQUEST)
    def get_task_gateway(self, session: AsyncSession) -> TaskGateway:
        return PgTaskGateway(db_session=session)

    @provide(scope=Scope.REQUEST)
    def get_task_event_gateway(self, session: AsyncSession) -> TaskEventGateway:
        return PgTaskEventGateway(db_session=session)

    @provide(scope=Scope.APP)
    def get_celery(self, config: Config) -> Iterator[Celery]:
        celery = Celery(
            main="app",
            broker=config.rabbitmq.amqp_url,
            set_as_current=False,
        )

        try:
            yield celery
        finally:
            celery.close()

    @provide(scope=Scope.APP)
    def email_publisher(self, celery: Celery) -> EmailPublisher:
        return CeleryEmailPublisher(celery=celery)

    @provide(scope=Scope.APP)
    async def get_kafka_broker(self, config: Config) -> AsyncIterable[KafkaBroker]:
        broker = KafkaBroker(bootstrap_servers=config.kafka.bootstrap_servers, acks="all")
        try:
            await broker.connect()
            yield broker
        finally:
            await broker.stop()

    @provide(scope=Scope.APP)
    def user_task_activity_publisher(self, config: Config, broker: KafkaBroker) -> UserTaskActivityPublisher:
        return KafkaUserTaskActivityPublisher(broker=broker, topic=config.kafka.user_task_activity_topic)

    register_user = provide(RegisterUserInteractor, scope=Scope.REQUEST)
    get_user_settings = provide(GetUserSettingsInteractor, scope=Scope.REQUEST)
    update_user_settings = provide(UpdateUserSettingsInteractor, scope=Scope.REQUEST)
    login_user = provide(LoginUserInteractor, scope=Scope.REQUEST)
    create_task = provide(CreateTaskInteractor, scope=Scope.REQUEST)
    update_task = provide(UpdateTaskInteractor, scope=Scope.REQUEST)
    delete_task = provide(DeleteTaskInteractor, scope=Scope.REQUEST)
    list_task = provide(ListTaskInteractor, scope=Scope.REQUEST)
    collect_user_task_activities = provide(CollectUserTaskActivitiesInteractor, scope=Scope.REQUEST)


class WorkerProvider(Provider):
    config = from_context(provides=Config, scope=Scope.APP)

    @provide(scope=Scope.REQUEST)
    def smtp_client(self, config: Config) -> Iterator[SMTP_SSL]:
        with SMTP_SSL(
            host=config.email.smtp_host,
            port=config.email.smtp_port,
            timeout=10.0,
            context=ssl.create_default_context(),
        ) as client:
            client.login("resend", config.email.api_key)
            yield client

    @provide(scope=Scope.REQUEST)
    def get_email_sender(self, config: Config, smtp_client: SMTP_SSL) -> EmailSender:
        return ResendEmailSender(config=config.email, client=smtp_client)
