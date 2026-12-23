from collections.abc import Iterator
from time import monotonic, sleep
from uuid import uuid4

import pytest
from celery.beat import Scheduler
from kombu import Connection, Queue
from kombu.message import Message

from task_scheduler.config import Config, RabbitMQConfig
from task_scheduler.infrastructure.messaging.email_publisher import CeleryEmailPublisher, create_email_celery
from task_scheduler.main import create_scheduler_app


@pytest.fixture
def rabbitmq_config(config: Config) -> RabbitMQConfig:
    suffix = uuid4().hex
    return config.rabbitmq.model_copy(
        update={
            "email_queue": f"test-emails-{suffix}",
            "user_activities_queue": f"test-user-activities-{suffix}",
        }
    )


@pytest.fixture
def rabbitmq_connection(rabbitmq_config: RabbitMQConfig) -> Iterator[Connection]:
    with Connection(rabbitmq_config.amqp_url, connect_timeout=5, transport_options={"read_timeout": 5}) as connection:
        connection.ensure_connection(max_retries=0)
        try:
            yield connection
        finally:
            with connection.channel() as channel:
                for name in (rabbitmq_config.email_queue, rabbitmq_config.user_activities_queue):
                    channel.queue_delete(queue=name)
                    channel.exchange_delete(exchange=name)


@pytest.fixture
def email_publisher(rabbitmq_config: RabbitMQConfig) -> Iterator[CeleryEmailPublisher]:
    with create_email_celery(rabbitmq_config) as app:
        yield CeleryEmailPublisher(app)


@pytest.fixture
def scheduler(config: Config, rabbitmq_config: RabbitMQConfig) -> Iterator[Scheduler]:
    with create_scheduler_app(config.model_copy(update={"rabbitmq": rabbitmq_config})) as app:
        scheduler = Scheduler(app=app)
        try:
            yield scheduler
        finally:
            scheduler.close()


def receive_message(connection: Connection, queue_name: str) -> Message:
    with connection.channel() as channel:
        queue = Queue(queue_name, channel=channel)
        queue.queue_declare(passive=True)
        deadline = monotonic() + 5
        while monotonic() < deadline:
            message = queue.get(accept=["json"])
            if message is not None:
                message.ack()
                return message
            sleep(0.05)

    pytest.fail(f"No message received from RabbitMQ queue {queue_name!r}")


class TestCeleryEmailPublisher:
    async def test_publishes_email_task(
        self,
        rabbitmq_connection: Connection,
        rabbitmq_config: RabbitMQConfig,
        email_publisher: CeleryEmailPublisher,
    ):
        recipient = "alice@example.test"
        context = {"login": "alice"}

        task_id = await email_publisher.publish(notification_type="welcome", recipient=recipient, context=context)

        message = receive_message(rabbitmq_connection, rabbitmq_config.email_queue)
        args, kwargs, _ = message.payload
        assert message.headers["task"] == "email.send"
        assert message.headers["id"] == task_id
        assert not args
        assert kwargs == {"notification_type": "welcome", "recipient": recipient, "context": context}


class TestCeleryBeat:
    def test_publishes_collect_user_activity_task(
        self,
        rabbitmq_connection: Connection,
        rabbitmq_config: RabbitMQConfig,
        scheduler: Scheduler,
    ):
        task_name = "user_task_activities.collect"

        scheduler.apply_async(scheduler.schedule[task_name])

        message = receive_message(rabbitmq_connection, rabbitmq_config.user_activities_queue)
        args, kwargs, _ = message.payload
        assert message.headers["task"] == task_name
        assert message.delivery_info["routing_key"] == task_name
        assert not args
        assert not kwargs
