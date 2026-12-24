"""Two key combinations that work everywhere: Ctrl+Shift+Space to ask, Ctrl+Shift+G to be guided.

pynput sees every key, so this looks at Space and G only. Of all other keys it keeps just the time of
the last one, so that Guide never interrupts your typing. The Space or G of a combination does not
reach the program in front, where it could type something.
"""
import ctypes
import time

from pynput import keyboard
from PySide6.QtCore import QObject, Signal

CTRL, SHIFT, ALT, SPACE, G = 0x11, 0x10, 0x12, 0x20, 0x47
HELPERS = {0x10, 0x11, 0x12, 0x5B, 0x5C, *range(0xA0, 0xA6)}      # Shift, Ctrl, Alt and Windows alone are not typing
DOWN = (0x0100, 0x0104)         # WM_KEYDOWN, WM_SYSKEYDOWN
_held = ctypes.windll.user32.GetAsyncKeyState


class Hotkey(QObject):
    ask = Signal()              # both are sent from pynput's thread, so connect them with a queued connection
    guide = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.last_key = -1e9    # time.monotonic() of the last key, never which one
        self._ours = 0          # the key that went down as part of a combination
        self._listener = keyboard.Listener(win32_event_filter=self._key)

    def start(self):
        self._listener.start()

    def stop(self):
        self._listener.stop()

    def _key(self, message, data):
        key, down = data.vkCode, message in DOWN
        if key in (SPACE, G):
            if down and not self._ours and _held(CTRL) & 0x8000 and _held(SHIFT) & 0x8000 and not _held(ALT) & 0x8000:
                self._ours = key
                (self.ask if key == SPACE else self.guide).emit()
                self._listener.suppress_event()
            elif self._ours == key:     # held down, or let go
                self._ours = key if down else 0
                self._listener.suppress_event()
        if down and key not in HELPERS:
            self.last_key = time.monotonic()
        return False                    # pynput has nothing more to do with this key
