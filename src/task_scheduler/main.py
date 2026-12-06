from os import environ

from celery import Celery
from celery.signals import (
    worker_process_init,
    worker_process_shutdown,
)
from dishka import make_async_container, make_container
from dishka.integrations.celery import setup_dishka as celery_dishka
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI

from task_scheduler.config import Config, RabbitMQConfig
from task_scheduler.ioc import AppProvider, WorkerProvider
from task_scheduler.presentation.exceptions import register_exception_handlers
from task_scheduler.presentation.handlers import router
from task_scheduler.scheduler import create_scheduler_app
from task_scheduler.worker.runtime import CeleryRuntime
from task_scheduler.worker.tasks import CollectUserActivityTask


def create_app():
    config = Config()

    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app=app)

    container = make_async_container(AppProvider(), context={Config: config})
    setup_dishka(container=container, app=app)
    return app


def create_worker() -> None:
    config = Config()

    celery = Celery(
        main="app",
        broker=config.rabbitmq.amqp_url,
    )
    celery.conf.imports = ("task_scheduler.presentation.tasks",)
    container = make_container(WorkerProvider(), context={Config: config})
    celery_dishka(container=container, app=celery)
    try:
        celery.worker_main(
            [
                "worker",
                "--loglevel=INFO",
            ]
        )
    finally:
        container.close()


def create_async_worker() -> Celery:
    config = Config()
    app = Celery(
        "worker",
        broker=config.rabbitmq.amqp_url,
        set_as_current=False,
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
