"""Tala's voice. Each text is said by speaker.py in a process of its own, so Stop ends it at once.

One such process is always waiting with its voices loaded, so she can start without a pause.
"""
import json
import re
import sys

from PySide6.QtCore import QObject, QProcess, Signal

import store
from config import helper
from speaker import choose

FILE = "voice.json"
SPEAKER = helper("speaker")
SPEEDS = 110, 260           # words a minute
NOT_WORKING = "The voice did not work. Check that this computer has a speaker or headphones, then try again."


class Voice(QObject):
    talking = Signal(bool)
    word = Signal()             # for each word, so the mouth can move with it
    changed = Signal()          # something Settings shows

    def __init__(self, parent=None):
        super().__init__(parent)
        saved = store.load(FILE, {})
        saved = saved if isinstance(saved, dict) else {}
        self.answers = saved.get("answers") is not False        # say answers out loud
        self._voice = str(saved.get("voice", ""))
        self._speed = _between(saved.get("speed"), *SPEEDS, 175)
        self._volume = _between(saved.get("volume"), 10, 100, 100)
        self._voices, self._problem = [], ""
        self._waiting = self._saying = None

    def start(self):
        if not self._waiting:
            process = self._process()
            self._waiting = process if _runs(process) else None

    def say(self, text):
        """Says it out loud, instead of what she says now."""
        self.stop()
        text = _spoken(text)
        if not text:
            return
        self._saying, self._waiting = self._waiting or self._process(), None
        job = {"text": text, "voice": self._voice, "speed": self._speed, "volume": self._volume / 100}
        if not _runs(self._saying):
            self._ended(self._saying, False)
            return
        self._saying.write((json.dumps(job) + "\n").encode())
        self.talking.emit(True)

    def stop(self):
        if self._saying:
            saying, self._saying = self._saying, None
            saying.kill()
            self.talking.emit(False)
            self.start()

    def close(self):
        self._waiting = self._saying = None
        ours = self.findChildren(QProcess)      # also one that was stopped a moment ago
        for process in ours:
            for signal in (process.readyReadStandardOutput, process.finished, process.errorOccurred):
                signal.disconnect()
            process.kill()
        for process in ours:
            process.waitForFinished(2000)

    # ---------------------------------------------------------------- settings

    def settings(self):
        chosen = choose(self._voices, self._voice)
        return {"answers": self.answers, "voices": self._voices, "voice": chosen["id"] if chosen else "", "speed": self._speed,
                "volume": self._volume, "speeds": SPEEDS, "talking": self._saying is not None, "problem": self._problem}

    def change(self, wanted):
        if isinstance(wanted.get("answers"), bool):
            self.answers = wanted["answers"]
        if wanted.get("voice") in [v["id"] for v in self._voices]:
            self._voice = wanted["voice"]
        self._speed = _between(wanted.get("speed"), *SPEEDS, self._speed)
        self._volume = _between(wanted.get("volume"), 10, 100, self._volume)
        store.save(FILE, {"answers": self.answers, "voice": self._voice, "speed": self._speed, "volume": self._volume})
        self.changed.emit()

    # ---------------------------------------------------------------- the process

    def _process(self):
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        process.readyReadStandardOutput.connect(lambda: self._read(process))
        process.finished.connect(lambda code, how: self._ended(process, code == 0 and how == QProcess.ExitStatus.NormalExit))
        process.errorOccurred.connect(lambda error: error == QProcess.ProcessError.FailedToStart and self._ended(process, False))
        process.start(sys.executable, [str(SPEAKER)])
        return process

    def _read(self, process):
        while process.canReadLine():
            what, _, value = bytes(process.readLine()).decode("ascii", "replace").strip().partition(" ")
            if what == "word" and process is self._saying:
                self.word.emit()
            elif what == "voices":
                self._voices = json.loads(value)
                self.changed.emit()

    def _ended(self, process, well):
        process.deleteLater()
        if process is self._saying:
            self._saying = None
            self._problem = "" if well else NOT_WORKING
            self.talking.emit(False)
            self.changed.emit()
            self.start()
        elif process is self._waiting:          # it broke before it had anything to say; say() tries again
            self._waiting = None
            self._problem = NOT_WORKING
            self.changed.emit()


def _runs(process):
    return process.state() != QProcess.ProcessState.NotRunning


def _spoken(text):
    """The same words without the signs that nobody says. A text that starts with < would be read as code."""
    text = re.sub(r"[*_`#<>|~{}\[\]\\]", " ", text).strip()
    return text if re.search(r"\w", text) else ""


def _between(value, least, most, otherwise):
    try:
        return max(least, min(most, int(value)))
    except (TypeError, ValueError, OverflowError):
        return otherwise
