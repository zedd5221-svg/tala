"""Settings: a panel inside the office, over the room. The list on the right stays and picks the AI.

The page is web/settings.html. The API key field is the one part that is not HTML: it is a Qt
field that lies exactly on an empty place in the page. So the key goes from the keyboard to
Windows Credential Manager, and the page only ever learns that a key exists.
"""
import json

from PySide6.QtCore import QEvent, QObject, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices, QFontDatabase
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QLineEdit, QWidget

import keys
import startup
from config import ASSISTANT_NAME, WEB

LIST_WIDTH = 324        # the list on the right, the same number as in office.css
FIELD_STYLE = """
QLineEdit { font-family: "Tala Pixel"; font-size: 16px; color: #E6F1F0; background: #0A1A20;
            border: 2px solid #3B7480; padding: 0 8px; selection-background-color: #FFB454; selection-color: #12303A; }
QLineEdit:focus { border-color: #FFB454; }
"""


class KeyField(QLineEdit):
    left = Signal(bool)         # Tab was pressed; True is forward
    escaped = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setMaxLength(1000)
        self.setStyleSheet(FIELD_STYLE)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)
        self.show_letters(False)
        self.hide()

    def show_letters(self, on):
        self.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)

    def focusNextPrevChild(self, forward):
        self.left.emit(forward)
        return True

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.escaped.emit()
        else:
            super().keyPressEvent(event)


class Bridge(QObject):
    # The page listens to these. The ones with a str carry JSON, except `chosen`.
    rows_set = Signal(str)
    row_set = Signal(str)
    models_set = Signal(str)
    chosen = Signal(str)            # show this AI
    key_entered = Signal()          # Enter was pressed in the key field
    key_left = Signal(bool)         # Tab was pressed there
    voice_set = Signal(str)
    ears_set = Signal(str)
    level = Signal(float)           # how loud it is, while you practice
    start_set = Signal(str)
    page_set = Signal(str)          # show this page: "start"

    def __init__(self, panel, dispatcher, voice, ears, downloads):
        super().__init__(panel)
        self._panel, self._dispatcher, self._voice, self._ears, self._downloads = panel, dispatcher, voice, ears, downloads

    @Slot()
    def ready(self):
        self._panel.send_all()

    @Slot()
    def close(self):
        self._panel.close_panel()

    @Slot(str, int, int, int, int, bool)
    def place_key(self, ai_id, x, y, width, height, visible):
        self._panel.place_key(ai_id, x, y, width, height, visible)

    @Slot()
    def focus_key(self):
        self._panel.field.setFocus()

    @Slot(bool)
    def show_key(self, on):
        self._panel.field.show_letters(on)

    @Slot(str, result=str)
    def save_key(self, ai_id):
        return self._panel.save_key(ai_id)

    @Slot(str)
    def forget_key(self, ai_id):
        keys.remove(ai_id)
        self._dispatcher.key_changed(ai_id)

    @Slot(str)
    def key_page(self, ai_id):
        self._panel.open_key_page(ai_id)

    @Slot(str, str, result=str)
    def set_address(self, ai_id, text):
        return self._dispatcher.set_address(ai_id, text)

    @Slot(str)
    def load_models(self, ai_id):
        self._dispatcher.load_models(ai_id)

    @Slot(str, str)
    def set_model(self, ai_id, model):
        self._dispatcher.set_model(ai_id, model)

    @Slot(str, str, int)
    def move(self, ai_id, kind, step):
        self._dispatcher.move(ai_id, kind, step)

    @Slot(str)
    def test(self, ai_id):
        self._dispatcher.test(ai_id)

    @Slot(str)
    def change_voice(self, text):
        self._voice.change(json.loads(text))

    @Slot()
    def try_voice(self):
        self._voice.say(f"Hi, I'm {ASSISTANT_NAME}. Kumusta? This is how I sound.")

    @Slot()
    def stop_voice(self):
        self._voice.stop()

    @Slot(str)
    def change_ears(self, text):
        self._ears.change(json.loads(text))

    @Slot(bool)
    def practice(self, on):
        self._ears.practice(on)

    @Slot()
    def get_files(self):
        self._downloads.get()

    @Slot()
    def stop_files(self):
        self._downloads.stop()

    @Slot(bool)
    def start_with_windows(self, on):
        startup.turn(on)
        self._panel.send_start()


