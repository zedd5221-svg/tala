"""Tala's ears, as the app sees them. listen.py does the listening, in a process of its own.

That process exists only while the microphone is on. It sends no sound, only what happened:
you called her, how loud it is, and your question as text.
"""
import json
import sys

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

import models
import store
from config import WAKE_PHRASE, helper

FILE = "ears.json"
LISTEN = helper("listen")
SIZES, LANGUAGES = ("small", "base"), ("both", "english")
BROKEN = "Listening stopped. I will try again in a moment."


class Ears(QObject):
    woken = Signal()                # you said "Hey Tala"; now she listens to your question
    level = Signal(float)           # 0 to 1, ten times a second while she listens
    writing = Signal()              # you stopped talking
    heard = Signal(str)             # your question
    nothing = Signal()              # you said nothing, or nothing that has words
    listening = Signal(bool)        # to a question, not only for her name
    changed = Signal()              # something Settings, the tray or the dock shows

    def __init__(self, parent=None):
        super().__init__(parent)
        saved = store.load(FILE, {})
        saved = saved if isinstance(saved, dict) else {}
        self.on = saved.get("on") is not False
        self._set = {"microphone": str(saved.get("microphone", "")),
                     "sensitivity": saved["sensitivity"] if saved.get("sensitivity") in range(1, 6) else 4,
                     "size": saved["size"] if saved.get("size") in SIZES else SIZES[0],
                     "languages": saved["languages"] if saved.get("languages") in LANGUAGES else LANGUAGES[0]}
        self.ready = self.hearing = False
        self._process, self._microphones, self._problem = None, [], ""
        self._practice, self._count, self._pause = False, 0, 5
        self._retry = QTimer(self, singleShot=True)
        self._retry.timeout.connect(self.start)

    def start(self):
        self._retry.stop()
        if not self.on or self._process:
            return
        process = self._process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        process.readyReadStandardOutput.connect(lambda: self._read(process))
        process.finished.connect(lambda code, _: self._ended(process, code))
        process.errorOccurred.connect(lambda error: error == QProcess.ProcessError.FailedToStart and self._ended(process, 1))
        process.start(sys.executable, [str(LISTEN)])
        self._order(self._set)
        self.changed.emit()

    @property
    def size(self):
        return self._set["size"]

    def listen(self):
        """To your question, without "Hey Tala". False when the microphone is off."""
        if self.ready:
            self._order({"do": "listen"})
            self._hear(True)
        return self.ready

    def wait(self):
        """Only for her name again. What you just said is forgotten."""
        if self.hearing:
            self._order({"do": "wait"})
            self._hear(False)

    def switch(self, on):
        """The microphone, on or off."""
        self.on, self._problem, self._pause = on, "", 5
        self._save()
        self._stop()
        self.start()
        self.changed.emit()

    def close(self):
        self.on = False
        self._stop()

    # ---------------------------------------------------------------- settings

    def settings(self):
        return {**self._set, "on": self.on, "ready": self.ready, "microphones": self._microphones, "problem": self._problem,
                "phrase": WAKE_PHRASE, "missing": not (models.here("wake") and models.here(self.size)), "practice": self._practice, "count": self._count}

    def change(self, wanted):
        if isinstance(wanted.get("on"), bool) and wanted["on"] != self.on:
            self.switch(wanted["on"])
            return
        allowed = {"microphone": ["", *self._microphones], "sensitivity": range(1, 6), "size": SIZES, "languages": LANGUAGES}
        new = {name: wanted[name] for name, values in allowed.items() if name in wanted and wanted[name] in values}
        if new and {**self._set, **new} != self._set:
            self._set.update(new)
            self.switch(self.on)            # the new choice counts at once

    def practice(self, on):
        """You try "Hey Tala", and she only counts."""
        if on != self._practice:
            self._practice, self._count = on, 0
            self.wait()
            if self.ready:
                self._order({"do": "practice", "on": on})
            self.changed.emit()

    def _save(self):
        store.save(FILE, {"on": self.on, **self._set})

    # ---------------------------------------------------------------- the process

    def _order(self, job):
        self._process.write((json.dumps(job) + "\n").encode())

    def _hear(self, on):
        if on != self.hearing:
            self.hearing = on
            self.listening.emit(on)

    def _read(self, process):
        while process is self._process and process.canReadLine():
            what, _, value = bytes(process.readLine()).decode("ascii", "replace").strip().partition(" ")
            value = json.loads(value)
            if what == "level":
                self.level.emit(value)
            elif what == "woken" and self._practice:
                self._count += 1
                self._order({"do": "wait"})
                self.changed.emit()
            elif what == "woken":
                self._hear(True)
                self.woken.emit()
            elif what == "writing" and self.hearing:
                self.writing.emit()
            elif what in ("text", "nothing") and self.hearing:
                self._hear(False)
                if what == "text" and value:
                    self.heard.emit(value)
                else:
                    self.nothing.emit()
            elif what == "microphones":
                self._microphones = value
            elif what == "problem":
                self._problem = value
            elif what == "ready":
                self.ready, self._problem, self._pause = True, "", 5
                if self._practice:
                    self._order({"do": "practice", "on": True})
                self.changed.emit()

    def _ended(self, process, code):
        process.deleteLater()
        if process is not self._process:
            return
        self._read(process)             # why it ended
        self._process, was_hearing = None, self.hearing
        self.ready = False
        self._hear(False)
        self._problem = self._problem or BROKEN
        if code != 2:                   # 2: there are no speech files, so trying again does not help
            self._retry.start(self._pause * 1000)
            self._pause = min(60, self._pause * 2)
        if was_hearing:
            self.nothing.emit()
        self.changed.emit()

    def _stop(self):
        self._retry.stop()
        process, self._process, self.ready = self._process, None, False
        self._hear(False)
        if process:
            for signal in (process.readyReadStandardOutput, process.finished, process.errorOccurred):
                signal.disconnect()
            process.kill()
            process.waitForFinished(2000)
            process.deleteLater()
