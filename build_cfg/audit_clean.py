r"""Stranger-readiness audit for a Mira.IDE build. Run with the build venv (it needs PyInstaller's archive reader):
    build_cfg\.venv\Scripts\python build_cfg\audit_clean.py <build output dir>\dist\Mira.IDE [more dirs or .zip files]

The maker strings to look for come from MIRA_AUDIT_NEEDLES (comma-separated); the real-key shape and the
banned file names are always checked.

Looks for the maker's strings in every byte that ships: raw files (ASCII + UTF-16), every zip member, every entry inside
the exe's PyInstaller archive, and every compiled module inside it (co_filename, names, string constants), which a plain
grep cannot see because they are compressed. Also checks that no bins.yaml / mypi.yaml / lan.local / key store ships.
Exit 0 = nothing found."""
from __future__ import annotations

import marshal
import os
import re
import sys
import types
import zipfile
from pathlib import Path

NEEDLES = [n.strip() for n in os.environ.get("MIRA_AUDIT_NEEDLES", "bip_").split(",") if n.strip()]
KEY_SHAPE = re.compile(rb"bip_[0-9a-f]{12}_[A-Za-z0-9_-]{43}")  # what a real push key looks like
BANNED_NAMES = {"bins.yaml", "mypi.yaml", "lan.local", "links.yaml", "favorites.json"}
hits: list[tuple[str, str, str]] = []
scanned = 0


ALLOWED = [  # push.py's key-format constants: the "bip_" prefix as code, not a key
    ("PYZ:push!code", re.compile(r"push key \(bip_\.\.\.\)")),
    ("PYZ:push!code", re.compile(r"\^bip_\[0-9a-f\]\{12\}_\[A-Za-z0-9_-\]\{43\}\$")),
]
notes: list[tuple[str, str, str]] = []
allowed: list[tuple[str, str, str]] = []


def scan_bytes(where: str, data: bytes) -> None:
    global scanned
    scanned += 1
    for n in NEEDLES:
        for enc, pat in (("ascii", n.encode()), ("utf16", n.encode("utf-16le"))):
            for m in re.finditer(re.escape(pat), data, re.I):
                s = max(0, m.start() - 30)
                ctx = data[s:m.end() + 40].replace(b"\x00", b"").decode("latin-1", "replace").replace("\n", " ")[:90]
                row = (where, n, ctx)
                if data[m.start():m.end()] != pat:
                    notes.append(row)  # same letters, different case (e.g. the CSS colour name "aliceblue")
                elif any(w in where and rx.search(ctx) for w, rx in ALLOWED):
                    allowed.append(row)
                else:
                    hits.append(row)
                break
    for m in KEY_SHAPE.finditer(data):
        hits.append((where, "REAL-KEY-SHAPE", m.group(0)[:20].decode() + "..."))


def walk_code(where: str, co: types.CodeType) -> None:
    strs = [co.co_filename, co.co_name, *co.co_names, *co.co_varnames]
    for c in co.co_consts:
        if isinstance(c, str):
            strs.append(c)
        elif isinstance(c, bytes):
            scan_bytes(where + "!const", c)
        elif isinstance(c, types.CodeType):
            walk_code(where, c)
    scan_bytes(where + "!code", "\n".join(strs).encode("utf-8", "replace"))


def scan_exe_archive(exe: Path) -> int:
    from PyInstaller.archive.readers import CArchiveReader
    ar = CArchiveReader(str(exe))
    n = 0
    for name, ent in ar.toc.items():
        typ = ent[-1]
        try:
            if typ == "z":  # the PYZ of compiled modules
                pyz = ar.open_embedded_archive(name)
                for mod in pyz.toc:
                    co = pyz.extract(mod)
                    if co is not None:  # None = an empty namespace package (setuptools._vendor.jaraco ...): no code, nothing to hold a string
                        walk_code(f"{exe.name}!PYZ:{mod}", co)
                    n += 1
                continue
            data = ar.extract(name)
        except Exception as e:  # keep going, but say so
            hits.append((f"{exe.name}!{name}", "UNREADABLE", f"{type(e).__name__}: {e}"))
            continue
        if isinstance(data, (bytes, bytearray)):
            scan_bytes(f"{exe.name}!{name}", bytes(data))
            if typ in ("s", "m", "M") and len(data) > 16:
                with __import__("contextlib").suppress(Exception):
                    walk_code(f"{exe.name}!{name}", marshal.loads(bytes(data)[16:] if typ != "s" else bytes(data)))
        n += 1
    return n


def main(paths: list[str]) -> int:
    inner = 0
    banned: list[str] = []
    files = 0
    for p in map(Path, paths):
        if p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for i in z.infolist():
                    if i.is_dir():
                        continue
                    files += 1
                    if Path(i.filename).name.lower() in BANNED_NAMES:
                        banned.append(f"{p.name}:{i.filename}")
                    scan_bytes(f"{p.name}:{i.filename}", z.read(i))
                    scan_bytes(f"{p.name}:{i.filename}!name", i.filename.encode())
            continue
        for f in sorted(x for x in p.rglob("*") if x.is_file()):
            files += 1
            rel = str(f.relative_to(p))
            if f.name.lower() in BANNED_NAMES:
                banned.append(rel)
            scan_bytes(rel, f.read_bytes())
            scan_bytes(rel + "!name", rel.encode())
            if f.suffix.lower() == ".exe":
                inner += scan_exe_archive(f)
    print(f"scanned: {files} files, {inner} archive entries/modules inside the exe, {scanned} byte-blobs")
    print("needles :", ", ".join(NEEDLES), "(ASCII + UTF-16, case-insensitive) + real-key shape")
    print("banned files shipped:", banned or "none")
    print("exact-case hits:", len(hits), "| allowed key-format constants:", len(allowed), "| case-only notes:", len(notes))
    for where, n, ctx in allowed:
        print(f"ALLOWED [{n}] {where}: {ctx}")
    for where, n, ctx in notes:
        print(f"NOTE [{n}] {where}: {ctx}")
    for where, n, ctx in hits:
        print(f"HIT [{n}] {where}: {ctx}")
    return 1 if (hits or banned) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))