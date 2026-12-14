from celery import Celery
from starlette.concurrency import run_in_threadpool

from task_scheduler.config import RabbitMQConfig
from task_scheduler.controllers.worker.const import SEND_EMAIL_TASK_NAME
from task_scheduler.infrastructure.interfaces import NotificationType


def create_email_celery(config: RabbitMQConfig) -> Celery:
    celery = Celery(main="app", broker=config.amqp_url, set_as_current=False)
    celery.conf.task_routes = {SEND_EMAIL_TASK_NAME: {"queue": config.email_queue}}
    return celery


class CeleryEmailPublisher:
    def __init__(self, celery: Celery):
        self._celery = celery

    async def publish(self, notification_type: NotificationType, recipient: str, context: dict) -> str:
        result = await run_in_threadpool(
            self._celery.send_task,
            SEND_EMAIL_TASK_NAME,
            kwargs={
                "notification_type": notification_type,
                "recipient": recipient,
                "context": context,
            },
        )

        return result.id
