from os import environ

from pydantic import BaseModel, Field, SecretStr


class AuthConfig(BaseModel):
    access_token_alg: str = Field(default="HS256", validation_alias="ACCESS_TOKEN_ALGORITHM")
    access_token_secret: SecretStr = Field(validation_alias="ACCESS_TOKEN_SECRET")
    access_token_lifetime_s: int = Field(default=86400, validation_alias="ACCESS_TOKEN_LIFETIME_S")

    refresh_token_lifetime_s: int = Field(default=2592000, validation_alias="REFRESH_TOKEN_LIFETIME_S")
    cookie_secure: bool = Field(default=False, validation_alias="COOKIE_SECURE")


class PostgresConfig(BaseModel):
    user: str = Field(validation_alias="POSTGRES_USER")
    password: SecretStr = Field(validation_alias="POSTGRES_PASSWORD")
    db: str = Field(validation_alias="POSTGRES_DB")
    host: str = Field(validation_alias="POSTGRES_HOST")
    port: str = Field(validation_alias="POSTGRES_PORT")

    @property
    def pg_async_url(self):
        return f"postgresql+asyncpg://{self.user}:{self.password.get_secret_value()}@{self.host}:{self.port}/{self.db}"


class RedisConfig(BaseModel):
    host: str = Field(validation_alias="REDIS_HOST")
    port: int = Field(validation_alias="REDIS_PORT")


class RabbitMQConfig(BaseModel):
    host: str = Field(validation_alias="RABBITMQ_HOST")
    port: int = Field(validation_alias="RABBITMQ_PORT")
    user: str = Field(validation_alias="RABBITMQ_USER")
    password: SecretStr = Field(validation_alias="RABBITMQ_PASSWORD")
    vhost: str = Field(validation_alias="RABBITMQ_VHOST")
    user_activities_queue: str = Field(default="user-activities", validation_alias="USER_ACTIVITIES_QUEUE")
    email_queue: str = Field(default="emails", validation_alias="EMAIL_QUEUE")

    @property
    def amqp_url(self) -> str:
        return f"amqp://{self.user}:{self.password.get_secret_value()}@{self.host}:{self.port}/{self.vhost}"


class CeleryWorkerConfig(BaseModel):
    concurrency: int = Field(default=4, ge=1, validation_alias="CELERY_WORKER_CONCURRENCY")


class KafkaConfig(BaseModel):
    bootstrap_servers: str = Field(default="localhost:9092", validation_alias="KAFKA_BOOTSTRAP_SERVERS")
    user_task_activity_topic: str = Field(
        default="user-task-activity", validation_alias="KAFKA_USER_TASK_ACTIVITY_TOPIC"
    )
    generated_reports_topic: str = Field(default="generated-reports", validation_alias="KAFKA_GENERATED_REPORTS_TOPIC")
    report_email_group_id: str = Field(default="report-email", validation_alias="KAFKA_REPORT_EMAIL_GROUP_ID")


class EmailClientConfig(BaseModel):
    smtp_host: str = Field(default="smtp.resend.com", validation_alias="RESEND_SMTP_HOST")
    smtp_port: int = Field(default=465, validation_alias="RESEND_SMTP_PORT")
    api_key: SecretStr = Field(validation_alias="RESEND_API_KEY")
    sender: str = Field(validation_alias="RESEND_SENDER")


class Config(BaseModel):
    postgres: PostgresConfig = Field(default_factory=lambda: PostgresConfig(**environ))
    redis: RedisConfig = Field(default_factory=lambda: RedisConfig(**environ))
    rabbitmq: RabbitMQConfig = Field(default_factory=lambda: RabbitMQConfig(**environ))
    celery: CeleryWorkerConfig = Field(default_factory=lambda: CeleryWorkerConfig(**environ))
    kafka: KafkaConfig = Field(default_factory=lambda: KafkaConfig(**environ))
    auth: AuthConfig = Field(default_factory=lambda: AuthConfig(**environ))
    email: EmailClientConfig = Field(default_factory=lambda: EmailClientConfig(**environ))
