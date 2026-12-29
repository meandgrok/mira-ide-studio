#!/usr/bin/env python3
"""MIRA IDE - mira.ide. The MIRA editor, standalone.

Two faces: PAGE (YAML headers + markdown of one page) and CSS (one sheet in the shared
styles drawer). Pages come from mira.ide's own host bins (bins.yaml: name + root folder, any
folder the user picks). The shared drawer comes from mypi.yaml (root:, styles = root\\styles).
No host-site code is loaded. Removing a bin only drops it from bins.yaml; nothing on disk is touched.

Bound to 127.0.0.1. LAN mode (prod/lan.local MIRA_LAN=on + MIRA_LAN_PASS) binds 0.0.0.0 and puts
every page and API behind lan_gate.py for other devices on the home network; this PC skips it.
Writes: a page file (.md, .sky, .txt or X.rosedoc\\file.md) or a site sheet (.viz / .css, the css face)
inside a bin root, or a .css sheet in the styles drawer (picker "+ new sheet" makes one: stub + empty :root, never
over an existing sheet). Always temp file + swap, UTF-8 no BOM, and only if the
file did not change on disk since it was read (sha-256).

Rail right-click (files): new file, new folder, rename, delete. All inside a bin root, never
the root itself, never .dxe, never .trash. Rename stays in the same folder and refuses to
overwrite. Delete never erases: it moves the item to <bin root>\\.trash\\<YYYYMMDD-HHMMSS>\\<same
path>, so it can be put back by hand.

Site files (VIZCSS 20261113, be.imported's model): a bin can hold the same files as a be.imported site.
_shell.sky wraps the pages in its folder and below (nearest shell wins, <insert: subshell> nests).
style.viz (plain CSS inside; style.css when there is no .viz) loads on every page from the bin root down,
outermost first, after mira's own sheets. Any .viz / .css opens in the css face. The preview serves bin
files at /site/<bin>/<rel> (sheets, fonts, pictures only), so url(...) inside a sheet works as it reads.

Preview (preview.py): the editor text painted the way DEVOPS paints a page. Read only. Sheets
come from the styles drawer (/styles/...) and, when mypi.yaml names it, the DEVOPS www folder
(www:, read only) for pocket-www.css / dress.css / librarian.css. A bin that has style.viz /
style.css is painted bare (those www sheets omitted) so html / body / :root rules show.
The editor posts its text (/api/preview); the server keeps the last paint in memory and the
preview window (/preview, which frames /preview/page) pulls it, so it works in a Deck Host
window and in a browser. Wiki links in the preview (/api/pv-go) open another page of the
same bin. .dxe is never opened.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import ipaddress
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import lan_gate  # lan: copied from cc.srf rom-surface, plus home-network-only
import preview as pv
import push  # MIRAPUSH: link a bin to a be.imported account and push it (keys + state outside the bins)
import colorpick_favs  # colorpick-s2: read-only CLR CAT favorites for the coat picker

SKU = "mira.ide"
HERE = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("MIDE_PORT", "43187"))
LAN_LOCAL = HERE.parent / "lan.local"  # lan: opt-in switch, git-ignored (*.local)
MAX_TEXT = 4_000_000
STATIC_DIRS = ("assets", "css", "fonts", "vendor")

# Bundled Deck skins (DEX_DARK, DEX_LIGHT, POCKET WWW) live in mira_sys/skins.
# dsc_serve.py is imported from that folder, or from Maker_CC/ROM_DECK/skins in a source checkout.
def skins_start():
    bundled = HERE / "skins"
    return bundled if (bundled / "dsc-load.js").is_file() else Path()

def _load_dsc_serve():
    try:
        from dsc_serve import try_serve
        return try_serve
    except ImportError:
        pass
    for p in (HERE / "skins", *(
        parent / "Maker_CC" / "ROM_DECK" / "skins" for parent in HERE.resolve().parents
    )):
        if (p / "dsc_serve.py").is_file():
            sys.path.insert(0, str(p))
            from dsc_serve import try_serve
            return try_serve
    return None

_SKINS_TRY = None  # loaded on first /skins/ request
def _default_bins_yaml() -> Path:
    env_file = os.environ.get("MIDE_BINS_FILE", "").strip()
    if env_file:
        return Path(env_file)
    app_data = os.environ.get("ROSEWOOD_APP_DATA_DIR", "").strip()
    if app_data:
        return Path(app_data) / SKU / "bins.yaml"
    return HERE / "bins.yaml"


BINS_YAML = _default_bins_yaml()
PICK_LOCK = threading.Lock()
BINS_LOCK = threading.Lock()
FS_LOCK = threading.Lock()
TRASH = ".trash"
PV_LOCK = threading.Lock()
PV_SHEET: dict = {"seq": 0, "name": "", "text": None, "href": ""}  # css face text for the preview (None = as kept); href: a bin sheet's /site/ path
PV_LAST: dict = {"seq": 0, "key": "", "html": "", "body": "", "unfilled": [], "rel": "", "bin": None,
                 "nav": False, "seen": 0.0,
                 "sheets": []}  # VIZLIVE2: the sheet addresses (no ?) the last paint wears, @imports included
SITE_SHEET_EXT = (".viz", ".css")  # a bin's own sheets (be.imported: style.viz; .css = the old name)
SITE_SERVE_EXT = {".viz", ".css", ".ttf", ".otf", ".woff", ".woff2", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".bmp"}
STYLE_EXT = {".css", ".ttf", ".otf", ".woff", ".woff2", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WIN_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)


def _lan_settings() -> tuple[bool, str]:
    """lan.local KEY=value lines: MIRA_LAN=on, MIRA_LAN_PASS=<passphrase>.
    No file / not on / no passphrase = local only, as before."""
    vals: dict[str, str] = {}
    with contextlib.suppress(OSError):
        for line in LAN_LOCAL.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip()
    on = vals.get("MIRA_LAN", "").lower() in ("on", "1", "yes", "true")
    secret = vals.get("MIRA_LAN_PASS", "")
    return (on and bool(secret)), secret


LAN_ON, LAN_PASS = _lan_settings()
BIND = "0.0.0.0" if LAN_ON else HOST


# ---------- settings (tiny YAML: `key: value` lines and `- name/root` lists) ----------

def _unq(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1]
    return v


def read_kv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    with contextlib.suppress(OSError):
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            s = line.split(" #", 1)[0].rstrip()
            if s and not s.startswith(("#", " ", "-")) and ":" in s:
                k, v = s.split(":", 1)
                out[k.strip()] = _unq(v)
    return out


def read_list(path: Path, key: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    inside = False
    with contextlib.suppress(OSError):
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line.startswith((" ", "-")):
                inside = line.split(":", 1)[0].strip() == key
                continue
            if not inside:
                continue
            s = line.strip()
            if s.startswith("- "):
                rows.append({})
                s = s[2:]
            if rows and ":" in s:
                k, v = s.split(":", 1)
                rows[-1][k.strip()] = _unq(v)
    return rows


def mypi_root() -> Path | None:
    """The shared .mypi folder, if there is one: MYPI_ROOT (the Surface passes it to every rom), else
    mypi.yaml root: (optional, absolute or relative to this folder), else a parent .mypi/ folder above
    this repo (dropped in rom-deck-surface/roms/ or a wider tree). None when cloned standalone."""
    cands = pv.mypi_candidates()
    for c in cands:
        if c.is_dir():
            return c
    return cands[0] if cands and os.environ.get("MYPI_ROOT", "").strip() else None


def styles_dir() -> Path:
    """The shared styles drawer: <shared .mypi>/styles when a shared .mypi is found, else the local
    styles/ folder beside this file (a standalone clone)."""
    root = mypi_root()
    if root is not None:
        return root / "styles"
    return HERE / "styles"


def www_dir() -> Path | None:
    """Optional extra preview sheets (www:, read only). Optional."""
    w = read_kv(HERE / "mypi.yaml").get("www", "")
    p = Path(w) if w else None
    return p if p is not None and p.is_dir() else None


_MYPI_PART = re.compile(r"[A-Za-z0-9 ._!-]+")


def colorpick_dir() -> Path:
    """COLORPICK_DIR if set, else <shared .mypi>/libs/colorpick when it is there, else the bundled
    vendor/colorpick (a standalone clone)."""
    env = os.environ.get("COLORPICK_DIR", "").strip()
    if env:
        return Path(env)
    for root in pv.mypi_candidates():
        lib = root / "libs" / "colorpick"
        if lib.is_dir():
            return lib
    return HERE / "vendor" / "colorpick"


def safe_colorpick_file(url_path: str, root: Path | None = None) -> Path | None:
    """Resolve /mypi/libs/colorpick/<rel> inside the lib folder. None if unsafe or missing."""
    prefix = "/mypi/libs/colorpick"
    if url_path != prefix and not url_path.startswith(prefix + "/"):
        return None
    rel = url_path[len(prefix):].lstrip("/")
    if not rel:
        return None
    parts = rel.split("/")
    if not all(_MYPI_PART.fullmatch(x) and x not in (".", "..") for x in parts):
        return None
    base = (root if root is not None else colorpick_dir()).resolve()
    try:
        target = base.joinpath(*parts).resolve()
        target.relative_to(base)
    except (OSError, ValueError):
        return None
    return target if target.is_file() else None


def bins() -> list[dict[str, str]]:
    return [{"name": r.get("name") or r["root"], "root": r["root"]}
            for r in read_list(BINS_YAML, "bins") if r.get("root")]


def _q(v: str) -> str:
    return "'" + v.replace("'", "''") + "'"


def write_bins(rows: list[dict[str, str]]) -> None:
    out = ["# mira.ide host bins: any folder you pick, shown in the left rail.",
           "# Removing a bin only drops it from this list. The folder stays on disk.",
           "bins:" + ("" if rows else " []")]
    for r in rows:
        out += ["  - name: " + _q(r["name"]), "    root: " + _q(r["root"])]
    atomic_write(BINS_YAML, "\n".join(out) + "\n")


def add_bin(root: str, name: str) -> dict:
    root = (root or "").strip().strip('"')
    if not root:
        return {"_code": 400, "error": "type or pick a folder"}
    p = Path(os.path.expandvars(root)).expanduser()
    if not p.is_absolute():
        return {"_code": 400, "error": "use a full path, like C:\\folder"}
    p = p.resolve()
    if any(c.suffix.lower() == ".dxe" for c in [p, *p.parents]):
        return {"_code": 400, "error": ".dxe folders are never opened"}
    if not p.is_dir():
        return {"_code": 400, "error": "no such folder"}
    with BINS_LOCK:
        rows = bins()
        for i, r in enumerate(rows):
            if Path(r["root"]).resolve() == p:
                return {"ok": True, "index": i, "bins": rows, "note": "already a bin"}
        rows.append({"name": (name or "").strip() or p.name or str(p), "root": str(p)})
        write_bins(rows)
        return {"ok": True, "index": len(rows) - 1, "bins": rows}


def remove_bin(root: str) -> dict:
    with BINS_LOCK:
        rows = bins()
        keep = [r for r in rows if r["root"] != root]
        if len(keep) == len(rows):
            return {"_code": 404, "error": "not in the list"}
        write_bins(keep)
        return {"ok": True, "bins": keep}


def pick_folder_native() -> str:
    """Windows folder navigator (pick_folder.ps1, from File Cabinet). Empty = cancel."""
    if sys.platform != "win32":
        return ""
    try:
        script = (HERE / "pick_folder.ps1").read_text(encoding="utf-8-sig")
        enc = base64.b64encode(script.encode("utf-16le")).decode("ascii")
        out = subprocess.run(["powershell", "-NoProfile", "-STA", "-EncodedCommand", enc],
                             capture_output=True, text=True, timeout=180,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    return (out.stdout or "").strip() if out.returncode == 0 else ""


# ---------- files ----------

def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".midetmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def inside(root: Path, rel: str) -> Path:
    root = root.resolve()
    p = (root / (rel or "")).resolve()
    p.relative_to(root)  # ValueError when it escapes
    if any(c.suffix.lower() == ".dxe" for c in [p, *p.parents]):
        raise ValueError(".dxe is never opened")
    return p


def bin_root(i: str) -> Path:
    n = int(i)
    if n < 0:
        raise IndexError("no such bin")
    return Path(bins()[n]["root"])


def page_file(p: Path) -> Path:
    if p.is_dir() and p.suffix.lower() == ".rosedoc":
        return p / "file.md"
    if p.suffix.lower() in (".md", ".sky", ".txt") and p.is_file():
        return p
    raise ValueError("not a rosedoc, .md, .sky or .txt file")


def list_dir(root: Path, rel: str) -> list[dict]:
    base = inside(root, rel)
    out = []
    for c in sorted(base.iterdir(), key=lambda x: (not x.is_dir() or x.suffix.lower() == ".rosedoc", x.name.lower())):
        if c.name.startswith(".") or c.name == "__pycache__":
            continue
        suf = c.suffix.lower()
        if c.is_dir():
            if suf == ".dxe":
                continue
            k = "rosedoc" if suf == ".rosedoc" else "dir"
        elif suf == ".md":
            k = "md"
        elif suf == ".sky":
            k = "sky"
        elif suf == ".txt":
            k = "txt"
        elif suf in SITE_SHEET_EXT:
            k = suf[1:]  # "viz" / "css": a site sheet, opens in the css face
        elif suf == ".dxe":
            continue
        else:
            k = "file"
        out.append({"name": c.name, "rel": c.relative_to(root.resolve()).as_posix(), "kind": k})
    return out


# ---------- rail right-click: new / rename / delete (to .trash) ----------

def search_bin(root: Path, query: str, limit: int = 60) -> list[dict]:
    """Recursive filename/path search inside a bin, skipping hidden dirs, .trash, and .dxe."""
    q = (query or "").strip().lower()
    if not q:
        return []
    base = root.resolve()
    out: list[dict] = []
    stack: list[Path] = [base]
    while stack and len(out) < limit:
        cur = stack.pop()
        try:
            entries = sorted(cur.iterdir(), key=lambda x: x.name.lower())
        except OSError:
            continue
        dirs: list[Path] = []
        for c in entries:
            if c.name.startswith(".") or c.name == "__pycache__":
                continue
            ext = c.suffix.lower()
            if ext == ".dxe":
                continue
            rel = c.relative_to(base).as_posix()
            if c.is_dir() and ext == ".rosedoc":
                if q in c.name.lower() or q in rel.lower():
                    out.append({"name": c.name, "rel": rel, "kind": "rosedoc"})
            elif c.is_dir():
                if q in c.name.lower() or q in rel.lower():
                    out.append({"name": c.name, "rel": rel, "kind": "dir"})
                dirs.append(c)
            elif c.is_file():
                kind = {".md": "md", ".sky": "sky", ".txt": "txt", ".viz": "viz", ".css": "css"}.get(ext, "other")
                if q in c.name.lower() or q in rel.lower():
                    out.append({"name": c.name, "rel": rel, "kind": kind})
            if len(out) >= limit:
                break
        for d in reversed(dirs):
            stack.append(d)
    return out


def plain_name(name: str) -> str:
    n = (name or "").strip()
    if not n or n in (".", "..") or ".." in n or BAD_NAME.search(n):
        raise ValueError("a plain name only: no / \\ : * ? \" < > | or ..")
    if n.startswith("."):
        raise ValueError("names starting with . are hidden in the rail")
    if n.endswith((".", " ")) or WIN_RESERVED.match(n):
        raise ValueError("Windows will not take that name")
    if n.lower().endswith(".dxe"):
        raise ValueError(".dxe is never touched")
    return n


def fs_item(root: Path, rel: str) -> Path:
    """An existing item in the bin: not the root, not under .trash, not .dxe."""
    p = inside(root, rel)
    parts = p.relative_to(root.resolve()).parts
    if not parts:
        raise ValueError("that is the bin itself")
    if TRASH in parts:
        raise ValueError(".trash is left alone")
    if not p.exists():
        raise FileNotFoundError("it is not there any more")
    return p


def fs_folder(root: Path, rel: str) -> Path:
    p = inside(root, rel)
    if TRASH in p.relative_to(root.resolve()).parts:
        raise ValueError(".trash is left alone")
    if not p.is_dir():
        raise ValueError("not a folder")
    if p.suffix.lower() == ".rosedoc":
        raise ValueError("a .rosedoc is a page, not a folder")
    return p


def fs_rel(root: Path, p: Path) -> str:
    return p.relative_to(root.resolve()).as_posix()


NEW_EXT = (".sky", ".md", ".rosedoc", ".txt", ".viz", ".css")  # the new-file type dropdown (.sky is its default)
SHELL_STARTER = "<header site>\n# <field: site>\n</>\n<main page>\n<insert: paper>\n</>\n"  # be.imported's starter shell


def sheet_stub(name: str) -> str:
    """A new .viz / .css starts like be.imported's: a name line and an empty :root."""
    return f"/* {name} */\n:root {{\n}}\n"


