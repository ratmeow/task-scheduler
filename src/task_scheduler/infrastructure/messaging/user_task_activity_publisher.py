from faststream.kafka import KafkaBroker
from pydantic_core import to_jsonable_python

from task_scheduler.application.dto import UserTaskActivity


class KafkaUserTaskActivityPublisher:
    def __init__(self, broker: KafkaBroker, topic: str):
        self._publisher = broker.publisher(topic)

    async def publish(self, activity: UserTaskActivity) -> None:
        await self._publisher.publish(
            to_jsonable_python(activity),
            key=activity.user.email.encode("utf-8"),
        )
