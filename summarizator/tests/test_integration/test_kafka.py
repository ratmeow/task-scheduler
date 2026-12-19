import asyncio
import json
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
from aiokafka import AIOKafkaConsumer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from dishka import Scope
from faststream import FastStream
from summarizator.application.dto import UserTaskActivity
from summarizator.application.interfaces import Summarizer
from summarizator.config import Config
from summarizator.ioc import SummarizatorProvider
from summarizator.main import create_app

REPORT_TEXT = "Создана задача «Проверить отчёт»."


@pytest.fixture(scope="class")
def config() -> Config:
    return Config()


@pytest_asyncio.fixture
async def kafka_topics(config: Config) -> AsyncIterator[None]:
    kafka = config.kafka
    names = [kafka.user_task_activity_topic, kafka.generated_reports_topic]
    admin = AIOKafkaAdminClient(bootstrap_servers=kafka.bootstrap_servers, request_timeout_ms=5000)
    try:
        await admin.start()
        created_topics: list[str] = []
        try:
            response = await admin.create_topics(
                [NewTopic(name, num_partitions=1, replication_factor=1) for name in names]
            )
            results = response.to_object()["topic_errors"]
            created_topics = [topic["topic"] for topic in results if not topic["error_code"]]
            errors = [topic for topic in results if topic["error_code"]]
            assert not errors, f"Could not create Kafka topics: {errors}"
            yield
        finally:
            if created_topics:
                await admin.delete_topics(created_topics)
    finally:
        await admin.close()


@pytest_asyncio.fixture
async def consumer(config: Config, kafka_topics: None) -> AsyncIterator[AIOKafkaConsumer]:
    async with AIOKafkaConsumer(
        config.kafka.generated_reports_topic,
        bootstrap_servers=config.kafka.bootstrap_servers,
        auto_offset_reset="earliest",
        request_timeout_ms=5000,
    ) as consumer:
        yield consumer


class MockSummarizer(Summarizer):
    def __init__(self) -> None:
        self.summarize_mock = AsyncMock(return_value=REPORT_TEXT)

    async def summarize(self, activity: UserTaskActivity) -> str:
        return await self.summarize_mock(activity)


@pytest.fixture(scope="class")
def summarizer() -> MockSummarizer:
    return MockSummarizer()


@pytest.fixture(scope="class")
def fastream_app(config: Config, summarizer: MockSummarizer) -> FastStream:
    provider = SummarizatorProvider()
    provider.provide(
        lambda: summarizer,
        provides=Summarizer,
        scope=Scope.APP,
        override=True,
    )
    return create_app(config, provider=provider)


@pytest.mark.asyncio
class TestKafkaSummarizator:
    async def test_publishes_generated_report(
        self,
        config: Config,
        fastream_app: FastStream,
        consumer: AIOKafkaConsumer,
        summarizer: MockSummarizer,
    ) -> None:
        kafka = config.kafka
        metadata = {
            "report_date": "2026-01-15",
            "user": {"email": "alice@example.test", "name": "Alice"},
            "monthly_statistics": {"completed": 2, "remaining": 1, "overdue": 0},
            "overdue_tasks": [],
            "upcoming_tasks": [{"name": "Проверить отчёт", "due_ts": "2026-01-16T12:00:00Z"}],
        }
        activity = [
            {
                "task_id": str(uuid4()),
                "events": [{"action": "created", "details": {"name": "Проверить отчёт"}}],
            }
        ]
        payload = {**metadata, "activity": activity}
        key = b"alice@example.test"
        test_id = uuid4().hex
        async with fastream_app:
            await fastream_app.broker.publish(
                payload, kafka.user_task_activity_topic, key=key, headers={"x-test-id": test_id}
            )
            try:
                message = await asyncio.wait_for(consumer.getone(), timeout=10)
            except TimeoutError:
                pytest.fail(f"No report received from Kafka topic {kafka.generated_reports_topic!r}")

        summarizer.summarize_mock.assert_awaited_once_with(UserTaskActivity.model_validate(payload))
        assert message.key == key
        assert ("x-test-id", test_id.encode()) in message.headers
        assert json.loads(message.value) == {**metadata, "activity": REPORT_TEXT}
