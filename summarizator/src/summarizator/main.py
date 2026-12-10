from dishka import make_async_container
from dishka_faststream import setup_dishka
from faststream import FastStream
from faststream.kafka import KafkaBroker

from summarizator.config import Config
from summarizator.controllers.kafka import create_router
from summarizator.ioc import SummarizatorProvider


def create_app(config: Config | None = None) -> FastStream:
    kafka = (config or Config()).kafka
    broker = KafkaBroker(kafka.bootstrap_servers, acks="all")
    broker.include_router(create_router(kafka))

    app = FastStream(broker)
    container = make_async_container(SummarizatorProvider())
    setup_dishka(container, app=app, finalize_container=True)
    return app
