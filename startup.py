"""Start with Windows: one value in the registry, under Run. Task Manager shows it too, and can switch it off."""
import sys
import winreg

from config import ASSISTANT_NAME, FROZEN

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
SWITCHED_OFF = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
QUIET = "--quiet"           # only the dock, no office


def possible():
    return FROZEN           # without the app there is no single file to start


def command():
    return f'"{sys.executable}" {QUIET}'


def is_on():
    off = _read(SWITCHED_OFF)
    return _read(RUN) == command() and not (off and off[0] & 1)     # in Task Manager, an odd first byte means off


def turn(on):
    if possible():
        _remove(SWITCHED_OFF)
        if on:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
                winreg.SetValueEx(key, ASSISTANT_NAME, 0, winreg.REG_SZ, command())
        else:
            _remove(RUN)


def _read(path):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, ASSISTANT_NAME)[0]
    except OSError:
        return None


def _remove(path):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, ASSISTANT_NAME)
    except OSError:
        pass                # it was not there
