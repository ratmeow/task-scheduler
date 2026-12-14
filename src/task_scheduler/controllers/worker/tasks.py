from datetime import UTC
from html import escape

from celery import Task

from task_scheduler.application.dto import TaskDeadline
from task_scheduler.application.interactors import CollectUserActivityInteractor
from task_scheduler.infrastructure.interfaces import EmailSender, NotificationType, UserTaskActivityPublisher
from task_scheduler.infrastructure.messaging.const import EMAIL_TEMPLATES
from task_scheduler.infrastructure.messaging.schemas import GeneratedReport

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
        if notification_type == "report":
            report = GeneratedReport.model_validate(context)
            content = template.format(
                report_date=report.report_date.isoformat(),
                activity=escape(report.activity),
                completed=report.monthly_statistics.completed,
                remaining=report.monthly_statistics.remaining,
                overdue=report.monthly_statistics.overdue,
                overdue_tasks=_render_deadlines(report.overdue_tasks),
                upcoming_tasks=_render_deadlines(report.upcoming_tasks),
            )
        else:
            escaped_context = {key: escape(str(value)) for key, value in context.items()}
            content = template.format(**escaped_context)
        async with self.runtime.container() as scope:
            sender = await scope.get(EmailSender)
            await sender.send(recipient=recipient, content=content)


def _render_deadlines(tasks: list[TaskDeadline]) -> str:
    if not tasks:
        return "<p>None</p>"

    items = []
    for task in tasks:
        due_ts = task.due_ts
        if due_ts.tzinfo is None:
            due_ts = due_ts.replace(tzinfo=UTC)
        deadline = due_ts.astimezone(UTC).replace(tzinfo=None).isoformat(sep=" ")
        items.append(f"<li>{escape(task.name)} — {deadline} UTC</li>")
    return "<ul>" + "".join(items) + "</ul>"
