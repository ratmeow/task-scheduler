from os import environ

from celery import Celery
from celery.signals import (
    worker_process_init,
    worker_process_shutdown,
)
from dishka import Provider, make_async_container
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI
from faststream import FastStream
from faststream.kafka import KafkaBroker, KafkaMessage
from faststream.middlewares import AckPolicy
from kombu import Exchange, Queue

from task_scheduler.config import Config, KafkaConfig, RabbitMQConfig
from task_scheduler.controllers.http.exceptions import register_exception_handlers
from task_scheduler.controllers.http.handlers import router
from task_scheduler.controllers.worker.const import COLLECT_TASK_NAME
from task_scheduler.controllers.worker.runtime import CeleryRuntime
from task_scheduler.controllers.worker.scheduler import create_scheduler_app
from task_scheduler.controllers.worker.tasks import CollectUserActivityTask, SendEmailTask
from task_scheduler.infrastructure.messaging.email_publisher import CeleryEmailPublisher, create_email_celery
from task_scheduler.infrastructure.messaging.schemas import GeneratedReport
from task_scheduler.ioc import AppProvider


def create_fastapi_app(config: Config | None = None, provider: Provider | None = None) -> FastAPI:
    config = Config() if config is None else config
    provider = AppProvider() if provider is None else provider

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app=app)

    container = make_async_container(provider, context={Config: config})
    setup_dishka(container=container, app=app)
    return app


def create_faststream_report_app() -> FastStream:
    kafka = KafkaConfig(**environ)
    rabbitmq = RabbitMQConfig(**environ)
    celery = create_email_celery(rabbitmq)
    publisher = CeleryEmailPublisher(celery)
    broker = KafkaBroker(kafka.bootstrap_servers)

    @broker.subscriber(
        kafka.generated_reports_topic,
        group_id=kafka.report_email_group_id,
        auto_offset_reset="earliest",
        ack_policy=AckPolicy.ACK_FIRST,
        no_reply=True,
    )
    async def handle_generated_report(message: KafkaMessage) -> None:
        report = GeneratedReport.model_validate_json(message.body)
        await publisher.publish(
            notification_type="report", recipient=report.user.email, context=report.model_dump(mode="json")
        )

    app = FastStream(broker)
    app.after_shutdown(celery.close)
    return app


def create_async_worker() -> Celery:
    config = Config()
    rabbitmq = config.rabbitmq
    app = Celery(
        "worker",
        broker=rabbitmq.amqp_url,
        set_as_current=False,
    )
    app.conf.task_queues = (
        Queue("celery"),
        Queue(
            rabbitmq.email_queue,
            Exchange(rabbitmq.email_queue, type="direct"),
            routing_key=rabbitmq.email_queue,
        ),
        Queue(
            rabbitmq.user_activities_queue,
            Exchange(rabbitmq.user_activities_queue, type="topic", durable=True),
            routing_key=COLLECT_TASK_NAME,
            durable=True,
        ),
    )

    @worker_process_init.connect(weak=False)
    def initialize(**kwargs):
        app.runtime = CeleryRuntime(
            container=make_async_container(AppProvider(), context={Config: config}),
        )

    @worker_process_shutdown.connect(weak=False)
    def shutdown(**kwargs):
        runtime = getattr(app, "runtime", None)

        if runtime is not None:
            runtime.close()

    app.register_task(CollectUserActivityTask())
    app.register_task(SendEmailTask())

    app.start(
        [
            "worker",
            "--pool=prefork",
            f"--concurrency={config.celery.concurrency}",
            "--loglevel=INFO",
        ]
    )

    return app


def create_beat(schedule_file: str = "celerybeat-schedule") -> None:
    config = RabbitMQConfig(**environ)
    with create_scheduler_app(config) as celery:
        celery.start(["beat", "--loglevel=INFO", f"--schedule={schedule_file}"])
