"""The office window: web/office.html in a QWebEngineView, joined to Python by QWebChannel.

    window.set_ais([{"id": "gemini", "name": "Gemini", "state": "idle"}, ...])
    window.update_ai("gemini", state="working", task="Ask: what is this error?")
    window.bridge.asked        emits ("task" | "rest" | "wake" | "limit", ai_id) when a button is pressed
    window.bridge.question     emits (text, ai_id or "") when a question is sent
    window.answer("Gemini", "The answer.")

Fields of an AI: state (idle, working, cooldown, off), task, until (epoch milliseconds),
why, used, limit, manual (True for a break the user asked for).
"""
import json

from PySide6.QtCore import QEvent, QObject, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QMainWindow

import eyes
import store
from config import ASSISTANT_NAME, WEB

SOUND_FILE = "sound.json"


class Bridge(QObject):
    # Python listens to these.
    asked = Signal(str, str)
    question = Signal(str, str)
    stopped = Signal()
    settings = Signal(str)
    settings_closed = Signal()
    page_ready = Signal()

    # The page listens to these. The ones with a str carry JSON.
    ais_set = Signal(str)
    ai_updated = Signal(str)
    words = Signal(str)             # {"text": ..., "by": the AI's name, or "" for the assistant herself, "voice": said out loud}
    talking = Signal(bool)          # she speaks out loud
    word = Signal()
    listening = Signal(bool)        # to your question, so the music is soft
    news = Signal(str)              # plain text; the question that is running goes on
    open_question = Signal(str)
    asking = Signal(bool)
    settings_open = Signal(bool)
    awake_changed = Signal(bool)

    @Slot(str, str)
    def ask(self, what, ai_id):
        if what in ("task", "rest", "wake", "limit"):
            self.asked.emit(what, ai_id)

    @Slot(str, str)
    def send_question(self, text, ai_id):
        self.question.emit(text[:4000], ai_id)

    @Slot()
    def stop(self):
        self.stopped.emit()

    @Slot(str)
    def open_settings(self, ai_id):
        self.settings.emit(ai_id)

    @Slot()
    def close_settings(self):
        self.settings_closed.emit()

    @Slot(result=str)
    def hello(self):
        """The page's first call: who the assistant is and how loud to be."""
        return json.dumps({"name": ASSISTANT_NAME, "sound": store.load(SOUND_FILE, {})})

    @Slot()
    def ready(self):
        self.page_ready.emit()

    @Slot(str)
    def save_sound(self, text):
        store.save(SOUND_FILE, json.loads(text))


class OfficeWindow(QMainWindow):
    closed = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{ASSISTANT_NAME} - AI Office")
        self._ais = {}
        self._loaded = False

        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(QColor("#0F2A33"))
        # The music starts with the office, without waiting for a click.
        self.view.settings().setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.setCentralWidget(self.view)

        self.bridge = Bridge(self)
        self.bridge.page_ready.connect(self._on_page_ready)
        channel = QWebChannel(self.view.page())
        channel.registerObject("bridge", self.bridge)
        self.view.page().setWebChannel(channel)

        self.setMinimumSize(960, 600)
        room = QGuiApplication.primaryScreen().availableGeometry()
        width, height = min(1290, room.width() - 40), min(740, room.height() - 60)
        # The position matters: without one, Qt 6.12 opens the window too small on a scaled display.
        self.move(room.x() + (room.width() - width) // 2, room.y() + max(0, (room.height() - height - 32) // 2))
        self.resize(width, height)
        self.view.load(QUrl.fromLocalFile(str(WEB / "office.html")))

    def set_ais(self, ais):
        self._ais = {ai["id"]: dict(ai) for ai in ais}
        self._send_all()

    def update_ai(self, ai_id, **fields):
        if ai_id not in self._ais:
            return
        self._ais[ai_id].update(fields)
        if self._loaded:
            self.bridge.ai_updated.emit(json.dumps({"id": ai_id, **fields}))

    def answer(self, by, text, voice=False):
        self.bridge.words.emit(json.dumps({"text": text, "by": by, "voice": voice}))

    def say(self, text, voice=False):
        self.answer("", text, voice)

    def news(self, text):
        self.bridge.news.emit(text)

    def open_question(self, ai_id):
        """Puts the cursor in the question box, with the question meant for this AI."""
        self.bridge.open_question.emit(ai_id)

    def _on_page_ready(self):
        self._loaded = True
        self._send_all()
        self.bridge.awake_changed.emit(self.isVisible())    # started quietly, there is no office to see

    def _send_all(self):
        # Before the page is ready nothing is lost: _ais keeps the latest state.
        if self._loaded:
            self.bridge.ais_set.emit(json.dumps(list(self._ais.values())))

    # The music and the drawing stop while nobody can see the office.
    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.bridge.awake_changed.emit(not self.isMinimized())

    def bring_up(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def showEvent(self, event):
        super().showEvent(event)
        eyes.hide(self.winId())             # never in a screenshot
        self.bridge.awake_changed.emit(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.bridge.awake_changed.emit(False)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.closed.emit()
