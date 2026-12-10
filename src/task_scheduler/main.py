from os import environ

from celery import Celery
from celery.signals import (
    worker_process_init,
    worker_process_shutdown,
)
from dishka import make_async_container
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI
from kombu import Exchange, Queue

from task_scheduler.config import Config, RabbitMQConfig
from task_scheduler.controllers.http.exceptions import register_exception_handlers
from task_scheduler.controllers.http.handlers import router
from task_scheduler.controllers.worker.const import COLLECT_TASK_NAME
from task_scheduler.controllers.worker.runtime import CeleryRuntime
from task_scheduler.controllers.worker.scheduler import create_scheduler_app
from task_scheduler.controllers.worker.tasks import CollectUserActivityTask, SendEmailTask
from task_scheduler.ioc import AppProvider


def create_app():
    config = Config()

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app=app)

    container = make_async_container(AppProvider(), context={Config: config})
    setup_dishka(container=container, app=app)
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
        # Drain email tasks published before the dedicated queue was introduced.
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

    app.worker_main(
        [
            "worker",
            "--pool=prefork",
            "--concurrency=4",
            "--loglevel=INFO",
        ]
    )

    return app


def create_beat(schedule_file: str = "celerybeat-schedule") -> None:
    config = RabbitMQConfig(**environ)
    with create_scheduler_app(config) as celery:
        celery.start(["beat", "--loglevel=INFO", f"--schedule={schedule_file}"])
