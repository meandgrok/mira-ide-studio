"""mira.ide -> be.imported push (MIRAPUSH 20261113).

A bin can be linked to a be.imported site with a push key (made on the site's account page). Push sends the bin's
site files to that account's drafts and, unless "as drafts", publishes them, so the site ships the way the preview
showed it. Read only on the bin: nothing in a bin is ever written, moved or locked by a push.

Where things live (never in a bin, never in bins.yaml):
  %LOCALAPPDATA%\\mira.ide\\push\\links.yaml        one row per linked bin: root, site, user, key
                                                  (the key DPAPI-sealed to this Windows user; never logged, never
                                                  sent to the browser)
  %LOCALAPPDATA%\\mira.ide\\push\\state-<id>.yaml   per bin: path -> sha256 of what was last pushed (the base for
                                                  conflict checks)
MIDE_PUSH_DIR overrides the folder (the tests use a temp one).

What goes (the be.imported names; anything else is listed as skipped with the reason):
  pages      X.sky / X.md at the top, folder/X.sky|md one level down (lowercase a-z 0-9 - _)
  shells     _shell.sky (top, or folder/_shell.sky)
  sheets     X.viz at the top, folder/style.viz; a .css sheet goes as the .viz of the same name (be.imported's rule)
  rosedocs   X.rosedoc/file.md + rosedoc.yaml (what the site's viewer and MED read)
  pictures   images/<name> or ~files/<name> at the top of the bin (png/jpg/gif/webp, 2 MB) -> the site's ~files;
             <img: name.png>, <img: images/name.png> and url(images/name.png) in style.viz read the same there
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

LOCK = threading.Lock()
TEXT_EXT = (".sky", ".md", ".viz", ".css")
IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp")
PAGE_RE = re.compile(r"^(?:_shell\.sky|_header\.sky|_neighborhood\.sky|_platform-bar\.viz|_auth\.viz|[a-z0-9][a-z0-9_-]{0,40}\.(?:sky|md|viz))$")
FOLDER_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
SUB_RE = re.compile(r"^(?:[a-z0-9][a-z0-9_-]{0,40}\.(?:sky|md)|_shell\.sky|style\.viz)$")
ROSE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}\.rosedoc$")
UPLOAD_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}\.(?:png|jpe?g|gif|webp)$")
PIC_DIRS = ("images", "~files")
ROSE_PARTS = ("file.md", "rosedoc.yaml")
KEY_RE = re.compile(r"^bip_[0-9a-f]{12}_[A-Za-z0-9_-]{43}$")
TIMEOUT = 60
BATCH_BYTES = 7 * 1024 * 1024   # base64 bytes per push request (the site takes 12 MB)
BATCH_ITEMS = 150


def push_dir() -> Path:
    d = os.environ.get("MIDE_PUSH_DIR")
    if d:
        return Path(d)
    app_data = os.environ.get("ROSEWOOD_APP_DATA_DIR", "").strip()
    if app_data:
        return Path(app_data) / "mira.ide" / "push"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "mira.ide" / "push"


# ---------- the key, sealed to this Windows user (DPAPI); elsewhere (tests) base64 only ----------
def _dpapi(data: bytes, seal: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if seal else ctypes.windll.crypt32.CryptUnprotectData
    entropy = b"mira.ide push"
    ebuf = ctypes.create_string_buffer(entropy, len(entropy))
    ent = BLOB(len(entropy), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    if not fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out)):  # 0x1 = UI_FORBIDDEN
        raise OSError("the key store could not be opened for this Windows user")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def seal(key: str) -> str:
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(key.encode("ascii"), True)).decode("ascii")
    return "plain:" + base64.b64encode(key.encode("ascii")).decode("ascii")


def unseal(s: str) -> str:
    kind, _, b = (s or "").partition(":")
    raw = base64.b64decode(b)
    if kind == "dpapi":
        return _dpapi(raw, False).decode("ascii")
    if kind == "plain":
        return raw.decode("ascii")
    raise ValueError("no key")


# ---------- tiny files (no BOM, LF, temp + swap) ----------
def _write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text.encode("utf-8"))
        os.replace(tmp, p)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _q(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def _unq(v: str) -> str:
    v = v.strip()
    return v[1:-1].replace("''", "'") if len(v) >= 2 and v[0] == v[-1] == "'" else v


def root_id(root: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(Path(root).resolve())).encode("utf-8")).hexdigest()[:16]


def read_links() -> list[dict]:
    rows: list[dict] = []
    with contextlib.suppress(OSError):
        for line in (push_dir() / "links.yaml").read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s.startswith("- "):
                rows.append({})
                s = s[2:]
            if rows and ":" in s and not s.startswith("#"):
                k, v = s.split(":", 1)
                rows[-1][k.strip()] = _unq(v)
    return [r for r in rows if r.get("root") and r.get("site") and r.get("key")]


def write_links(rows: list[dict]) -> None:
    out = ["# mira.ide push links (MIRAPUSH): bin root -> be.imported site + account. The key is sealed to this",
           "# Windows user; it is never shown, logged or put in a bin.", "links:" + ("" if rows else " []")]
    for r in rows:
        out += ["  - root: " + _q(r["root"]), "    site: " + _q(r["site"]), "    user: " + _q(r.get("user", "")),
                "    key: " + _q(r["key"])]
    _write(push_dir() / "links.yaml", "\n".join(out) + "\n")


def link_of(root: Path) -> dict | None:
    rid = root_id(root)
    return next((r for r in read_links() if root_id(Path(r["root"])) == rid), None)


def public_link(root: Path) -> dict:
    r = link_of(root)
    return {"linked": False} if not r else {"linked": True, "site": r["site"], "user": r.get("user", "")}


def read_state(root: Path) -> dict:
    out = {}
    with contextlib.suppress(OSError):
        for line in (push_dir() / f"state-{root_id(root)}.yaml").read_text(encoding="utf-8").splitlines():
            k, sep, v = line.rpartition(": ")
            if sep and not line.startswith("#") and re.fullmatch(r"[0-9a-f]{64}", v.strip()):
                out[_unq(k)] = v.strip()
    return out


def write_state(root: Path, st: dict, site: str) -> None:
    _write(push_dir() / f"state-{root_id(root)}.yaml",
           f"# mira.ide push state: what was last pushed from {root} to {site} (path: sha256)\n"
           + "".join(f"{_q(k)}: {v}\n" for k, v in sorted(st.items())))


# ---------- the site ----------
def clean_site(raw: str) -> str:
    """scheme://host[:port]. https anywhere; plain http only to this computer or the home network."""
    s = (raw or "").strip().rstrip("/")
    if "://" not in s:
        s = "https://" + s
    u = urlsplit(s)
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or not host or u.username or u.password or u.query or u.fragment or u.path not in ("", "/"):
        raise ValueError("type the site's address, like https://be.imported.to")
    if u.scheme == "http":
        lan = (host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local") or host.startswith(("10.", "192.168."))
               or re.match(r"^172\.(1[6-9]|2\d|3[01])\.", host))
        if not lan:
            raise ValueError("use https:// (a push key must not travel over plain http on the internet)")
    return f"{u.scheme}://{u.netloc.lower()}"