def shell_stub(root: Path, parent: Path) -> str:
    """A new _shell.sky starts as a copy of the nearest one above it in the bin (be.imported copies the top
    one), else be.imported's starter shell. Read with its own line endings; never a BOM."""
    cur, top = parent.resolve().parent, root.resolve()
    while True:
        try:
            cur.relative_to(top)
        except ValueError:
            break
        f = cur / "_shell.sky"
        if f.is_file():
            with contextlib.suppress(OSError, UnicodeDecodeError):
                return f.read_bytes().decode("utf-8-sig")
        if cur == top or cur.parent == cur:
            break
        cur = cur.parent
    return SHELL_STARTER


def fs_new(root: Path, dir_rel: str, name: str, folder: bool, ext: str = "") -> dict:
    parent = fs_folder(root, dir_rel)
    n = plain_name(name)
    if not folder and Path(n).suffix.lower() not in NEW_EXT:  # a typed .sky/.md/.rosedoc/.txt/.viz/.css wins
        if ext.lower() in NEW_EXT:
            n = plain_name(n + ext.lower())
        elif not Path(n).suffix:  # no dropdown sent: a folder that already holds Sky pages gets .sky, else .md
            n += ".sky" if any(c.is_file() and c.suffix.lower() == ".sky" for c in parent.iterdir()) else ".md"
    target = parent / n
    suf = "" if folder else target.suffix.lower()
    with FS_LOCK:
        if target.exists():
            return {"_code": 409, "error": f"{fs_rel(root, target)} is already there", "path": fs_rel(root, target)}
        if folder:
            target.mkdir()
        elif suf == ".rosedoc":  # a rosedoc is a folder X.rosedoc with its page in file.md
            target.mkdir()
            with open(target / "file.md", "xb"):
                pass
        else:
            seed = (sheet_stub(n) if suf in SITE_SHEET_EXT else
                    shell_stub(root, parent) if n.lower() == "_shell.sky" else "")
            with open(target, "xb") as fh:
                fh.write(seed.encode("utf-8"))
    return {"ok": True, "rel": fs_rel(root, target),
            "kind": "dir" if folder else {".md": "md", ".sky": "sky", ".rosedoc": "rosedoc", ".txt": "txt",
                                          ".viz": "viz", ".css": "css"}.get(suf, "file")}


