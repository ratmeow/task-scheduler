from celery import Task

from task_scheduler.application.interactors import CollectUserActivityInteractor

from .const import COLLECT_TASK_NAME
from .runtime import CeleryRuntime


class AsyncTask(Task):
    abstract = True

    @property
    def runtime(self) -> CeleryRuntime:
        return self.app.runtime


class CollectUserActivityTask(AsyncTask):
    name = COLLECT_TASK_NAME

    def run(self, user_id: int) -> None:
        self.runtime.run(self.execute())

    async def execute(self) -> None:
        async with self.runtime.container() as scope:
            interactor = await scope.get(
                CollectUserActivityInteractor,
            )
            await interactor()
