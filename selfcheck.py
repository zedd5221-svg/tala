"""Tala.exe --check: is every part really inside the app? build.py asks this before it replaces the old one.

It makes no sound, takes no screenshot, opens no microphone and reads no keys. The answers go to data/log.txt.
"""
import os
import sys
import tempfile
import time
import wave

import numpy as np


def pages():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    from config import WEB
    app, found = QApplication(sys.argv[:1]), []
    for name in ("office", "dock", "settings"):
        view = QWebEngineView()
        view.loadFinished.connect(lambda ok, view=view: view.page().runJavaScript(
            "typeof QWebChannel + ' ' + typeof Robots", lambda text: (found.append(text), app.quit())))
        QTimer.singleShot(20000, app.quit)
        view.load(QUrl.fromLocalFile(str(WEB / f"{name}.html")))
        app.exec()
        view.deleteLater()
    assert found == ["function object"] * 3, found


def keys():
    import keyring
    name = type(keyring.get_keyring()).__module__
    assert "Windows" in name or "chainer" in name, name


def questions():
    import httpx

    import ais
    from config import PROMPTS
    httpx.Client().close()              # finds its certificates
    assert ais.load()[0] and (PROMPTS / "ask.txt").read_text(encoding="utf-8")


def clock():
    from zoneinfo import ZoneInfo
    ZoneInfo("America/Los_Angeles")


def windows():
    import mss
    import pynput.keyboard
    import win32gui
    assert mss and pynput.keyboard.Listener and win32gui.GetForegroundWindow


def reading():
    from PIL import Image, ImageDraw

    import reader
    picture = Image.new("RGB", (640, 120), "white")
    ImageDraw.Draw(picture).text((30, 30), "error on line 9", fill="black", font_size=40)
    text = " ".join(reader.lines(picture)).lower()
    assert "error" in text, text


def hearing():
    """Her voice says it into a file, her ears read that file."""
    import pyttsx3
    import sounddevice

    from hearing import BLOCK, RATE, Listener, Writer
    assert sounddevice.query_hostapis()
    with tempfile.TemporaryDirectory() as box:
        name = os.path.join(box, "call.wav")
        engine = pyttsx3.init("sapi5")
        assert engine.getProperty("voices")
        engine.save_to_file("Hey Tala, what time is it?", name)
        engine.runAndWait()
        with wave.open(name) as file:
            sound = np.frombuffer(file.readframes(file.getnframes()), np.int16).astype(np.float32) / 32768
            rate = file.getframerate()
    sound = np.interp(np.arange(0, len(sound), rate / RATE), np.arange(len(sound)), sound).astype(np.float32)
    sound = np.concatenate([np.zeros(RATE, np.float32), sound, np.zeros(3 * RATE, np.float32)])
    listener, text = Listener(4), None
    for at in range(0, len(sound) - BLOCK, BLOCK):
        for what, *value in listener.feed(sound[at:at + BLOCK]):
            if what == "woken":
                listener.listen()
            elif what == "question":
                text = Writer().write(value[0], "small", "both")
    assert text and "time" in text.lower(), text


def run():
    bad = 0
    for part in (pages, keys, questions, clock, windows, reading, hearing):
        start = time.time()
        try:
            part()
            print(f"ok   {part.__name__} ({time.time() - start:.1f} s)", file=sys.stderr)
        except Exception as error:
            bad += 1
            print(f"BAD  {part.__name__}: {type(error).__name__}: {error}", file=sys.stderr)
    sys.stderr.flush()
    os._exit(1 if bad else 0)