def fs_rename(root: Path, rel: str, name: str) -> dict:
    src = fs_item(root, rel)
    n = plain_name(name)
    keep = src.suffix.lower()
    if keep in (".rosedoc", ".md", ".sky", ".viz", ".css") and not Path(n).suffix and (src.is_dir() == (keep == ".rosedoc")):
        n += src.suffix  # X.rosedoc stays a page, X.md stays markdown, X.sky stays Sky, X.viz / X.css stay sheets
    dst = src.parent / n
    if dst.name == src.name:
        return {"ok": True, "rel": fs_rel(root, src), "from": fs_rel(root, src)}
    with FS_LOCK:
        if dst.exists() and not (dst.name.lower() == src.name.lower() and os.path.samefile(src, dst)):
            return {"_code": 409, "error": f"{fs_rel(root, dst)} is already there - nothing was overwritten", "path": fs_rel(root, dst)}
        os.rename(src, dst)
    return {"ok": True, "rel": fs_rel(root, dst), "from": fs_rel(root, src)}


def fs_trash(root: Path, rel: str) -> dict:
    src = fs_item(root, rel)
    rp = src.relative_to(root.resolve())
    with FS_LOCK:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base = root.resolve() / TRASH / stamp
        k = 2
        while (base / rp).exists():
            base = root.resolve() / TRASH / f"{stamp}-{k}"
            k += 1
        dst = base / rp
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.rename(src, dst)
    return {"ok": True, "rel": rp.as_posix(), "trash": fs_rel(root, dst)}


