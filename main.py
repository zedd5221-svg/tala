"""Tala: puts everything together. python main.py, or Tala.exe after build.py."""
import ctypes
import hashlib
import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

import ais
import startup
import store
from assistant import SEEN_FILE, Assistant
from background import Background
from config import ASSISTANT_NAME
from dispatcher import Dispatcher
from dock import Dock
from downloads import Downloads
from ears import Ears
from guide import Guide
from hotkey import Hotkey
from office_window import OfficeWindow
from settings_panel import SettingsPanel
from tray import Tray, star_icon
from voice import Voice


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(ASSISTANT_NAME)
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ASSISTANT_NAME)      # its own icon in the taskbar
    app.setWindowIcon(star_icon())
    app.setQuitOnLastWindowClosed(False)        # closing the office leaves the dock

    door = only_one()
    if not door:
        return 0
    try:
        rows, order = ais.load()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        QMessageBox.critical(None, ASSISTANT_NAME, f"ais.json could not be read.\n\n{type(error).__name__}: {error}")
        return 1

    background = Background()
    dispatcher = Dispatcher(rows, order, background)
    office = OfficeWindow()
    voice, ears = Voice(), Ears()
    downloads = Downloads(background, ears)
    downloads.finished.connect(lambda: ears.switch(ears.on))
    settings = SettingsPanel(office, dispatcher, {row["id"]: row["key_page"] for row in rows}, voice, ears, downloads)

    office.set_ais(dispatcher.snapshot())
    dispatcher.changed.connect(lambda ai_id, fields: office.update_ai(ai_id, **fields))
    dispatcher.asking.connect(office.bridge.asking)
    dispatcher.answered.connect(lambda ai_id, text: office.answer(dispatcher.name(ai_id), text, voice.answers))
    dispatcher.said.connect(lambda text: office.say(text, assistant.aloud(text)))
    dispatcher.news.connect(office.news)
    office.bridge.asked.connect(lambda what, ai_id: office.open_question(ai_id) if what == "task"
                                else dispatcher.on_asked(what, ai_id))
    office.bridge.question.connect(dispatcher.ask)
    office.bridge.stopped.connect(dispatcher.stop)
    office.bridge.stopped.connect(voice.stop)
    voice.talking.connect(office.bridge.talking)
    voice.word.connect(office.bridge.word)
    ears.listening.connect(office.bridge.listening)
    office.bridge.settings.connect(settings.open)
    office.bridge.settings_closed.connect(settings.close_panel)
    settings.shown.connect(office.bridge.settings_open)

    dock = Dock()
    hotkey = Hotkey()
    guide = Guide(dock, dispatcher, background, hotkey, voice)
    assistant = Assistant(dock, dispatcher, background, office, guide, voice, ears)
    hotkey.ask.connect(assistant.wake, Qt.ConnectionType.QueuedConnection)
    hotkey.guide.connect(assistant.guide_me, Qt.ConnectionType.QueuedConnection)

    tray = Tray()
    tray.office.connect(office.bring_up)
    tray.guide.connect(assistant.guide_me)
    guide.changed.connect(tray.guiding)
    tray.microphone.connect(lambda: ears.switch(not ears.on))
    ears.changed.connect(lambda: tray.hearing(ears.on))
    tray.settings.connect(lambda: (office.bring_up(), settings.open(rows[0]["id"] if rows else "")))
    tray.quit.connect(app.quit)
    door.newConnection.connect(office.bring_up)
    office.closed.connect(lambda: say_where_it_went(tray))

    tray.show()
    dock.show()
    if startup.QUIET not in sys.argv:
        office.show()
        seen = store.load(SEEN_FILE, {})
        if downloads.missing() or startup.possible() and not seen.get("start"):
            store.save(SEEN_FILE, {**seen, "start": True})
            settings.open(rows[0]["id"] if rows else "", "start")
    hotkey.start()
    dispatcher.start()
    voice.start()
    ears.start()
    tray.hearing(ears.on)
    code = app.exec()
    hotkey.stop()
    guide.close()
    downloads.stop()
    ears.close()
    voice.close()
    tray.hide()
    dock.hide()
    office.hide()
    background.close()
    return code


def only_one():
    """Started a second time, it only brings up the office of the first. Returns the server to listen to."""
    name = f"{ASSISTANT_NAME}-{hashlib.sha256(str(store.DATA).encode()).hexdigest()[:16]}"
    other = QLocalSocket()
    other.connectToServer(name)
    if other.waitForConnected(500):
        other.disconnectFromServer()
        return None
    door = QLocalServer()
    door.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    door.listen(name)
    return door


def say_where_it_went(tray):
    seen = store.load(SEEN_FILE, {})
    if not seen.get("tray"):
        store.save(SEEN_FILE, {**seen, "tray": True})
        tray.showMessage(f"{ASSISTANT_NAME} is still here", "To stop, right-click the star next to the clock and choose Quit.")


if __name__ == "__main__":
    sys.exit(main())
