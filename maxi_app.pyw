import ctypes
import os
import subprocess
import time
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
PYTHON = FOLDER / ".venv" / "Scripts" / "python.exe"
URL = "http://127.0.0.1:8000"
PROFILE = Path(os.environ.get("LOCALAPPDATA", str(FOLDER))) / "MAXI" / "browser-profile"


def message(text):
    ctypes.windll.user32.MessageBoxW(0, text, "MAXI", 0x10)


def server_ready():
    try:
        urllib.request.urlopen(URL, timeout=1)
        return True
    except Exception:
        return False


def find_browser():
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        local + r"\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def main():
    server = None
    try:
        if not server_ready():
            log = open(FOLDER / "maxi.log", "w")
            server = subprocess.Popen(
                [str(PYTHON), "-m", "uvicorn", "server:app"],
                cwd=FOLDER, stdout=log, stderr=log,
                creationflags=0x08000000,
            )
            for _ in range(60):
                if server_ready() or server.poll() is not None:
                    break
                time.sleep(0.5)
            if not server_ready():
                message("MAXI could not start. Open maxi.log in the MAXI folder to see why.")
                return

        browser = find_browser()
        if not browser:
            message("Chrome or Edge was not found on this computer.")
            return

        PROFILE.mkdir(parents=True, exist_ok=True)
        window = subprocess.Popen([
            browser,
            "--app=" + URL,
            "--user-data-dir=" + str(PROFILE),
            "--window-size=1400,900",
            "--disable-background-mode",
        ])
        window.wait()
    finally:
        if server and server.poll() is None:
            server.terminate()


main()