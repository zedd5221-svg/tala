"""Getting the speech files, with progress for Settings. models.py does the work, in another thread."""
import asyncio
import threading
import traceback

from PySide6.QtCore import QObject, Qt, Signal

import models


class Stopped(Exception):
    pass


class Downloads(QObject):
    changed = Signal()
    finished = Signal()
    _moved = Signal(int)            # from the other thread

    def __init__(self, background, ears, parent=None):
        super().__init__(parent)
        self._net, self._ears = background, ears
        self._job, self._stop = None, threading.Event()
        self._megabytes, self._total, self._problem = 0, 0, ""
        self._moved.connect(self._move, Qt.ConnectionType.QueuedConnection)
        ears.changed.connect(self.changed)      # another size needs other files

    def missing(self):
        return [part for part in ("wake", self._ears.size) if not models.here(part)]

    def settings(self):
        missing = self.missing()
        return {"here": not missing, "busy": self._job is not None, "done": self._megabytes,
                "total": self._total if self._job else sum(models.size_mb(part) for part in missing), "problem": self._problem}

    def get(self):
        if self._job or not self.missing():
            return
        parts = self.missing()
        self._megabytes, self._total, self._problem = 0, sum(models.size_mb(part) for part in parts), ""
        self._stop.clear()
        self._job = self._net.run(asyncio.to_thread(models.fetch, parts, self._progress), self._done)
        self.changed.emit()

    def stop(self):
        self._stop.set()

    def _progress(self, done, total):
        if self._stop.is_set():
            raise Stopped
        megabytes = done // 1_000_000
        if megabytes != self._megabytes:
            self._moved.emit(megabytes)

    def _move(self, megabytes):
        self._megabytes = megabytes
        self.changed.emit()

    def _done(self, job):
        self._job = None
        error = None if job.cancelled() else job.exception()
        if isinstance(error, models.NoModels):
            self._problem = str(error)
        elif error and not isinstance(error, Stopped):
            traceback.print_exception(error)
            self._problem = "The download failed. Try again."
        elif not error and not self.missing():
            self.finished.emit()
        self.changed.emit()