class SettingsPanel(QWidget):
    shown = Signal(bool)

    def __init__(self, office, dispatcher, key_pages, voice, ears, downloads):
        super().__init__(office)
        # Solid from the first moment, so the room never shines through while the page is drawn.
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setObjectName("settings")
        self.setStyleSheet("#settings { background: #0F2A33; }")
        QFontDatabase.addApplicationFont(str(WEB / "fonts" / "tala-pixel.ttf"))
        self._dispatcher, self._key_pages, self._voice, self._ears, self._downloads = dispatcher, key_pages, voice, ears, downloads
        self._loaded, self._choose, self._page, self._key_for = False, "", "", ""

        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(QColor("#0F2A33"))
        self.bridge = Bridge(self, dispatcher, voice, ears, downloads)
        channel = QWebChannel(self.view.page())
        channel.registerObject("bridge", self.bridge)
        self.view.page().setWebChannel(channel)

        self.field = KeyField(self)
        self.field.returnPressed.connect(self.bridge.key_entered)
        self.field.left.connect(self._leave_field)
        self.field.escaped.connect(self.close_panel)

        dispatcher.changed.connect(lambda ai_id, _: self._send(ai_id))
        dispatcher.settings_changed.connect(self._send)
        dispatcher.models_ready.connect(lambda ai_id, models, why: self.bridge.models_set.emit(
            json.dumps({"id": ai_id, "models": models, "why": why})))

        voice.changed.connect(self._send_voice)
        voice.talking.connect(lambda _: self._send_voice())
        ears.changed.connect(self._send_ears)
        ears.level.connect(self.bridge.level)
        downloads.changed.connect(self.send_start)

        office.installEventFilter(self)
        self._fit()
        self.hide()
        self.view.load(QUrl.fromLocalFile(str(WEB / "settings.html")))

    # ---------------------------------------------------------------- open and close

    def open(self, ai_id, page=""):
        self._choose, self._page = ai_id, page
        self.send_start()           # Task Manager may have switched it off
        self._fit()
        self.show()
        self.raise_()
        self.view.setFocus()
        if self._loaded:
            self._show_page()
        self.shown.emit(True)

    def close_panel(self):
        self.field.clear()          # a key that was not saved does not stay around
        self._ears.practice(False)
        self.hide()
        self.shown.emit(False)

    def eventFilter(self, office, event):
        if event.type() == QEvent.Type.Resize:
            self._fit()
        return False

    def _fit(self):
        office = self.parentWidget()
        self.setGeometry(0, 0, office.width() - LIST_WIDTH, office.height())
        self.view.setGeometry(self.rect())

    # ---------------------------------------------------------------- the key

    def place_key(self, ai_id, x, y, width, height, visible):
        if ai_id != self._key_for:
            self._key_for = ai_id
            self.field.clear()      # never save one AI's key for another
            self.field.show_letters(False)
        known = ai_id in self._dispatcher.ids()
        if known:
            name = self._dispatcher.name(ai_id)
            saved = self._dispatcher.settings_row(ai_id)["has_key"]
            self.field.setAccessibleName(f"API key for {name}")
            self.field.setPlaceholderText("Saved. Paste a new key to replace it" if saved else f"Paste your {name} key here")
        self.field.setGeometry(x, y, width, height)
        self.field.setVisible(visible and known)
        self.field.raise_()

    def save_key(self, ai_id):
        """Returns words for the user when it cannot be a key."""
        if ai_id != self._key_for:
            return ""
        key = self.field.text().strip()
        problem = keys.problem(key)
        if problem:
            return problem
        keys.save(ai_id, key)
        self.field.clear()
        self.field.show_letters(False)
        self._dispatcher.key_changed(ai_id)
        return ""

    def _leave_field(self, forward):
        self.view.setFocus()
        self.bridge.key_left.emit(forward)

    def open_key_page(self, ai_id):
        # Only addresses from ais.json, never one that the page sends.
        page = QUrl(self._key_pages.get(ai_id, ""))
        if page.scheme() == "https":
            QDesktopServices.openUrl(page)

    # ---------------------------------------------------------------- to the page

    def send_all(self):
        self._loaded = True
        self.bridge.rows_set.emit(json.dumps([self._dispatcher.settings_row(i) for i in self._dispatcher.ids()]))
        self._send_voice()
        self._send_ears()
        self.send_start()
        self._show_page()

    def _show_page(self):
        if self._choose:
            self.bridge.chosen.emit(self._choose)
        if self._page:
            self.bridge.page_set.emit(self._page)

    def _send_voice(self):
        if self._loaded:
            self.bridge.voice_set.emit(json.dumps({"assistant": ASSISTANT_NAME, **self._voice.settings()}))

    def _send_ears(self):
        if self._loaded:
            self.bridge.ears_set.emit(json.dumps({"assistant": ASSISTANT_NAME, **self._ears.settings()}))

    def send_start(self):
        if self._loaded:
            self.bridge.start_set.emit(json.dumps({"assistant": ASSISTANT_NAME, "files": self._downloads.settings(),
                                                   "possible": startup.possible(), "on": startup.is_on()}))

    def _send(self, ai_id):
        if self._loaded:
            self.bridge.row_set.emit(json.dumps(self._dispatcher.settings_row(ai_id)))
