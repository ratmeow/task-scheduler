import asyncio

from celery import Celery, current_app
from celery.signals import worker_process_init, worker_process_shutdown
from dishka import AsyncContainer, Provider, make_async_container

from task_scheduler.config import Config


class CeleryRuntime:
    def __init__(self, container: AsyncContainer):
        self.container = container
        self.loop = asyncio.new_event_loop()

    def run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    def close(self):
        try:
            self.run(self.container.close())
        finally:
            self.loop.close()


class WorkerApp(Celery):
    _runtime: CeleryRuntime | None = None

    def configure_runtime(self, config: Config, provider: Provider) -> None:
        self._runtime_config = config
        self._provider = provider
        worker_process_init.connect(self._initialize_runtime)
        worker_process_shutdown.connect(self._close_runtime)

    @property
    def runtime(self) -> CeleryRuntime:
        if self._runtime is None:
            raise RuntimeError("The Celery worker runtime is available only in an initialized worker process")
        return self._runtime

    def _initialize_runtime(self, **kwargs) -> None:
        if current_app._get_current_object() is self and self._runtime is None:
            container = make_async_container(self._provider, context={Config: self._runtime_config})
            self._runtime = CeleryRuntime(container=container)

    def _close_runtime(self, **kwargs) -> None:
        runtime = self._runtime
        if runtime is not None:
            self._runtime = None
            runtime.close()
