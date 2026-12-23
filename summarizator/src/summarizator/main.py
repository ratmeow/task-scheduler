from dishka import Provider, make_async_container
from dishka_faststream import setup_dishka
from faststream import FastStream
from faststream.kafka import KafkaBroker

from summarizator.config import Config
from summarizator.controllers.kafka import create_router
from summarizator.ioc import SummarizatorProvider


def create_app(config: Config | None = None, provider: Provider | None = None) -> FastStream:

    config = config or Config()
    provider = provider or SummarizatorProvider()
    broker = KafkaBroker(config.kafka.bootstrap_servers, acks="all")
    broker.include_router(create_router(config.kafka))

    app = FastStream(broker)
    container = make_async_container(provider, context={Config: config})
    setup_dishka(container, app=app, auto_inject=True, finalize_container=True)
    return app
