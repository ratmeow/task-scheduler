from dishka_faststream import FromDishka
from faststream.kafka import KafkaRouter
from faststream.middlewares import AckPolicy

from task_scheduler.config import KafkaConfig
from task_scheduler.infrastructure.interfaces import EmailPublisher
from task_scheduler.infrastructure.messaging.schemas import GeneratedReport


async def handle_generated_report(data: GeneratedReport, publisher: FromDishka[EmailPublisher]) -> None:
    await publisher.publish(notification_type="report", recipient=data.user.email, context=data.model_dump(mode="json"))


def create_report_router(config: KafkaConfig) -> KafkaRouter:
    router = KafkaRouter()

    router.subscriber(
        config.generated_reports_topic,
        group_id=config.report_email_group_id,
        auto_offset_reset="earliest",
        ack_policy=AckPolicy.ACK_FIRST,
        no_reply=True,
    )(handle_generated_report)

    return router
