#!/usr/bin/env python3
"""MIRA IDE standalone launcher: starts the server and opens it in the browser.

    python run-standalone.py            # start and open http://127.0.0.1:43187/
    python run-standalone.py --no-open  # start without opening a browser

Set MIDE_PORT to use a different port. Press Ctrl+C, or send SIGTERM, to stop.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER = ROOT / "prod" / "mira_sys" / "server.py"
PORT = os.environ.get("MIDE_PORT", "43187")
URL = f"http://127.0.0.1:{PORT}/"

_stop = threading.Event()


def healthy() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def main() -> int:
    if not SERVER.is_file():
        print(f"server missing: {SERVER}", file=sys.stderr)
        return 1
    open_browser = "--no-open" not in sys.argv[1:]
    if healthy():
        print(f"MIRA IDE is already running at {URL}")
        if open_browser:
            webbrowser.open(URL)
        return 0

    def request_stop(signum, frame):
        # Only set a flag here; the main loop stops the child server.
        _stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    env = dict(os.environ, MIDE_PORT=PORT, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen([sys.executable, str(SERVER)], cwd=str(SERVER.parent), env=env)
    print(f"MIRA IDE on {URL} (loopback only). Press Ctrl+C to stop.", flush=True)
    if open_browser:
        def opener() -> None:
            for _ in range(100):
                if healthy():
                    webbrowser.open(URL)
                    return
                if proc.poll() is not None or _stop.is_set():
                    return
                time.sleep(0.2)
        threading.Thread(target=opener, daemon=True).start()

    while proc.poll() is None and not _stop.is_set():
        time.sleep(0.1)

    if _stop.is_set():
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        print("\nMIRA IDE stopped.", flush=True)
        return 0
    return proc.returncode or 0


if __name__ == "__main__":
    raise SystemExit(main())
