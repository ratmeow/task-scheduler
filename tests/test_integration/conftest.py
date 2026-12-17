from typing import AsyncIterable, Iterator

import pytest
import pytest_asyncio
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import registry

from task_scheduler.config import Config
from task_scheduler.infrastructure.database.orm import create_mapper_registry
from task_scheduler.infrastructure.idp.provider import IdentityProvider
from task_scheduler.infrastructure.idp.redis_storage import RedisTokenStorage


@pytest.fixture(scope="session")
def config() -> Config:
    return Config()


@pytest.fixture(scope="session")
def mapper_registry() -> Iterator[registry]:
    mappings = create_mapper_registry()
    try:
        yield mappings
    finally:
        mappings.dispose()


@pytest_asyncio.fixture
async def session_maker_pg(
    config: Config, mapper_registry: registry
) -> AsyncIterable[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(config.postgres.pg_async_url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(mapper_registry.metadata.drop_all)
            await connection.run_sync(mapper_registry.metadata.create_all)
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def pg_session(session_maker_pg: async_sessionmaker[AsyncSession]) -> AsyncIterable[AsyncSession]:
    async with session_maker_pg() as session:
        yield session


@pytest_asyncio.fixture
async def redis_client(config: Config) -> AsyncIterable[Redis]:
    redis = Redis(host=config.redis.host, port=config.redis.port, db=15)
    try:
        await redis.flushdb()
        yield redis
    finally:
        await redis.aclose()


@pytest.fixture
def token_storage(redis_client: Redis) -> RedisTokenStorage:
    return RedisTokenStorage(redis_client=redis_client)


@pytest.fixture
def idp(config: Config, token_storage: RedisTokenStorage) -> IdentityProvider:
    return IdentityProvider(auth_config=config.auth, token_storage=token_storage)
