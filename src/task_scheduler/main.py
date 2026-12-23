from celery import Celery
from celery.schedules import crontab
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
from task_scheduler.controllers.worker.runtime import WorkerApp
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


def create_worker_app(config: Config | None = None, provider: Provider | None = None) -> WorkerApp:
    config = Config() if config is None else config
    provider = AppProvider() if provider is None else provider

    rabbitmq = config.rabbitmq
    app = WorkerApp(main="worker", broker=rabbitmq.amqp_url, set_as_current=False)
    app.conf.update(
        worker_concurrency=config.celery.concurrency,
        task_queues=(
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
        ),
    )

    app.configure_runtime(config=config, provider=provider)
    app.register_task(CollectUserActivityTask())
    app.register_task(SendEmailTask())
    return app


def create_scheduler_app(config: Config | None = None) -> Celery:
    config = Config() if config is None else config
    rabbitmq = config.rabbitmq

    app = Celery(main="task_scheduler_beat", broker=rabbitmq.amqp_url, set_as_current=False)
    queue = Queue(
        rabbitmq.user_activities_queue,
        Exchange(rabbitmq.user_activities_queue, type="topic", durable=True),
        routing_key=COLLECT_TASK_NAME,
        durable=True,
    )
    app.conf.update(
        timezone="UTC",
        task_serializer="json",
        task_protocol=2,
        task_queues=(queue,),
        task_routes={
            COLLECT_TASK_NAME: {"queue": queue.name, "routing_key": queue.routing_key},
        },
        beat_schedule={
            COLLECT_TASK_NAME: {
                "task": COLLECT_TASK_NAME,
                "schedule": crontab(hour=19, minute=10),
                "options": {"ignore_result": True},
            },
        },
    )
    return app


def run_async_worker(config: Config | None = None) -> None:
    with create_worker_app(config=config) as app:
        app.start(["worker", "--pool=prefork", "--loglevel=INFO"])


def run_beat(config: Config | None = None) -> None:
    with create_scheduler_app(config=config) as app:
        app.start(["beat", "--loglevel=INFO"])
