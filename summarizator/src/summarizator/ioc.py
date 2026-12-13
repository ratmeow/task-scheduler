from collections.abc import AsyncIterator

from dishka import Provider, Scope, from_context, provide
from httpx import AsyncClient

from summarizator.application.interactors import GenerateReportInteractor
from summarizator.application.interfaces import Summarizer
from summarizator.config import Config
from summarizator.infrastructure.summarizer.llm import LLMSummarizer


class SummarizatorProvider(Provider):
    config = from_context(provides=Config, scope=Scope.APP)
    generate_report = provide(GenerateReportInteractor, scope=Scope.REQUEST)

    @provide(scope=Scope.APP)
    async def http_client(self) -> AsyncIterator[AsyncClient]:
        async with AsyncClient(timeout=60.0) as client:
            yield client

    @provide(scope=Scope.APP)
    def summarizer(self, client: AsyncClient, config: Config) -> Summarizer:
        return LLMSummarizer(client, config.openrouter)
