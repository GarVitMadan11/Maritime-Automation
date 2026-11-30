"""
Standalone Desktop Launcher for pyTan Maritime Private Lead Engine.
Starts the FastAPI server automatically if not already running, then opens
the Leads-only view in a dedicated chromeless desktop app window (Edge/Chrome --app mode).
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8000/?mode=leads-only"


def is_port_open(host: str = "127.0.0.1", port: int = 8000) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def start_backend_if_needed() -> None:
    if is_port_open():
        return
    uvicorn_exe = ROOT / ".venv" / "Scripts" / "uvicorn.exe"
    cmd = [str(uvicorn_exe), "backend.main:app", "--app-dir", str(ROOT), "--host", "127.0.0.1", "--port", "8000", "--reload"]
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(cmd, cwd=str(ROOT), creationflags=creation_flags)
    for _ in range(40):
        if is_port_open():
            break
        time.sleep(0.25)


def open_desktop_app_window(url: str) -> None:
    candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if exe and os.path.exists(exe):
            subprocess.Popen([exe, f"--app={url}", "--window-size=1320,860"])
            return
    webbrowser.open(url)


if __name__ == "__main__":
    start_backend_if_needed()
    open_desktop_app_window(URL)
    sys.exit(0)