class SiteError(Exception):
    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code = code


def call(site: str, key: str, what: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(site + "/api/push/v1/" + what, data=data,
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                          "User-Agent": "mira.ide-push/1", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error") or f"HTTP {e.code}"
        except ValueError:
            msg = f"HTTP {e.code}" + (": this site has no push API yet" if e.code == 404 else "")
        raise SiteError(e.code, msg) from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SiteError(0, f"could not reach {site}: {getattr(e, 'reason', e)}") from None


def link(root: Path, site: str, key: str) -> dict:
    site = clean_site(site)
    key = (key or "").strip()
    if not KEY_RE.fullmatch(key):
        raise ValueError("that doesn't look like a push key (bip_...): copy it from your be.imported account page")
    who = call(site, key, "whoami")
    with LOCK:
        rows = [r for r in read_links() if root_id(Path(r["root"])) != root_id(root)]
        rows.append({"root": str(Path(root).resolve()), "site": site, "user": who.get("user", ""), "key": seal(key)})
        write_links(rows)
    return {"ok": True, "linked": True, "site": site, "user": who.get("user", ""), "site_url": site + who.get("site_url", "/"),
            "can_publish": bool(who.get("can_publish")), "why": who.get("why", "")}


def unlink(root: Path) -> dict:
    with LOCK:
        rows = read_links()
        keep = [r for r in rows if root_id(Path(r["root"])) != root_id(root)]
        write_links(keep)
    with contextlib.suppress(OSError):
        (push_dir() / f"state-{root_id(root)}.yaml").unlink()
    return {"ok": True, "linked": False, "was": len(rows) != len(keep)}


# ---------- the bin, as the site will name it ----------
def wire(p: Path) -> bytes:
    """What goes over the wire: the bytes, without a UTF-8 BOM on text (be.imported keeps none)."""
    b = p.read_bytes()
    return b[3:] if p.suffix.lower() in TEXT_EXT and b.startswith(b"\xef\xbb\xbf") else b


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def local_files(root: Path) -> tuple[dict, list]:
    """({remote path: local Path}, [skipped {rel, why}]). Read only."""
    root = Path(root).resolve()
    files: dict = {}
    skipped: list = []
    for p in sorted(root.rglob("*")):
        rp = p.relative_to(root)
        parts = rp.parts
        if any(x.startswith(".") or x == "__pycache__" or x.lower().endswith(".dxe") for x in parts):
            continue
        if not p.is_file() or p.is_symlink():
            continue
        rel, name, suf = rp.as_posix(), p.name, p.suffix.lower()

        def skip(why):
            skipped.append({"rel": rel, "why": why})
        rose = next((i for i, x in enumerate(parts[:-1]) if x.lower().endswith(".rosedoc")), None)
        if rose is not None:
            if name not in ROSE_PARTS or rose != len(parts) - 2:
                continue  # meta.yaml, cover pictures, cabinet notes: they stay home (the site's viewer doesn't read them)
            doc = parts[rose]
            if not ROSE_RE.fullmatch(doc) or rose > 1 or (rose == 1 and not FOLDER_RE.fullmatch(parts[0])):
                skip("rosedoc names: lowercase a-z 0-9 - _, at the top or one folder down")
                continue
            files[rel] = p
            continue
        if len(parts) == 2 and parts[0] in PIC_DIRS:
            if suf == ".svg":
                skip("be.imported doesn't take .svg pictures (they can carry script): use .png or .webp")
            elif suf not in IMG_EXT:
                skip("only pictures go from " + parts[0] + "/ (png, jpg, gif, webp)")
            elif not UPLOAD_RE.fullmatch(name):
                skip("picture names: lowercase a-z 0-9 - _ (40 at most), like my-cat.png")
            elif p.stat().st_size > 2 * 1024 * 1024:
                skip("pictures: 2 MB each at most")
            else:
                dest = "~files/" + name
                if dest in files:
                    skip(f"{name} is in both images/ and ~files/: keep one")
                else:
                    files[dest] = p
            continue
        if suf in IMG_EXT or suf == ".svg":
            skip("pictures go in the bin's images/ folder to be pushed")
            continue
        if suf == ".txt":
            skip("be.imported has no .txt pages (make it .sky or .md)")
            continue
        if suf not in TEXT_EXT:
            skip("not a site file")
            continue
        dest = rel
        if suf == ".css":
            dest = rel[:-4] + ".viz"
            if (p.with_suffix(".viz")).is_file():
                skip(f"{p.with_suffix('.viz').name} is there too: only the .viz goes")
                continue
        top, _, sub = dest.partition("/")
        ok = (PAGE_RE.fullmatch(dest) if not sub else ("/" not in sub and FOLDER_RE.fullmatch(top) and SUB_RE.fullmatch(sub)))
        if not ok:
            skip("be.imported names: lowercase a-z 0-9 - _, one folder level; in a folder only pages, _shell.sky and style.viz")
            continue
        if p.stat().st_size > 1_000_000:
            skip("1 MB per page or sheet at most")
            continue
        files[dest] = p
    return files, skipped


def pub_key(path: str) -> str:
    """The site's publish name for a pushed path: a rosedoc part means its rosedoc."""
    return re.sub(r"\.rosedoc/(?:file\.md|rosedoc\.yaml)$", ".rosedoc", path)


def _text(b: bytes) -> str:
    return b.decode("utf-8", errors="replace")


def plan(root: Path, deletes: bool = False) -> dict:
    """Preflight: what a push would do, from a fresh look at the site. Nothing is sent but two reads."""
    lk = link_of(root)
    if not lk:
        raise ValueError("this bin isn't linked to be.imported yet")
    key = unseal(lk["key"])
    man = call(lk["site"], key, "manifest")
    remote, pubs = man.get("files") or {}, man.get("pub") or {}
    starter = set(man.get("starter") or [])  # drafts still exactly the site's signup seed (be.imported says so)
    st = read_state(root)
    files, skipped = local_files(root)
    rows = []
    for path, p in sorted(files.items()):
        b = wire(p)
        mine, theirs, base = sha(b), remote.get(path, ""), st.get(path, "")
        row = {"path": path, "rel": p.relative_to(Path(root).resolve()).as_posix(), "size": len(b), "pub": pubs.get(pub_key(path), "")}
        if mine == theirs:
            row["state"] = "same"
        elif theirs == base or (not theirs and not base):
            row["state"] = "new" if not theirs else "changed"
        elif theirs and not base and path in starter:
            row["state"] = "starter"  # the site's own untouched starter page: yours replaces it, no prompt
            row["why"] = "the site's untouched starter page"
        else:
            row["state"] = "conflict"
            row["why"] = ("deleted on the site since your last push" if not theirs else
                          "the site has its own copy (never pushed from here)" if not base else "changed on the site since your last push")
        rows.append(row)
    dels = []
    if deletes:
        for path in sorted(set(st) - set(files)):
            if path in remote and remote[path] == st[path] and not path.endswith(ROSE_PARTS):
                dels.append({"path": path, "pub": pubs.get(path, "")})
    return {"ok": True, "site": lk["site"], "user": man.get("user", ""), "site_url": lk["site"] + man.get("site_url", "/"),
            "can_publish": bool(man.get("can_publish")), "files": rows, "deletes": dels, "skipped": skipped,
            "limits": man.get("limits") or {}}


def conflict_view(root: Path, path: str) -> dict:
    """Both sides of one conflict, for the side-by-side view (text only; pictures show sizes)."""
    lk = link_of(root)
    files, _ = local_files(root)
    p = files.get(path)
    if not lk or p is None:
        raise ValueError("no such file in this bin")
    mine = wire(p)
    out = {"path": path, "rel": p.relative_to(Path(root).resolve()).as_posix(), "mine": {"size": len(mine)}}
    if not path.startswith("~files/"):
        out["mine"]["text"] = _text(mine)
    from urllib.parse import quote
    out["site"] = call(lk["site"], unseal(lk["key"]), "file?path=" + quote(path, safe=""))
    return out


def run(root: Path, paths: list, force: list, deletes: list, publish: bool) -> dict:
    """Push the ticked files (paths), with force for the conflicts the user chose 'use mine' for, and the ticked
    deletions; then publish (unless as drafts). Every result is from the site; the state keeps what the site holds."""
    lk = link_of(root)
    if not lk:
        raise ValueError("this bin isn't linked to be.imported yet")
    key, site = unseal(lk["key"]), lk["site"]
    man = call(site, key, "manifest")
    remote, pubs = man.get("files") or {}, man.get("pub") or {}
    st = read_state(root)
    files, _ = local_files(root)
    want, forced = [x for x in paths if x in files], set(force or [])
    items = []
    for path in want:
        b = wire(files[path])
        items.append({"path": path, "base": st.get(path, ""), "data": base64.b64encode(b).decode("ascii"),
                      **({"force": True} if path in forced else {})})
    # batches under the site's body limit; a rosedoc's two parts stay together
    batches, cur, size = [], [], 0
    for it in items:
        n = len(it["data"]) + 200
        if cur and (size + n > BATCH_BYTES or len(cur) >= BATCH_ITEMS) and not (".rosedoc/" in it["path"] and cur[-1]["path"].rsplit("/", 1)[0] == it["path"].rsplit("/", 1)[0]):
            batches.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += n
    if cur:
        batches.append(cur)
    dels = [{"path": d, "base": st.get(d, "")} for d in deletes or [] if d in st and d not in files]
    res = {"ok": True, "written": [], "unchanged": [], "conflicts": [], "refused": [], "deleted": []}
    for i, batch in enumerate(batches or [[]]):
        body = {"files": batch}
        if i == len(batches or [[]]) - 1 and dels:
            body["delete"] = dels
        if not batch and not dels:
            break
        r = call(site, key, "push", body)
        for k in res:
            if k != "ok":
                res[k] += r.get(k, [])
    for x in res["written"] + res["unchanged"]:
        if x.get("sha"):
            st[x["path"]] = x["sha"]
    for x in res["deleted"]:
        st.pop(x["path"], None)
    for c in res["conflicts"]:
        p = files.get(c["path"])
        if p is not None and not c["path"].startswith("~files/"):
            c["mine"] = {"text": _text(wire(p))}
        elif p is not None:
            c["mine"] = {"size": len(wire(p))}
    write_state(root, st, site)
    res["published"], res["unpublished"], res["publish_skipped"] = [], [], []
    if publish:
        # what was written, plus what the site already holds as it is here but is not live yet (so the site ends
        # up looking like the preview); pictures go live with any publish
        ok_paths = {x["path"] for x in res["written"]}
        ok_paths |= {x["path"] for x in res["unchanged"] if pubs.get(pub_key(x["path"])) in ("changed", "never")}
        if not ok_paths and any(x["path"].startswith("~files/") for x in res["unchanged"]):
            ok_paths |= {x["path"] for x in res["unchanged"] if x["path"].startswith("~files/")}
        gone = [x["path"] for x in res["deleted"] if pubs.get(x["path"]) in ("live", "changed")]
        if ok_paths or gone:
            try:
                p = call(site, key, "publish", {"paths": sorted(ok_paths), "unpublish": gone})
                res["published"], res["unpublished"], res["publish_skipped"] = p.get("published", []), p.get("unpublished", []), p.get("skipped", [])
            except SiteError as e:
                res["publish_error"] = str(e)
    res["site_url"] = site + man.get("site_url", "/")
    res["as_draft"] = not publish
    return res
