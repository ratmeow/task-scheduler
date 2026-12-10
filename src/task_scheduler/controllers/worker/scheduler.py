from celery import Celery
from celery.schedules import crontab
from kombu import Exchange, Queue

from task_scheduler.config import RabbitMQConfig
from task_scheduler.controllers.worker.const import COLLECT_TASK_NAME


def create_scheduler_app(config: RabbitMQConfig) -> Celery:
    app = Celery(main="task_scheduler_beat", broker=config.amqp_url, set_as_current=False)
    app.conf.update(
        timezone="UTC",
        task_serializer="json",
        task_protocol=2,
        task_queues=(
            Queue(
                config.user_activities_queue,
                Exchange(config.user_activities_queue, type="topic", durable=True),
                routing_key=COLLECT_TASK_NAME,
                durable=True,
            ),
        ),
        task_routes={
            COLLECT_TASK_NAME: {"queue": config.user_activities_queue, "routing_key": COLLECT_TASK_NAME},
        },
        beat_schedule={
            COLLECT_TASK_NAME: {
                "task": COLLECT_TASK_NAME,
                "schedule": crontab(hour=16, minute=51),
                "options": {"ignore_result": True},
            },
        },
    )
    return app
