from os import environ

from pydantic import BaseModel, Field, SecretStr


class KafkaConfig(BaseModel):
    bootstrap_servers: str = Field(default="localhost:9092", validation_alias="KAFKA_BOOTSTRAP_SERVERS")
    user_task_activity_topic: str = Field(
        default="user-task-activity", validation_alias="KAFKA_USER_TASK_ACTIVITY_TOPIC"
    )
    generated_reports_topic: str = Field(default="generated-reports", validation_alias="KAFKA_GENERATED_REPORTS_TOPIC")
    group_id: str = Field(default="summarizator", validation_alias="KAFKA_SUMMARIZATOR_GROUP_ID")


class OpenRouterConfig(BaseModel):
    model: str = Field(validation_alias="OPENROUTER_MODEL")
    api_key: SecretStr = Field(validation_alias="OPENROUTER_API_KEY")


class Config(BaseModel):
    kafka: KafkaConfig = Field(default_factory=lambda: KafkaConfig(**environ))
    openrouter: OpenRouterConfig = Field(default_factory=lambda: OpenRouterConfig(**environ))
