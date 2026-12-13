import ssl
from asyncio import to_thread
from email.message import EmailMessage
from smtplib import SMTP_SSL

from task_scheduler.config import EmailClientConfig


class ResendEmailSender:
    def __init__(self, config: EmailClientConfig) -> None:
        self.config = config

    async def send(self, recipient: str, content: str) -> None:
        await to_thread(self._send, recipient, content)

    def _send(self, recipient: str, content: str) -> None:
        message = EmailMessage()
        message["From"] = self.config.sender
        message["To"] = recipient
        message["Subject"] = "Task Scheduler"
        message.set_content(content, subtype="html")
        with SMTP_SSL(
            host=self.config.smtp_host,
            port=self.config.smtp_port,
            timeout=10.0,
            context=ssl.create_default_context(),
        ) as client:
            client.login("resend", self.config.api_key.get_secret_value())
            client.send_message(message)
