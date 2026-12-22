from celery import Celery
from celery.signals import (
    worker_process_init,
    worker_process_shutdown,
)
from dishka import Provider, make_async_container
from dishka.integrations.fastapi import setup_dishka as setup_fastapi
from dishka_faststream import setup_dishka as setup_faststream
from fastapi import FastAPI
from faststream import FastStream
from faststream.kafka import KafkaBroker
from kombu import Exchange, Queue

from task_scheduler.config import Config
from task_scheduler.controllers.amqp.handlers import create_report_router
from task_scheduler.controllers.http.exceptions import register_exception_handlers
from task_scheduler.controllers.http.handlers import router
from task_scheduler.controllers.worker.const import COLLECT_TASK_NAME
from task_scheduler.controllers.worker.runtime import CeleryRuntime
from task_scheduler.controllers.worker.scheduler import create_scheduler_app
from task_scheduler.controllers.worker.tasks import CollectUserActivityTask, SendEmailTask
from task_scheduler.ioc import AppProvider


def create_fastapi_app(config: Config | None = None, provider: Provider | None = None) -> FastAPI:
    config = Config() if config is None else config
    provider = AppProvider() if provider is None else provider

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app=app)

    container = make_async_container(provider, context={Config: config})
    setup_fastapi(container=container, app=app)
    return app


def create_faststream_report_app(config: Config | None = None, provider: Provider | None = None) -> FastStream:
    config = Config() if config is None else config
    provider = AppProvider() if provider is None else provider

    broker = KafkaBroker(config.kafka.bootstrap_servers)
    broker.include_router(create_report_router(config.kafka))

    app = FastStream(broker)
    container = make_async_container(provider, context={Config: config})
    setup_faststream(container=container, app=app, auto_inject=True, finalize_container=True)
    return app


def create_async_worker(config: Config | None = None) -> Celery:
    config = Config() if config is None else config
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


def create_beat(config: Config | None = None) -> None:
    config = Config() if config is None else config

    with create_scheduler_app(config=config.rabbitmq) as celery:
        celery.start(["beat", "--loglevel=INFO"])
