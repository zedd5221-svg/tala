"""Makes Tala.exe: python build.py [folder]. Without a folder it is Tala on the drive of the libraries, so D:\\Tala.

Run it again after a change. Your settings, the speech files and your keys stay.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from config import ASSISTANT_NAME, MODELS, ROOT

WORK = Path(sys.prefix) / "build"
PROGRAM, PARTS = f"{ASSISTANT_NAME}.exe", "_internal"
UNUSED = ["tkinter", "matplotlib", "pytest", "IPython", "PySide6.QtQuick3D", "PySide6.QtCharts"]
VERSION = """VSVersionInfo(ffi=FixedFileInfo(filevers=(1, 0, 0, 0), prodvers=(1, 0, 0, 0)), kids=[
  StringFileInfo([StringTable("040904B0", [StringStruct("FileDescription", "{0}"), StringStruct("ProductName", "{0}"),
    StringStruct("FileVersion", "1.0"), StringStruct("ProductVersion", "1.0")])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])])"""


def make():
    import PyInstaller.__main__
    WORK.mkdir(exist_ok=True)
    os.environ["PYINSTALLER_CONFIG_DIR"] = str(WORK / "cache")
    (WORK / "version.txt").write_text(VERSION.format(ASSISTANT_NAME), encoding="utf-8")
    subprocess.run([sys.executable, __file__, "--icon"], check=True)
    PyInstaller.__main__.run([
        str(ROOT / "tala.py"), "--name", ASSISTANT_NAME, "--windowed", "--noconfirm", "--log-level", "WARN",
        "--icon", str(WORK / "star.ico"), "--version-file", str(WORK / "version.txt"),
        "--distpath", str(WORK / "dist"), "--workpath", str(WORK / "work"), "--specpath", str(WORK),
        *(f"--add-data={ROOT / name}{os.pathsep}{goal}" for name, goal in (("web", "web"), ("prompts", "prompts"), ("ais.json", "."))),
        "--collect-data", "rapidocr", "--collect-binaries", "sherpa_onnx",
        *(f"--exclude-module={name}" for name in UNUSED)])
    return WORK / "dist" / ASSISTANT_NAME


def icon():
    """The star from the tray, as a file."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PIL import Image
    from PySide6.QtWidgets import QApplication

    from tray import star_icon
    app = QApplication([])
    star_icon().pixmap(256, 256).save(str(WORK / "star.png"))
    with Image.open(WORK / "star.png") as star:
        small = star.convert("RGBA").resize((16, 16), Image.Resampling.NEAREST)
    sizes = [small.resize((n, n), Image.Resampling.NEAREST) for n in (256, 64, 48, 32, 16)]
    sizes[0].save(WORK / "star.ico", sizes=[star.size for star in sizes], append_images=sizes[1:])
    del app


def link(source, goal):
    """The same files in a second place, without using the space twice."""
    for file in source.rglob("*"):
        there = goal / file.relative_to(source)
        if file.is_file() and file.suffix != ".part" and not there.exists():
            there.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(file, there)
            except OSError:
                shutil.copy2(file, there)


def check(made):
    home = WORK / "home"
    link(MODELS, home / "models")
    code = subprocess.run([made / PROGRAM, "--check"], env={**os.environ, "TALA_HOME": str(home)}, timeout=180).returncode
    print((home / "data" / "log.txt").read_text(encoding="utf-8"))
    if code:
        sys.exit("Something is missing in the new app, so the old one stays.")


def put(made, goal):
    if goal.exists() and any(goal.iterdir()) and not (goal / PROGRAM).exists():
        sys.exit(f"{goal} already holds something else. Choose another folder: python build.py <folder>")
    goal.mkdir(parents=True, exist_ok=True)
    old = WORK / "old"
    shutil.rmtree(old, ignore_errors=True)
    old.mkdir()
    for name in (PARTS, PROGRAM):
        if (goal / name).exists():
            try:
                shutil.move(goal / name, old / name) if goal.drive != old.drive else os.replace(goal / name, old / name)
            except PermissionError:
                sys.exit(f"{ASSISTANT_NAME} is running. Quit her first: right-click the star next to the clock.")
        shutil.move(made / name, goal / name)
    if not (goal / "data").exists():        # the first time: take your settings along
        for file in (ROOT / "ais.json", *(ROOT / "data").glob("*.json")):
            there = goal / file.relative_to(ROOT)
            there.parent.mkdir(exist_ok=True)
            shutil.copy2(file, there)
    link(MODELS, goal / "models")
    shutil.rmtree(old, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--icon"]:
        icon()
        sys.exit()
    folder = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(Path(sys.prefix).anchor) / ASSISTANT_NAME
    new = make()
    check(new)
    put(new, folder)
    print(f"Done: {folder / PROGRAM}")
