"""The thin frame around the window that Guide watches. You can click through it.

A plain Windows window, because Qt counts pixels differently on each screen and this has to fit exactly.
"""
import ctypes

import win32api
import win32con
import win32gui

import eyes

THICK = 3
COLOUR = win32api.RGB(0xFF, 0xB4, 0x54)


class Frame:
    def __init__(self):
        look = win32gui.WNDCLASS()
        look.lpszClassName = f"TalaFrame{id(self)}"
        look.hInstance = win32api.GetModuleHandle(None)
        look.hbrBackground = win32gui.CreateSolidBrush(COLOUR)
        look.lpfnWndProc = {}
        self._class = win32gui.RegisterClass(look)
        style = (win32con.WS_EX_TOPMOST | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE
                 | win32con.WS_EX_LAYERED | win32con.WS_EX_TRANSPARENT)
        self.handle = win32gui.CreateWindowEx(style, self._class, None, win32con.WS_POPUP, 0, 0, 0, 0, 0, 0, look.hInstance, None)
        win32gui.SetLayeredWindowAttributes(self.handle, 0, 255, win32con.LWA_ALPHA)
        eyes.hide(self.handle)
        self._place = None

    def show(self, place):
        """place: left, top, right, bottom in real pixels."""
        if place == self._place:
            return
        left, top, right, bottom = place
        width, height = right - left, bottom - top
        if self._place is None or (width, height) != (self._place[2] - self._place[0], self._place[3] - self._place[1]):
            edge = win32gui.CreateRectRgnIndirect((0, 0, width, height))
            inside = win32gui.CreateRectRgnIndirect((THICK, THICK, width - THICK, height - THICK))
            win32gui.CombineRgn(edge, edge, inside, win32con.RGN_DIFF)
            win32gui.DeleteObject(inside)
            win32gui.SetWindowRgn(self.handle, edge, True)      # Windows owns the region from here
        win32gui.SetWindowPos(self.handle, win32con.HWND_TOPMOST, left, top, width, height,
                              win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
        self._place = place

    def hide(self):
        if self._place is not None:
            win32gui.ShowWindow(self.handle, win32con.SW_HIDE)
            self._place = None

    def close(self):
        if self.handle:
            win32gui.DestroyWindow(self.handle)
            self.handle = 0
