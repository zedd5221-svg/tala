"""The small star next to the clock, and its menu."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from config import ASSISTANT_NAME, WAKE_PHRASE

STAR = """
................
.......##.......
.......##.......
...#...##...#...
....#..##..#....
.....#.##.#.....
......####......
.##############.
.##############.
......####......
.....#.##.#.....
....#..##..#....
...#...##...#...
.......##.......
.......##.......
................
""".split()


def star_icon():
    icon = QIcon()
    for zoom in (1, 2, 3, 4, 16):
        picture = QPixmap(16 * zoom, 16 * zoom)
        picture.fill(QColor("#0F2A33"))
        painter = QPainter(picture)
        for y, row in enumerate(STAR):
            for x, dot in enumerate(row):
                if dot == "#":
                    painter.fillRect(x * zoom, y * zoom, zoom, zoom, QColor("#FFB454"))
        painter.end()
        icon.addPixmap(picture)
    return icon


class Tray(QSystemTrayIcon):
    office = Signal()
    guide = Signal()
    microphone = Signal()
    settings = Signal()
    quit = Signal()

    def __init__(self, parent=None):
        super().__init__(star_icon(), parent)
        self.setToolTip(f"{ASSISTANT_NAME} - say \"{WAKE_PHRASE}\" or press Ctrl+Shift+Space, Ctrl+Shift+G for Guide")
        self._menu = QMenu()        # kept here, because the icon does not own it
        self._menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        actions = []
        for text, signal in (("Office", self.office), ("Guide me", self.guide), ("Turn microphone off", self.microphone),
                             ("Settings", self.settings), ("Quit", self.quit)):
            actions.append(self._menu.addAction(text))
            actions[-1].triggered.connect(lambda _=False, signal=signal: signal.emit())
        self._guide_action, self._microphone_action = actions[1:3]
        self.setContextMenu(self._menu)
        self.activated.connect(lambda how: how == QSystemTrayIcon.ActivationReason.Trigger and self.office.emit())

    def guiding(self, on):
        self._guide_action.setText("Stop watching" if on else "Guide me")

    def hearing(self, on):
        self._microphone_action.setText("Turn microphone off" if on else "Turn microphone on")
