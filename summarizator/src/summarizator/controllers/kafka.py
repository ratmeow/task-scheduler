from dishka_faststream import FromDishka
from faststream.kafka import KafkaMessage, KafkaResponse, KafkaRouter
from faststream.middlewares import AckPolicy
from summarizator.application.dto import UserTaskActivity
from summarizator.application.interactors import GenerateReportInteractor
from summarizator.config import KafkaConfig


async def handle_user_task_activity(
    message: KafkaMessage,
    interactor: FromDishka[GenerateReportInteractor],
) -> KafkaResponse:
    activity = UserTaskActivity.model_validate_json(message.body)
    report = await interactor(activity)
    return KafkaResponse(
        body=report.model_dump(mode="json"),
        key=message.raw_message.key,
        headers=message.raw_headers,
    )


def create_router(config: KafkaConfig) -> KafkaRouter:
    router = KafkaRouter()
    publish_report = router.publisher(config.generated_reports_topic)

    router.subscriber(
        config.user_task_activity_topic,
        group_id=config.group_id,
        auto_offset_reset="earliest",
        ack_policy=AckPolicy.NACK_ON_ERROR,
        no_reply=True,
    )(publish_report(handle_user_task_activity))

    return router
