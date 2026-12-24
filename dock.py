"""The dock: web/dock.html in a small see-through window, bottom centre, always on top.

It never takes the keyboard, with one exception: after you called it, so that you can type your
question or your goal. Then it gives the keyboard back to the window you were in.
"""
import ctypes
import json

import win32api
import win32con
import win32gui
import win32process
from PySide6.QtCore import QObject, QPoint, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QWidget

import eyes
from config import ASSISTANT_NAME, WEB

ABOVE = 8       # pixels between the dock and the taskbar


class Bridge(QObject):
    # Python listens to these.
    woken = Signal()
    sent = Signal(str)
    chosen = Signal(str)        # what to do with the first screenshot: "picture" or "words"
    stopped = Signal()
    closed = Signal()
    typing = Signal()           # in the box, instead of talking
    talk = Signal()
    guided = Signal(str, str)   # a button of Guide, and for "start" what you picked, as JSON
    page_ready = Signal()
    size = Signal(int, int)

    # The page listens to these.
    scene = Signal(str)         # JSON
    talking = Signal(bool)      # she speaks out loud
    word = Signal()
    can_hear = Signal(str)      # the wake phrase, or nothing while the microphone is off
    hears = Signal(str)         # your question: "hearing", "writing", "off", or nothing without a microphone
    level = Signal(float)

    @Slot(result=str)
    def hello(self):
        return ASSISTANT_NAME

    @Slot()
    def ready(self):
        self.page_ready.emit()

    @Slot()
    def wake(self):
        self.woken.emit()

    @Slot(str)
    def send(self, text):
        self.sent.emit(text[:4000])

    @Slot(str)
    def first(self, choice):
        if choice in ("picture", "words"):
            self.chosen.emit(choice)

    @Slot()
    def stop(self):
        self.stopped.emit()

    @Slot()
    def close(self):
        self.closed.emit()

    @Slot()
    def type_it(self):
        self.typing.emit()

    @Slot()
    def say_it(self):
        self.talk.emit()

    @Slot(str, str)
    def guide(self, what, text):
        if what in ("start", "check", "stop", "send", "skip", "show", "got", "bad"):
            self.guided.emit(what, text[:4000])

    @Slot(int, int)
    def fit(self, width, height):
        self.size.emit(width, height)


class Dock(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(ASSISTANT_NAME)
        self._screen_at = QPoint(0, 0)          # the corner of the screen it is on
        self._scene, self._before = {"state": "sleeping"}, 0

        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.view.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        self.bridge = Bridge(self)
        self.bridge.size.connect(self._fit)
        self.bridge.page_ready.connect(lambda: self.show_scene(**self._scene))
        channel = QWebChannel(self.view.page())
        channel.registerObject("bridge", self.bridge)
        self.view.page().setWebChannel(channel)

        app = QGuiApplication.instance()
        app.primaryScreenChanged.connect(self._place)
        app.screenRemoved.connect(self._place)
        app.screenAdded.connect(self._watch)
        for screen in app.screens():
            self._watch(screen)
        self._fit(290, 84)
        self.view.load(QUrl.fromLocalFile(str(WEB / "dock.html")))

    def show_scene(self, state, **more):
        self._scene = {"state": state, **more}
        self.bridge.scene.emit(json.dumps(self._scene))

    def shown(self, what):
        return self._scene.get(what, "")

    # ---------------------------------------------------------------- where it is

    def go_to(self, window):
        """To the screen where this window is."""
        try:
            monitor = win32api.MonitorFromWindow(window, win32con.MONITOR_DEFAULTTONEAREST)
            self._screen_at = QPoint(*win32api.GetMonitorInfo(monitor)["Monitor"][:2])
        except win32api.error:
            return              # no window, or it just closed
        self._place()

    def _watch(self, screen):
        screen.availableGeometryChanged.connect(self._place)

    def _fit(self, width, height):
        self._size = width, height
        self._place()

    def _place(self, *_):
        # Qt and Windows count pixels differently on a scaled screen, but agree on its corner.
        screens = QGuiApplication.screens()
        screen = next((s for s in screens if s.geometry().topLeft() == self._screen_at), QGuiApplication.primaryScreen())
        if screen:
            room, (width, height) = screen.availableGeometry(), self._size
            self.setGeometry(room.x() + (room.width() - width) // 2, room.bottom() + 1 - height - ABOVE, width, height)

    def resizeEvent(self, event):
        self.view.setGeometry(self.rect())

    def showEvent(self, event):
        super().showEvent(event)
        eyes.hide(self.winId())

    # ---------------------------------------------------------------- the keyboard

    def take_keyboard(self, before):
        """`before` is the window that gets it back."""
        self._before = before
        self.windowHandle().setFlag(Qt.WindowType.WindowDoesNotAcceptFocus, False)
        self._to_front(int(self.winId()))
        self.view.setFocus()

    def give_keyboard_back(self, to=0):
        """To the window that had it, or to the window `to`."""
        handle, back = self.windowHandle(), to or self._before
        if not handle or handle.flags() & Qt.WindowType.WindowDoesNotAcceptFocus:
            return
        if win32gui.GetForegroundWindow() == int(self.winId()) and back and win32gui.IsWindow(back):
            self._to_front(back)
        handle.setFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)

    @staticmethod
    def _to_front(window):
        user, now = ctypes.windll.user32, win32gui.GetForegroundWindow()
        if now == window or user.SetForegroundWindow(window) and win32gui.GetForegroundWindow() == window or not now:
            return
        # Windows only lets the program in front pass the keyboard on, so ask as if we were part of it.
        theirs, ours = win32process.GetWindowThreadProcessId(now)[0], ctypes.windll.kernel32.GetCurrentThreadId()
        if theirs != ours and user.AttachThreadInput(ours, theirs, True):
            try:
                user.SetForegroundWindow(window)
            finally:
                user.AttachThreadInput(ours, theirs, False)
