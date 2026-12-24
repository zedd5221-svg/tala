"""One thread for everything that waits on the network. The UI thread never waits."""
import asyncio
import threading

import httpx
from PySide6.QtCore import QObject, Qt, Signal


class Background(QObject):
    _finished = Signal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._finished.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, name="network", daemon=True).start()
        self.client = httpx.AsyncClient()

    def run(self, work, then):
        """Runs a coroutine there and `then(future)` here. Cancel it with future.cancel()."""
        future = asyncio.run_coroutine_threadsafe(work, self._loop)
        future.add_done_callback(lambda done: self._finished.emit(then, done))
        return future

    def _deliver(self, then, done):
        then(done)

    def call_soon(self, function):
        """From that thread back to this one."""
        self._finished.emit(lambda _: function(), None)

    def close(self):
        async def stop():
            for task in asyncio.all_tasks():
                if task is not asyncio.current_task():
                    task.cancel()
            await self.client.aclose()
        try:
            asyncio.run_coroutine_threadsafe(stop(), self._loop).result(3)
        except TimeoutError:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
