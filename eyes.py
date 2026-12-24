"""One screenshot of the screen you work on, or the reason why there is none.

Nothing here writes to disk. look() is slow, so it runs outside the UI thread.
"""
import ctypes
import os
import time
from ctypes import wintypes
from dataclasses import dataclass

import mss
import win32api
import win32con
import win32gui
import win32process
from PIL import Image

from config import BLOCKED_TITLES

EXCLUDED = 0x11             # WDA_EXCLUDEFROMCAPTURE
CLOAKED, FRAME = 14, 9      # DwmGetWindowAttribute: is it really shown, and where without its shadow
_user, _dwm = ctypes.windll.user32, ctypes.windll.dwmapi


GONE = "The window closed, so I did not look."


class NoLook(Exception):
    """No screenshot was kept. The text says why, for the user."""


@dataclass
class Shot:
    image: Image.Image
    title: str              # of the window in front


@dataclass
class Window:
    handle: int
    title: str
    frame: tuple            # left, top, right, bottom in real pixels
    solid: bool             # hides what is behind it


def look(front, only=False):
    """A picture of the screen with the window `front`, taken only if nothing on it is blocked.

    With only=True just the place of that window, for Guide.
    """
    hide_ourselves()
    if not front:
        raise NoLook("I found no window to look at.")
    try:
        screen = win32api.GetMonitorInfo(win32api.MonitorFromWindow(front, win32con.MONITOR_DEFAULTTONEAREST))["Monitor"]
    except win32api.error:
        raise NoLook(GONE) from None
    if only:
        screen = _overlap(place(front), screen)
        if not screen:
            raise NoLook(GONE)
    name = _check(front, screen)
    with mss.MSS() as camera:
        raw = camera.grab(screen)
    image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    _check(front, screen)           # a tab may have changed in the meantime
    return Shot(image, name)


def front_window():
    """The window you work in. When that is one of ours, the next one below it."""
    front = win32gui.GetForegroundWindow()
    if front and not _ours(front):
        return front
    return next((w.handle for w in _windows() if w.title and w.solid and w.frame[2] - w.frame[0] > 100), 0)


def choices():
    """The windows you could let Guide watch."""
    return [w for w in _windows() if w.title and w.solid and w.frame[2] - w.frame[0] > 200 and w.frame[3] - w.frame[1] > 120
            and win32gui.GetClassName(w.handle) not in ("Progman", "WorkerW")]


def why_not_visible(window):
    """GONE, a reason to pause, or an empty text when the window is the one in front."""
    if not win32gui.IsWindow(window) or not win32gui.IsWindowVisible(window):
        return GONE if not win32gui.IsWindow(window) else "the window is hidden."
    if win32gui.IsIconic(window):
        return "the window is minimised."
    return "" if win32gui.GetForegroundWindow() == window else "the window is not in front."


def place(window):
    """Where the window is, in real pixels and without its shadow. None when it is gone."""
    frame = wintypes.RECT()
    if _dwm.DwmGetWindowAttribute(wintypes.HWND(window), FRAME, ctypes.byref(frame), ctypes.sizeof(frame)):
        return None
    return frame.left, frame.top, frame.right, frame.bottom


def _overlap(a, b):
    if not a:
        return None
    left, top, right, bottom = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (left, top, right, bottom) if left < right and top < bottom else None


def _check(front, screen):
    """Raises NoLook if anything visible there must stay private. Returns the title in front."""
    if not win32gui.IsWindow(front):
        raise NoLook(GONE)
    front_title = title(front)
    if not front_title:
        raise NoLook("I can't read the name of this window, so I did not look.")
    names = [front_title]
    left = win32gui.CreateRectRgnIndirect(screen)       # what is not covered yet, from the top down
    try:
        for window in _windows():
            area = win32gui.CreateRectRgnIndirect(window.frame)
            try:
                if window.title and win32gui.CombineRgn(area, area, left, win32con.RGN_AND) != win32con.NULLREGION:
                    names.append(window.title)
                if window.solid:
                    win32gui.CombineRgn(left, left, area, win32con.RGN_DIFF)
            finally:
                win32gui.DeleteObject(area)
    finally:
        win32gui.DeleteObject(left)
    for name in names:
        word = blocked(name)
        if word:
            raise NoLook(f"I did not look, because \"{word}\" is on your block list.")
    return front_title


def blocked(name):
    """The word on the block list that is in this title, or an empty text."""
    return next((word for word in BLOCKED_TITLES if word.casefold() in name.casefold()), "")


def hide_ourselves():
    """Our own windows never show up in a screenshot. If Windows refuses, there is no screenshot."""
    late = False
    for handle in _all():
        if not _ours(handle) or not win32gui.IsWindowVisible(handle):
            continue
        now = wintypes.DWORD()
        _user.GetWindowDisplayAffinity(handle, ctypes.byref(now))
        if now.value != EXCLUDED:
            if not hide(handle):
                raise NoLook("Windows did not let me hide my own windows, so I did not look.")
            late = True
    if late:
        time.sleep(0.1)         # the screen is drawn again without them


def hide(handle):
    return bool(_user.SetWindowDisplayAffinity(int(handle), EXCLUDED))


# ---------------------------------------------------------------- windows

def _all():
    """Every top-level window, the one on top first."""
    found = []
    win32gui.EnumWindows(lambda handle, _: found.append(handle) or True, None)
    return found


def _windows():
    """The windows of other programs that are really shown."""
    for handle in _all():
        if not win32gui.IsWindowVisible(handle) or win32gui.IsIconic(handle) or _ours(handle):
            continue
        cloaked = wintypes.DWORD()
        _dwm.DwmGetWindowAttribute(wintypes.HWND(handle), CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:           # for example on another virtual desktop
            continue
        frame = place(handle)
        if not frame:
            continue                # it is gone
        # A window that lets you see or click through it hides nothing for sure.
        style = win32gui.GetWindowLong(handle, win32con.GWL_EXSTYLE)
        solid = not style & (win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT)
        yield Window(handle, title(handle), frame, solid)


def _ours(handle):
    try:
        return win32process.GetWindowThreadProcessId(handle)[1] == os.getpid()
    except win32process.error:
        return False


def title(handle):
    try:
        return win32gui.GetWindowText(handle).strip()
    except win32gui.error:
        return ""
