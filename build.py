"""Run from the source tree using the isolated build environment."""

import os
import subprocess
import sys
from pathlib import Path

base = Path(__file__).resolve().parent
os.chdir(base)
from look import logo
from main import setup
from version import VERSION

app = setup(True)
Path("build").mkdir(exist_ok=True)
if not logo(128).save("build/radar.ico", "ICO"):
    raise RuntimeError("Could not write Windows icon.")
subprocess.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--noupx",
        "--name",
        "SuQingLootRadar-v" + VERSION,
        "--collect-data",
        "pypinyin",
        "--icon",
        "build/radar.ico",
        "--log-level",
        "WARN",
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "PySide6.QtNetwork",
        "--exclude-module",
        "PySide6.QtQml",
        "--exclude-module",
        "PySide6.QtQuick",
        "--exclude-module",
        "PySide6.QtOpenGL",
        "main.py",
    ],
    check=True,
)
