from json import loads

from dishka_faststream import FromDishka, inject
from faststream.kafka import KafkaMessage, KafkaResponse, KafkaRouter
from faststream.middlewares import AckPolicy
from summarizator.application.interactors import GenerateReportInteractor
from summarizator.config import KafkaConfig


def create_router(config: KafkaConfig) -> KafkaRouter:
    router = KafkaRouter()

    @router.subscriber(
        config.user_task_activity_topic,
        group_id=config.group_id,
        auto_offset_reset="earliest",
        ack_policy=AckPolicy.NACK_ON_ERROR,
        no_reply=True,
    )
    @router.publisher(config.generated_reports_topic)
    @inject
    async def handle_user_task_activity(
        message: KafkaMessage,
        interactor: FromDishka[GenerateReportInteractor],
    ) -> KafkaResponse:
        await interactor(loads(message.body))
        return KafkaResponse(message.body, key=message.raw_message.key, headers=message.raw_headers)

    return router
