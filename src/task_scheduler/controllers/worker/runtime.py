import asyncio

from dishka import AsyncContainer


class CeleryRuntime:
    def __init__(self, container: AsyncContainer):
        self.container = container
        self.loop = asyncio.new_event_loop()

    def run(self, coroutine):
        return self.loop.run_until_complete(coroutine)

    def close(self):
        try:
            self.run(self.container.close())
        finally:
            self.loop.close()
