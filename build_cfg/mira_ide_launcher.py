r"""Mira.IDE launcher: the frozen entry point (build_cfg/mira_ide.spec).

Runs the unchanged mira.ide server (prod/mira_sys/server.py) as a local app:
  * binds 127.0.0.1 only, on a free port (never 0.0.0.0; lan.local is ignored), and refuses any other Host header
  * opens Mira in a DECK HOST window: the real Maker_CC/ROM_DECK/shell/deck_host.py (pywebview + WebView2 +
    the frameless caption), bundled into this exe and run in-process. No browser. Closing the window quits.
    (The browser is only an explicit opt-in: --browser.)
  * keeps per-user state in %LOCALAPPDATA%\mira.ide-app (bins.yaml, styles\, push\), never in the dev Mira's
    %LOCALAPPDATA%\mira.ide; the first run is empty
Nothing from the maker's machine is read: the shared Sky painter and the colour picker ship inside the build.

Flags: --port N (0 = any free port)   --browser (use the default browser instead of the window)
       --no-window (server only, no window; --no-browser is the same)
env:   MIRA_IDE_PORT, MIRA_IDE_NO_BROWSER=1 / MIRA_IDE_NO_WINDOW=1 (server only)
"""
from __future__ import annotations

import argparse
import contextlib
import os
import signal
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
BASE = Path(getattr(sys, "_MEIPASS", "") or Path(__file__).resolve().parent)  # where the bundled files live
EXE_DIR = Path(sys.executable).resolve().parent if FROZEN else BASE
HOST = "127.0.0.1"
PREFERRED_PORT = 43587
STATE_NAME = "mira.ide-app"  # not "mira.ide": Windows paths ignore case, so Mira.IDE would be the dev Mira's folder


def state_dir() -> Path:
    la = os.environ.get("LOCALAPPDATA", "").strip()
    return (Path(la) / STATE_NAME) if la else (EXE_DIR / "mira-state")


def read_version() -> str:
    for f in (BASE / "VERSION", Path(__file__).resolve().parent / "VERSION"):
        with contextlib.suppress(OSError):
            return f.read_text(encoding="utf-8").strip()
    return "dev"


def dev_paths() -> None:
    """Unfrozen run (for checking the launcher itself): point at the source tree."""
    here = Path(__file__).resolve().parent
    rom = here.parent
    sys.path[:0] = [str(rom / "prod" / "mira_sys"), str(rom.parent.parent / ".mypi" / "libs" / "sky"),
                    str(rom.parent.parent / "Maker_CC" / "ROM_DECK" / "shell")]  # deck_host.py, the one Deck Host


def prepare(state: Path):
    """Import the server, wired to this user's state instead of the maker's folders."""
    state.mkdir(parents=True, exist_ok=True)
    (state / "styles").mkdir(exist_ok=True)
    os.environ["MIDE_PUSH_DIR"] = str(state / "push")  # push.py would default to %LOCALAPPDATA%\mira.ide\push
    os.environ["MIRA_CLR_FAVS"] = str(state / "colorpick-favorites.json")  # absent = empty favorites
    os.environ["COLORPICK_DIR"] = str(BASE / "colorpick")
    if not FROZEN:
        dev_paths()
        os.environ["COLORPICK_DIR"] = str(Path(__file__).resolve().parent.parent.parent.parent / ".mypi" / "libs" / "colorpick")
    import sky  # the shared Sky painter, bundled; server.py reaches it as `preview`
    sky.MISSING_MARKS = True
    sys.modules["preview"] = sky
    if FROZEN:
        sky.READ_SHEET = BASE / "sky-read.css"
    import server
    server.BINS_YAML = state / "bins.yaml"
    server.styles_dir = lambda: state / "styles"
    server.www_dir = lambda: None
    server.LAN_ON, server.BIND = False, HOST
    if not server.BINS_YAML.exists():
        server.write_bins([])
    return server


def make_handler(server, ico: bytes | None):
    class Handler(server.Handler):
        port = 0

        def parse_request(self) -> bool:
            if not super().parse_request():
                return False
            host = (self.headers.get("Host") or "").strip().lower()
            if host not in (f"{HOST}:{self.port}", f"localhost:{self.port}"):  # DNS-rebinding guard
                self.send_error(421, "Mira.IDE answers only on 127.0.0.1 / localhost")
                return False
            return True

        def do_GET(self):
            if ico and self.path.split("?", 1)[0] == "/favicon.ico":
                return self._send(200, ico, "image/x-icon")
            return super().do_GET()
    return Handler


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # Windows SO_REUSEADDR would let us share a port someone else holds
    daemon_threads = True


def bind(handler, want: int):
    """want < 0: our preferred port, else any free one. want == 0: any free one. want > 0: exactly that."""
    tries = [PREFERRED_PORT, 0] if want < 0 else [want]
    last = None
    for p in tries:
        try:
            return Server((HOST, p), handler)
        except OSError as e:
            last = e
    raise last


WEBVIEW2_URL = "https://developer.microsoft.com/microsoft-edge/webview2/"


def webview2_present() -> bool:
    """The Microsoft WebView2 runtime (what a Deck Host window draws with; built into Windows 11 and current Windows 10)."""
    if sys.platform != "win32":
        return False
    import winreg
    guid = r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\EdgeUpdate\Clients"),
                      (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients")):
        with contextlib.suppress(OSError):
            with winreg.OpenKey(hive, sub + guid) as k:
                if str(winreg.QueryValueEx(k, "pv")[0]).strip("0.") != "":
                    return True
    return False


def tell(text: str) -> None:
    """Say it where a double-clicking user will see it (this exe has no console), and in the console if there is one."""
    print(text, flush=True)
    if sys.platform == "win32":
        with contextlib.suppress(Exception):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "Mira.IDE", 0x10)


