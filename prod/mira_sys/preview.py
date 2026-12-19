"""mira.ide preview -> the shared Sky module (SKYSHARED 20261113).

The painter (md_lite, Sky, shells, coats, render) lives in the shared Sky module, sky.py.
This file only finds that module and stands in for it: `import preview as pv` gets the shared
module itself, so pv.render, pv.IMAGE_EXT, pv.ENV_NAME and pv.mint_sheet are the shared ones.

Where the Sky module is looked for, first match wins:
  1. MYPI_ROOT (the Surface passes it to every rom): MYPI_ROOT/libs/sky
  2. mypi.yaml root: (optional), absolute or relative to this folder: root/libs/sky
  3. a parent .mypi/ folder above this repo (when it sits in rom-deck-surface/roms/ or a wider tree)
  4. the bundled copy: prod/mira_sys/vendor/sky (a standalone clone)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _expand(raw: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(raw)))


def yaml_value(key: str) -> str:
    try:
        lines = (HERE / "mypi.yaml").read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ""
    for line in lines:
        t = line.split("#", 1)[0].strip()
        if t.startswith(key + ":"):
            return t.split(":", 1)[1].strip().strip("'\"")
    return ""


def parent_mypi_roots() -> list[Path]:
    """Every .mypi folder in a parent of this repo, nearest first."""
    found = []
    for p in HERE.parents:
        cand = p / ".mypi"
        if cand.is_dir():
            found.append(cand)
    return found


def mypi_candidates() -> list[Path]:
    """Shared .mypi folders to try, in priority order (env, mypi.yaml root:, parent .mypi)."""
    out: list[Path] = []
    env = os.environ.get("MYPI_ROOT", "").strip()
    if env:
        out.append(_expand(env).resolve())
    raw = yaml_value("root")
    if raw:
        p = _expand(raw)
        out.append((p if p.is_absolute() else (HERE / p)).resolve())
    out.extend(parent_mypi_roots())
    return out


def sky_lib() -> Path:
    for root in mypi_candidates():
        lib = root / "libs" / "sky"
        if (lib / "sky.py").is_file():
            return lib
    return HERE / "vendor" / "sky"


_LIB = sky_lib()
if not (_LIB / "sky.py").is_file():
    raise RuntimeError(f"mira.ide: the shared Sky module is missing: {_LIB / 'sky.py'}")
if str(_LIB) not in sys.path:
    sys.path.insert(0, str(_LIB))
import sky as _sky  # noqa: E402

# preview.py stands in for sky, so its lookup helpers ride along on the shared module
_sky.mypi_candidates = mypi_candidates
_sky.parent_mypi_roots = parent_mypi_roots

_sky.MISSING_MARKS = True  # QUIRKFIX 20261114: the editor preview marks a <field:> with no value ("data missing")

sys.modules[__name__] = _sky