FM = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def split_page(text: str) -> tuple[str, str]:
    m = FM.match(text)
    return (m.group(1), text[m.end():]) if m else ("", text)


def join_page(headers: str, markdown: str) -> str:
    return ("---\n" + headers + "\n---\n" + markdown) if headers.strip() else markdown


def read_text(f: Path) -> tuple[str, str]:
    b = f.read_bytes()
    return b.decode("utf-8-sig", errors="replace").replace("\r\n", "\n"), sha(b)


def sheet_path(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.css", name or ""):
        raise ValueError("sheet name must be like name.css")
    return inside(styles_dir(), name)


def site_sheet(root: Path, rel: str) -> Path:
    """A .viz / .css file in a bin (the css face). Not under .trash."""
    f = inside(root, rel)
    if f.suffix.lower() not in SITE_SHEET_EXT or not f.is_file():
        raise ValueError("not a .viz or .css file")
    if TRASH in f.relative_to(root.resolve()).parts:
        raise ValueError(".trash is left alone")
    return f


def site_href(bin_index: int, root: Path):
    """preview: a bin file's address (/site/<bin>/<rel>), with ?v=<mtime> so a kept sheet is fetched fresh."""
    def href(p: Path) -> str:
        url = f"/site/{bin_index}/" + quote(p.resolve().relative_to(root.resolve()).as_posix())
        with contextlib.suppress(OSError):
            url += "?v=" + str(int(p.stat().st_mtime))
        return url
    return href


def keep_eol(f: Path, text: str) -> str:
    """The editor speaks \\n. A sheet that was kept with \\r\\n goes back with \\r\\n."""
    with contextlib.suppress(OSError):
        if b"\r\n" in f.read_bytes():
            return text.replace("\r\n", "\n").replace("\n", "\r\n")
    return text


def guarded_write(f: Path, want_sha: str, text: str) -> dict:
    if f.exists():
        cur = f.read_bytes()
        if sha(cur) != want_sha:
            return {"_code": 409, "error": "changed on disk since it was opened", "sha": sha(cur)}
    else:
        return {"_code": 404, "error": "file is gone"}
    atomic_write(f, text)
    return {"ok": True, "sha": sha(text.encode("utf-8"))}


def pv_query(q: dict | None) -> str:
    """The preview's own freshness query on a sheet request (live=<n> or v=<x>), "" when there is none."""
    q = q or {}
    return "&".join(f"{k}={q[k]}" for k in ("live", "v") if q.get(k) and re.fullmatch(r"[A-Za-z0-9._-]{1,40}", str(q[k])))


def pv_build(raw: bytes | None = None) -> str:
    """The preview window's build: a hash of preview.html as it is on disk right now."""
    return sha(raw if raw is not None else (HERE / "preview.html").read_bytes())[:12]


def pv_heal() -> str:
    """VIZLIVE: Deck Host keeps the preview sidecar open across updates (it only restores and shows it), so it
    can run an old preview.html (one that only live-swaps /styles/ sheets). Each full paint of the frame ends with
    this: if the window around it is not this build, that window reloads itself once. Read only; a frame opened on
    its own (no parent) does nothing."""
    b = pv_build()
    return ('<script>try{var P=window.parent;if(P!==window&&P.document.getElementById("pvFrame")&&P.__miraPvBuild!=="'
            + b + '")P.location.reload();}catch(e){}</script>')


# ---------- VIZLIVE2: every sheet the preview wears follows its file ----------
# The preview window used to learn about a sheet only from the css face (/api/pv-sheet), so a sheet kept by
# anything else (another editor, a script, a second mira window), or pulled in by @import, never reached it.
# Now each paint records the sheets it wears (links + their @imports, bin and drawer alike), /api/pv-last reports
# each one's file stamp, and the preview window swaps just the sheet whose stamp moved (no page reload).
CSS_IMPORT = re.compile(r"""(@import\s+(?:url\(\s*)?)(["']?)([^"')\s;]+)(\2)""", re.I)
WWW_SHEET = re.compile(r"/[A-Za-z0-9][A-Za-z0-9._-]*\.css")


def pv_sheet_file(href: str) -> Path | None:
    """The file behind a preview sheet address (/site/<bin>/<rel>, /styles/<name>, /base.css, /sky-read.css or a
    DEVOPS www sheet; any ?query dropped). None when it is not one of those or is not there. Read only."""
    path = unquote(href.split("?", 1)[0].split("#", 1)[0])
    try:
        if path.startswith("/site/"):
            b, _, rel = path[len("/site/"):].partition("/")
            root = bin_root(b)
            f = inside(root, rel)
            if f.suffix.lower() not in SITE_SHEET_EXT or TRASH in f.relative_to(root.resolve()).parts:
                return None
        elif path.startswith("/styles/"):
            f = inside(styles_dir(), path[len("/styles/"):])
            if f.suffix.lower() != ".css":
                return None
        elif path == "/base.css":
            f = HERE / "base.css"
        elif path == "/sky-read.css":
            f = Path(pv.READ_SHEET)
        elif WWW_SHEET.fullmatch(path) and www_dir() is not None:
            f = inside(www_dir(), path.lstrip("/"))
        else:
            return None
        return f if f.is_file() else None
    except (ValueError, IndexError, KeyError, OSError):
        return None


def css_imports(href: str, text: str) -> list[str]:
    """Same-site @import addresses in a sheet served at `href`, resolved against it (no query)."""
    out = []
    for m in CSS_IMPORT.finditer(text):
        u = m.group(3)
        if re.match(r"^[a-z][a-z0-9+.-]*:|^//", u, re.I):
            continue  # http:, data:, //host: not ours
        u = u.split("?", 1)[0].split("#", 1)[0]
        base = href.split("?", 1)[0]
        out.append(u if u.startswith("/") else base.rsplit("/", 1)[0] + "/" + u)
    return out


def pv_sheets(links: list[str], depth: int = 3) -> list[str]:
    """The sheets a paint wears: its links (no ?) and, down to `depth`, what they @import. Read only."""
    seen: list[str] = []
    todo = [(h.split("?", 1)[0], 0) for h in links]
    while todo:
        h, d = todo.pop(0)
        if h in seen:
            continue
        seen.append(h)
        f = pv_sheet_file(h)
        if f is None or d >= depth:
            continue
        with contextlib.suppress(OSError):
            todo += [(x, d + 1) for x in css_imports(h, f.read_text(encoding="utf-8", errors="replace"))]
    return seen


def pv_stamps(sheets: list[str]) -> dict:
    """href -> the file's stamp (mtime_ns + size) right now; "" when it is gone or not a file we serve."""
    out = {}
    for h in sheets:
        f = pv_sheet_file(h)
        try:
            st = f.stat() if f is not None else None
        except OSError:
            st = None
        out[h] = f"{st.st_mtime_ns:x}.{st.st_size:x}" if st else ""
    return out


def carry_query(text: str, query: str) -> str:
    """A sheet fetched as ?live=<n> / ?v=<x> hands the same query to its same-site @imports, so an imported sheet
    is fetched fresh (and, when it is the one being typed in, as the unsaved text) along with it."""
    if not query:
        return text

    def one(m: re.Match) -> str:
        u = m.group(3)
        if re.match(r"^[a-z][a-z0-9+.-]*:|^//", u, re.I):
            return m.group(0)
        u = u.split("?", 1)[0]
        return m.group(1) + m.group(2) + u + "?" + query + m.group(4)
    return CSS_IMPORT.sub(one, text)


# ---------- http ----------


def paint_preview(bin_index: int, rel: str, headers: str, markdown: str, nav: bool = False) -> dict:
    """Paint one page into PV_LAST. Site-sheet bins are bare (no DEVOPS www chrome)."""
    root = bin_root(str(bin_index))
    f = page_file(inside(root, rel))
    try:
        sd = styles_dir()
        sd = sd if sd.is_dir() else None
    except ValueError:
        sd = None
    bare = bool(pv.site_sheets(root, f.parent))
    r = pv.render(root, int(bin_index), f, str(headers or "").replace("\r\n", "\n"),
                  str(markdown or "").replace("\r\n", "\n"), sd, www_dir(),
                  site_href=site_href(int(bin_index), root), read_href="/sky-read.css",
                  bare=bare)
    # VIZLIVE2: the key names the sheets, not their ?v=<mtime>: a kept sheet is swapped in place by the
    # preview window (stamps), so the next paint of the same page swaps the body instead of reloading
    links = [h.split("?", 1)[0] for h in r["links"]]
    key = "|".join(links) + "#" + str(int(bin_index)) + "/" + str(rel) + "#" + str(r["env"])
    sheets = pv_sheets(links)
    with PV_LOCK:
        PV_LAST.update(seq=PV_LAST["seq"] + 1, key=key, html=r["html"], body=r["body"],
                       unfilled=r["unfilled"], rel=str(rel), bin=int(bin_index), sheets=sheets,
                       nav=bool(nav))
        watching = time.time() - PV_LAST["seen"] < 3
        seq = PV_LAST["seq"]
    return {"ok": True, "seq": seq, "env": r["env"], "unfilled": r["unfilled"],
            "minted": r["minted"], "watching": watching, "rel": str(rel), "bin": int(bin_index),
            "nav": bool(nav)}


_AUTHORITY = re.compile(r"(\[[0-9a-fA-F:.]+\]|[A-Za-z0-9.-]+)(?::([0-9]{1,5}))?")

def _host_allowed(h, host: str) -> bool:
    m = _AUTHORITY.fullmatch(host)
    if not m:
        return False
    name = m.group(1).lower()
    port = int(m.group(2)) if m.group(2) else 80
    if port != h.server.server_address[1]:
        return False
    if name in ("127.0.0.1", "localhost", "[::1]"):
        return True
    if not LAN_ON:
        return False
    try:
        ip = ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        machine = socket.gethostname().lower()
        local = {machine, machine.split(".")[0], machine.split(".")[0] + ".local"}
        return name in local
    return any(ip in net for net in lan_gate.HOME_NETS)

def request_guard(h) -> tuple[int, str] | None:
    """Shared check before any route, including the LAN sign-in gate."""
    hosts = h.headers.get_all("Host") or []
    if len(hosts) != 1 or not _host_allowed(h, hosts[0]):
        return 421, "miraIDE answers only on this computer's own addresses"
    if h.command in ("GET", "HEAD", "OPTIONS"):
        return None
    origins = h.headers.get_all("Origin") or []
    if len(origins) > 1 or (origins and origins[0].lower() != "http://" + hosts[0].lower()):
        return 403, "miraIDE does not accept changes from another website"
    fetch_site = (h.headers.get("Sec-Fetch-Site") or "").lower()
    if fetch_site and fetch_site not in ("same-origin", "none"):
        return 403, "miraIDE does not accept changes from another website"
    types = h.headers.get_all("Content-Type") or []
    if len(types) != 1 or types[0].split(";", 1)[0].strip().lower() != "application/json":
        return 415, "miraIDE accepts changes only as application/json"
    return None

def refuse_request(h, code: int, message: str) -> None:
    h.close_connection = True
    # Drain a small unread body so closing the socket does not discard the response.
    try:
        n = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        n = 0
    if 0 < n <= 65536 and not h.headers.get("Expect"):
        old = h.connection.gettimeout()
        try:
            h.connection.settimeout(0.5)
            h.rfile.read(n)
        except OSError:
            pass
        finally:
            h.connection.settimeout(old)
    h._json(code, {"ok": False, "error": message})

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        refused = request_guard(self)
        if refused:
            refuse_request(self, *refused)
            return False
        if not LAN_ON:
            return True
        return lan_gate.gate(self, LAN_PASS, "mide_lan", "MIRA IDE", "MIRA")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        code = obj.pop("_code", code) if isinstance(obj, dict) else code
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _bytes(self, code: int, ctype: str, data: bytes) -> None:
        self._send(code, data, ctype)

    def _static(self, path: str, q: dict | None = None) -> bool:
        if path.startswith("/skins/"):
            global _SKINS_TRY
            if _SKINS_TRY is None:
                _SKINS_TRY = _load_dsc_serve() or False
            start = skins_start()
            if _SKINS_TRY and start:
                return bool(_SKINS_TRY(self, path, start=start))
            return False
        if path in ("/", "/index.html"):
            f = HERE / "index.html"
        elif path == "/app.js":
            f = HERE / "app.js"
        elif path == "/rosewood.js":
            f = HERE / "rosewood.js"
        elif path == "/editor-spell.js":  # use miraIDE's CodeMirror-aware menu even when the desk relays /skins/
            f = skins_start() / "spell" / "spell.js"
        elif path.split("/")[1:2] and path.split("/")[1] in STATIC_DIRS:
            f = inside(HERE, path.lstrip("/"))
        elif path == "/preview":  # stamped with its build, so a frame can tell a stale window (pv_build)
            raw = (HERE / "preview.html").read_bytes()
            self._send(200, raw.replace(b"__MIRA_PV_BUILD__", pv_build(raw).encode("ascii")), "text/html; charset=utf-8")
            return True
        elif path == "/preview/page":  # the last paint the editor posted (memory only)
            with PV_LOCK:
                html = PV_LAST["html"]
            if not html:
                html = ('<!doctype html><meta charset="utf-8"><body style="font:12px monospace;padding:24px">'
                        "press preview in mira.ide</body>")
            self._send(200, (html + pv_heal()).encode("utf-8"), "text/html; charset=utf-8")
            return True
        elif path.startswith("/styles/"):  # preview: the shared drawer, read only
            f = inside(styles_dir(), path[len("/styles/"):])
            if f.suffix.lower() not in STYLE_EXT:
                raise ValueError("not a style file")
            if (q or {}).get("live"):  # ?live=<seq>: the css face's unsaved text for this sheet
                with PV_LOCK:
                    live = PV_SHEET["text"] if not PV_SHEET["href"] and PV_SHEET["name"].lower() == f.name.lower() else None
                if live is not None:
                    self._send(200, carry_query(live, pv_query(q)).encode("utf-8"), "text/css; charset=utf-8")
                    return True
        elif path.startswith("/site/"):  # preview: a bin's sheets / fonts / pictures, read only (VIZCSS)
            b, _, rel = path[len("/site/"):].partition("/")
            root = bin_root(b)
            f = inside(root, unquote(rel))
            if f.suffix.lower() not in SITE_SERVE_EXT or not f.is_file() or TRASH in f.relative_to(root.resolve()).parts:
                raise ValueError("not a site file")
            if (q or {}).get("live"):  # ?live=<seq>: the css face's unsaved text for this bin sheet
                with PV_LOCK:
                    live = PV_SHEET["text"] if PV_SHEET["href"] and unquote(PV_SHEET["href"]) == "/site/" + b + "/" + unquote(rel) else None
                if live is not None:
                    self._send(200, carry_query(live, pv_query(q)).encode("utf-8"), "text/css; charset=utf-8")
                    return True
        elif path == "/base.css":  # mira's own page sheet, linked before the coat (preview + baked HTML)
            f = HERE / "base.css"
        elif path == "/sky-read.css":  # Sky's shared reading defaults (libs\sky\sky-read.css; be.imported serves the same)
            f = pv.READ_SHEET
        elif re.fullmatch(r"/[A-Za-z0-9][A-Za-z0-9._-]*\.css", path) and www_dir() is not None:
            f = inside(www_dir(), path.lstrip("/"))  # preview: DEVOPS www sheets, read only
        elif path.startswith("/mypi/libs/colorpick/"):  # colorpick-s2: same-origin, read-only, path-safe
            f = safe_colorpick_file(path)
            if f is None:
                self._send(404, b"not found", "text/plain; charset=utf-8")
                return True
        else:
            return False
        ct = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if f.suffix in (".css", ".js", ".html"):
            ct = {".css": "text/css", ".js": "text/javascript", ".html": "text/html"}[f.suffix] + "; charset=utf-8"
        if f.suffix.lower() in (".viz", ".css"):  # a .viz is plain CSS inside (be.imported)
            ct = "text/css; charset=utf-8"
        if f.suffix == ".woff2":
            ct = "font/woff2"
        body = f.read_bytes()
        if f.suffix.lower() in (".viz", ".css") and pv_query(q) and path.startswith(("/site/", "/styles/")):
            body = carry_query(body.decode("utf-8", errors="replace"), pv_query(q)).encode("utf-8")
        self._send(200, body, ct)
        return True

    def _push(self, path: str, d: dict) -> None:
        """MIRAPUSH: link / unlink / plan / conflict / run. The key comes in once (link) and never goes back out."""
        root = bin_root(str(d["bin"]))
        try:
            if path == "/api/push/link":
                return self._json(200, push.link(root, str(d.get("site") or ""), str(d.get("key") or "")))
            if path == "/api/push/unlink":
                return self._json(200, push.unlink(root))
            if path == "/api/push/plan":
                return self._json(200, push.plan(root, bool(d.get("deletes"))))
            if path == "/api/push/conflict":
                return self._json(200, push.conflict_view(root, str(d.get("path") or "")))
            if path == "/api/push/run":
                lst = lambda k: [str(x) for x in (d.get(k) or []) if isinstance(x, str)]
                return self._json(200, push.run(root, lst("paths"), lst("force"), lst("deletes"), d.get("publish", True) is not False))
        except push.SiteError as e:
            return self._json(401 if e.code == 401 else 502, {"error": str(e), "site_code": e.code})
        except (ValueError, OSError) as e:
            return self._json(400, {"error": str(e)})
        return self._json(404, {"error": "no"})

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if self._static(u.path, q):
                return
            if u.path == "/api/colorpick/favorites":  # colorpick-s2: read-only; never writes her favorites.json
                self._json(200, {"ok": True, **colorpick_favs.read_clr_favorites()})
                return
            if u.path == "/api/health":
                return self._json(200, {"ok": True, "sku": SKU, "styles": str(styles_dir())})
            if u.path == "/api/bins":
                return self._json(200, {"bins": bins()})
            if u.path == "/api/ls":
                return self._json(200, {"items": list_dir(bin_root(q["bin"]), q.get("rel", ""))})
            if u.path == "/api/search":
                return self._json(200, {"items": search_bin(bin_root(q["bin"]), q.get("q", ""))})
            if u.path == "/api/page":
                root = bin_root(q["bin"])
                f = page_file(inside(root, q["rel"]))
                text, h = read_text(f)
                headers, md = split_page(text)
                cab = str(f.parent) if f.parent.suffix.lower() == ".rosedoc" else (str(f) if f.suffix.lower() == ".md" else "")
                return self._json(200, {"rel": q["rel"], "file": str(f), "cabinet_path": cab, "sha": h, "headers": headers, "markdown": md})
            if u.path == "/api/sheets":
                d = styles_dir()
                return self._json(200, {"dir": str(d), "sheets": sorted(p.name for p in d.glob("*.css"))})
            if u.path == "/api/sheet":
                f = sheet_path(q["name"])
                text, h = read_text(f)
                return self._json(200, {"name": f.name, "file": str(f), "sha": h, "text": text})
            if u.path == "/api/site-sheet":  # a bin's .viz / .css for the css face
                f = site_sheet(bin_root(q["bin"]), q["rel"])
                text, h = read_text(f)
                return self._json(200, {"rel": q["rel"], "name": f.name, "file": str(f), "sha": h, "text": text,
                                        "href": "/site/" + str(int(q["bin"])) + "/" + quote(q["rel"])})
            if u.path == "/api/pv-last":  # the preview window asks: anything newer than `since`?
                with PV_LOCK:
                    PV_LAST["seen"] = time.time()
                    out = {"seq": PV_LAST["seq"], "key": PV_LAST["key"], "rel": PV_LAST["rel"],
                           "bin": PV_LAST.get("bin"), "nav": bool(PV_LAST.get("nav")),
                           "sheet": {"seq": PV_SHEET["seq"], "name": PV_SHEET["name"],
                                     "live": PV_SHEET["text"] is not None}}
                    if PV_SHEET["href"]:
                        out["sheet"]["href"] = PV_SHEET["href"]
                    sheets = list(PV_LAST["sheets"])
                    if PV_LAST["seq"] > int(q.get("since") or 0):
                        out.update(body=PV_LAST["body"], unfilled=PV_LAST["unfilled"])
                out["disk"] = pv_stamps(sheets)  # VIZLIVE2: outside the lock (a few stat calls)
                return self._json(200, out)
            if u.path == "/api/push/link":  # is this bin linked? (site + account only, never the key)
                return self._json(200, push.public_link(bin_root(q["bin"])))
            if u.path == "/api/pv-img":
                f = inside(bin_root(q["bin"]), q["rel"])
                if f.suffix.lower() not in pv.IMAGE_EXT or not f.is_file():
                    raise ValueError("not a picture")
                self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
                return
            return self._json(404, {"error": "no"})
        except (KeyError, IndexError, ValueError) as e:
            return self._json(400, {"error": str(e)})
        except OSError as e:
            return self._json(404, {"error": str(e)})
        except Exception as e:
            return self._json(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_TEXT:
                return self._json(413, {"error": "too big"})
            d = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            if u.path == "/api/bins/add":
                return self._json(200, add_bin(str(d.get("root") or ""), str(d.get("name") or "")))
            if u.path == "/api/bins/remove":
                return self._json(200, remove_bin(str(d.get("root") or "")))
            if u.path == "/api/pick-folder":
                with PICK_LOCK:
                    return self._json(200, {"ok": True, "path": pick_folder_native()})
            if u.path == "/api/page":
                f = page_file(inside(bin_root(str(d["bin"])), d["rel"]))
                return self._json(200, guarded_write(f, d.get("sha", ""), join_page(str(d["headers"]), str(d["markdown"]))))
            if u.path == "/api/sheet":
                f = sheet_path(d["name"])
                return self._json(200, guarded_write(f, d.get("sha", ""), str(d["text"]).replace("\r\n", "\n")))
            if u.path == "/api/site-sheet":
                f = site_sheet(bin_root(str(d["bin"])), str(d["rel"]))
                return self._json(200, guarded_write(f, d.get("sha", ""), keep_eol(f, str(d["text"]).replace("\r\n", "\n"))))
            if u.path == "/api/sheet/new":  # picker "+ new sheet": styles/<name>.css, never overwrites
                name = str(d.get("name") or "").strip()
                if name.lower().endswith(".css"):
                    name = name[:-4]
                if not pv.ENV_NAME.fullmatch(name) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
                    return self._json(400, {"error": "use letters, digits, - or _ (starting with a letter or digit)"})
                sd = styles_dir()
                if sheet_path(name + ".css").exists():
                    return self._json(409, {"error": name + ".css already exists"})
                if pv.mint_sheet(sd, name) is None:
                    return self._json(409, {"error": "could not make " + name + ".css"})
                return self._json(200, {"ok": True, "name": name + ".css"})
            if u.path in ("/api/fs/new", "/api/fs/mkdir"):
                return self._json(200, fs_new(bin_root(str(d["bin"])), str(d.get("dir") or ""), str(d.get("name") or ""),
                                              u.path.endswith("mkdir"), str(d.get("ext") or "")))
            if u.path == "/api/fs/rename":
                return self._json(200, fs_rename(bin_root(str(d["bin"])), str(d["rel"]), str(d.get("name") or "")))
            if u.path == "/api/fs/trash":
                return self._json(200, fs_trash(bin_root(str(d["bin"])), str(d["rel"])))
            if u.path == "/api/pv-sheet":  # css face edits: unsaved text (or null = as kept) for the preview
                href = ""
                if d.get("bin") is not None:  # a bin sheet (.viz / .css): the preview swaps /site/<bin>/<rel>
                    f = site_sheet(bin_root(str(d["bin"])), str(d.get("rel") or ""))
                    name, href = f.name, "/site/" + str(int(d["bin"])) + "/" + quote(str(d["rel"]))
                else:
                    name = sheet_path(str(d.get("name") or "")).name
                text = d.get("text")
                with PV_LOCK:
                    PV_SHEET.update(seq=PV_SHEET["seq"] + 1, name=name, href=href,
                                    text=None if text is None else str(text).replace("\r\n", "\n"))
                    return self._json(200, {"ok": True, "seq": PV_SHEET["seq"]})
            if u.path.startswith("/api/push/"):
                return self._push(u.path, d)
            if u.path == "/api/pv-go":  # preview window: open a wiki / <link:> target in the same bin
                bin_index = int(d["bin"])
                root = bin_root(str(bin_index))
                target = str(d.get("target") or d.get("rel") or "")
                from_rel = str(d.get("from") or "")
                from_page = None
                if from_rel:
                    try:
                        from_page = page_file(inside(root, from_rel))
                    except (ValueError, OSError):
                        try:
                            from_page = inside(root, from_rel)
                        except (ValueError, OSError):
                            from_page = None
                hit = pv.resolve_wiki(root, from_page, target)
                if hit is None:
                    return self._json(404, {"error": "no page called " + target})
                rel = hit.relative_to(root.resolve()).as_posix()
                text, _h = read_text(hit)
                headers, md = split_page(text)
                return self._json(200, paint_preview(bin_index, rel, headers, md, nav=True))
            if u.path == "/api/preview":
                return self._json(200, paint_preview(int(d["bin"]), str(d["rel"]),
                                                     str(d.get("headers") or ""), str(d.get("markdown") or ""),
                                                     nav=False))
            return self._json(404, {"error": "no"})
        except Exception as e:
            return self._json(400, {"error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    print(f"mira.ide  http://{HOST}:{PORT}/", flush=True)
    if LAN_ON:
        print(f"  LAN on (prod/lan.local): bound {BIND}:{PORT}, passphrase gate for other devices", flush=True)
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()
