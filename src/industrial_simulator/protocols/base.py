"""Small shared lifecycle/diagnostic surface; protocol mappings remain specific."""
import asyncio

class ProtocolInterface:
    def __init__(self, desired_enabled=True, readable=None):
        self.desired_enabled = desired_enabled
        self.readable = readable or (lambda: True)
        self.error = None
        self.active = False
        self.stopping = False
        self.worker = None
        self.on_failure = lambda error: None

    def ready(self):
        return self.active and self.error is None and self.readable()

    def failed(self, error):
        if not self.stopping and self.error is None:
            self.error = str(error)
            self.active = False
            self.on_failure(self.error)

    def watch(self, coroutine):
        task = asyncio.create_task(coroutine, name='protocol-worker')
        self.worker = task
        def done(task):
            error = None if task.cancelled() else task.exception()
            if self.worker is task and not self.stopping and not task.cancelled():
                self.failed(error or 'Interface worker terminated unexpectedly')
        task.add_done_callback(done)

    async def stop_worker(self):
        self.stopping = True
        if self.worker and not self.worker.done():
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)

    async def set_enabled(self, enabled):
        if enabled:
            await self.start()
        else:
            await self.stop()