def attach_console() -> None:
    """The exe is windowed (no black console on a double-click). For the command-line modes (--browser, --no-window)
    join the console it was started from, if any, so Ctrl+C / Ctrl+Break and the printed lines work there."""
    if not (FROZEN and sys.platform == "win32"):
        return
    with contextlib.suppress(Exception):
        import ctypes
        if ctypes.windll.kernel32.AttachConsole(-1):  # ATTACH_PARENT_PROCESS
            if sys.stdout is None:
                sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
            if sys.stderr is None:
                sys.stderr = sys.stdout


def open_deck_window(url: str, state: Path) -> int:
    """Open Mira in a Deck Host window and block until it is closed. 0 = closed normally."""
    if not webview2_present():
        tell("Mira.IDE needs the Microsoft WebView2 runtime to open its window.\n"
             "It is built into Windows 11 and current Windows 10; this PC does not seem to have it.\n\n"
             "Install it (free) from:\n  " + WEBVIEW2_URL + "\nthen start Mira.IDE again.\n\n"
             "(To use your web browser instead, run Mira.IDE.exe --browser from a command prompt.)")
        return 2
    try:
        import deck_host  # Maker_CC/ROM_DECK/shell/deck_host.py, bundled by build_cfg/mira_ide.spec
    except (ImportError, SystemExit) as e:  # deck_host exits when pywebview is missing
        tell(f"Mira.IDE could not load its window runtime (Deck Host): {e}")
        return 3
    # Deck Host keeps its log, WebView2 profile and window layout under runtime_dir()/HERE: put them in the user's state folder,
    # not in the unzipped program folder.
    deck_host.runtime_dir = lambda: state
    deck_host.HERE = state
    try:
        deck_host.main(["--title", "MIRA IDE", "--profile", "desk", "--width", "1400", "--height", "800",
                        "--url", url, "--health", url + "api/health", "--health-timeout", "20",
                        "--keep-login", "--no-debug"])  # --keep-login: a persistent profile, so the theme/mode choices survive a restart
    except SystemExit as e:
        if e.code not in (0, None):
            tell(f"Mira.IDE's window could not start (Deck Host exit {e.code}). Details: {state / 'deck-host.log'}")
            return 4
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="Mira.IDE", description="Mira.IDE: edit and preview Sky pages locally")
    ap.add_argument("--no-window", "--no-browser", dest="no_window", action="store_true",
                    help="server only: open no window (for tests)")
    ap.add_argument("--browser", action="store_true", help="open the default web browser instead of the Deck Host window")
    ap.add_argument("--port", type=int, default=int(os.environ.get("MIRA_IDE_PORT", "-1")),
                    help="port on 127.0.0.1 (default: %d, else any free port; 0 = any free port)" % PREFERRED_PORT)
    args = ap.parse_args(argv)
    server_only = args.no_window or os.environ.get("MIRA_IDE_NO_BROWSER") == "1" or os.environ.get("MIRA_IDE_NO_WINDOW") == "1"
    if args.browser or server_only:
        attach_console()
    if sys.stdout is not None:
        with contextlib.suppress(Exception):
            sys.stdout.reconfigure(errors="replace")
    state = state_dir()
    server = prepare(state)
    ico = None
    with contextlib.suppress(OSError):
        ico = (BASE / "mira-ide.ico").read_bytes()
    handler = make_handler(server, ico)
    httpd = bind(handler, args.port)
    port = httpd.server_address[1]
    handler.port = port
    server.PORT = port
    url = f"http://{HOST}:{port}/"
    stop = threading.Event()

    def quit_now(*_):
        stop.set()

    for name in ("SIGINT", "SIGBREAK", "SIGTERM"):
        if hasattr(signal, name):
            with contextlib.suppress(ValueError, OSError):
                signal.signal(getattr(signal, name), quit_now)
    if sys.platform == "win32":  # closing the console window / logoff / shutdown
        import ctypes
        HandlerRoutine = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)

        @HandlerRoutine
        def on_ctrl(kind):
            stop.set()
            if kind in (2, 5, 6):  # close / logoff / shutdown: Windows ends the process after we return
                done.wait(4)
            return 1
        done = threading.Event()
        ctypes.windll.kernel32.SetConsoleCtrlHandler(on_ctrl, 1)
        with contextlib.suppress(Exception):
            ctypes.windll.kernel32.SetConsoleTitleW("Mira.IDE " + read_version())
    else:
        done = threading.Event()

    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    print(f"Mira.IDE {read_version()}", flush=True)
    print(f"  running at {url}   (this PC only: {HOST})", flush=True)
    print(f"  your settings: {state}", flush=True)
    rc = 0
    if args.browser and not server_only:
        print("  --browser: opening your default web browser (close the console window or press Ctrl+C to quit).", flush=True)
        with contextlib.suppress(Exception):
            webbrowser.open(url)
    elif not server_only:
        rc = open_deck_window(url, state)  # the Deck Host window runs on this (main) thread; closing it quits Mira.IDE
        stop.set()
    else:
        print("  server only (no window): close this window (or press Ctrl+C) to quit.", flush=True)
    while not stop.wait(0.25):
        pass
    print("Mira.IDE: stopping...", flush=True)
    httpd.shutdown()
    httpd.server_close()
    done.set()
    print("Mira.IDE: stopped.", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())