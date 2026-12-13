from html import escape

from celery import Task

from task_scheduler.application.interactors import CollectUserActivityInteractor
from task_scheduler.infrastructure.interfaces import EmailSender, NotificationType, UserTaskActivityPublisher
from task_scheduler.infrastructure.messaging.const import EMAIL_TEMPLATES

from .const import COLLECT_TASK_NAME, SEND_EMAIL_TASK_NAME
from .runtime import CeleryRuntime


class AsyncTask(Task):
    abstract = True

    @property
    def runtime(self) -> CeleryRuntime:
        return self.app.runtime


class CollectUserActivityTask(AsyncTask):
    name = COLLECT_TASK_NAME

    def run(self) -> None:
        self.runtime.run(self.execute())

    async def execute(self) -> None:
        container = self.runtime.container
        async with container() as scope:
            interactor = await scope.get(CollectUserActivityInteractor)
            activities = await interactor()

        if activities:
            publisher = await container.get(UserTaskActivityPublisher)
            for activity in activities:
                await publisher.publish(activity)


class SendEmailTask(AsyncTask):
    name = SEND_EMAIL_TASK_NAME

    def run(self, notification_type: NotificationType, recipient: str, context: dict) -> None:
        self.runtime.run(self.execute(notification_type, recipient, context))

    async def execute(self, notification_type: NotificationType, recipient: str, context: dict) -> None:
        template = EMAIL_TEMPLATES[notification_type]
        escaped_context = {key: escape(str(value)) for key, value in context.items()}
        content = template.format(**escaped_context)
        async with self.runtime.container() as scope:
            sender = await scope.get(EmailSender)
            await sender.send(recipient=recipient, content=content)
