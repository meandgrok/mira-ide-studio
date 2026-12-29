#!/usr/bin/env python3
"""mide.py — Command-line driver for miraIDE (mira.ide).

Drives miraIDE bins, pages (.sky, .md, .rosedoc, .txt), and stylesheets (.css, .viz)
using miraIDE's own path-confined storage and preview functions.
All file writes stay strictly inside the target bin or shared styles drawer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SYS_DIR = HERE / "prod" / "mira_sys"
if str(SYS_DIR) not in sys.path:
    sys.path.insert(0, str(SYS_DIR))

import server as srv  # noqa: E402

ROM_VERSION = "0.1.0"


def _emit(data: Any, as_json: bool, plain: str = "") -> int:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(plain if plain else json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def _fail(msg: str, as_json: bool, code: int = 1, hint: str = "") -> int:
    payload: dict[str, Any] = {"ok": False, "error": msg}
    if hint:
        payload["hint"] = hint
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"error: {msg}", file=sys.stderr)
        if hint:
            print(f"hint: {hint}", file=sys.stderr)
    return code


def _resolve_bin(ref: str) -> tuple[int, dict[str, str], Path]:
    rows = srv.bins()
    if not rows:
        raise ValueError("No host bins configured. Add one in miraIDE or with 'mide add-bin <path> --owner-asked'.")
    if ref.isdigit():
        idx = int(ref)
        if 0 <= idx < len(rows):
            return idx, rows[idx], Path(rows[idx]["root"]).resolve()
        raise ValueError(f"No bin at index {idx}. Run 'mide bins' to see valid indices (0..{len(rows)-1}).")
    matches = [(i, r) for i, r in enumerate(rows) if r["name"].lower() == ref.lower()]
    if len(matches) == 1:
        i, r = matches[0]
        return i, r, Path(r["root"]).resolve()
    if len(matches) > 1:
        raise ValueError(f"Ambiguous bin name {ref!r}; use its numeric index from 'mide bins'.")
    raise ValueError(f"No bin named {ref!r}. Run 'mide bins' to list available bins.")


def _read_arg_text(inline: str | None, file_path: str | None) -> str | None:
    if inline is not None:
        return inline
    if file_path is not None:
        return Path(file_path).read_text(encoding="utf-8")
    return None


def _tree_walk(root: Path, rel: str, max_depth: int, depth: int = 0) -> list[dict[str, Any]]:
    if depth >= max_depth:
        return []
    out: list[dict[str, Any]] = []
    for it in srv.list_dir(root, rel):
        entry: dict[str, Any] = {"name": it["name"], "rel": it["rel"], "kind": it["kind"], "depth": depth}
        out.append(entry)
        if it["kind"] == "dir" and depth + 1 < max_depth:
            out.extend(_tree_walk(root, it["rel"], max_depth, depth + 1))
    return out


def cmd_status(args: argparse.Namespace) -> int:
    rows = srv.bins()
    sdir = srv.styles_dir()
    sheets = sorted(p.name for p in sdir.glob("*.css")) if sdir.is_dir() else []
    data = {
        "ok": True,
        "sku": srv.SKU,
        "title": "miraIDE",
        "version": ROM_VERSION,
        "bins_file": str(srv.BINS_YAML),
        "styles_dir": str(sdir),
        "bin_count": len(rows),
        "sheet_count": len(sheets),
    }
    plain = (
        f"miraIDE ({srv.SKU}) v{ROM_VERSION}\n"
        f"bins: {len(rows)} ({srv.BINS_YAML})\n"
        f"styles: {len(sheets)} sheets ({sdir})"
    )
    return _emit(data, args.json, plain)


def cmd_bins(args: argparse.Namespace) -> int:
    rows = srv.bins()
    items = [{"index": i, "name": r["name"], "root": r["root"]} for i, r in enumerate(rows)]
    plain = "\n".join(f"[{x['index']}] {x['name']}  {x['root']}" for x in items) or "(no host bins configured)"
    return _emit({"ok": True, "bins": items}, args.json, plain)


def cmd_ls(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    items = srv.list_dir(root, args.rel or "")
    plain = "\n".join(f"{it['kind']:7s}  {it['rel']}" for it in items) or "(empty folder)"
    return _emit({"ok": True, "bin": idx, "name": row["name"], "rel": args.rel or "", "items": items}, args.json, plain)


def cmd_tree(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    if args.depth < 0:
        return _fail("--depth must be 0 or greater.", args.json, code=2)
    items = _tree_walk(root, args.rel or "", args.depth)
    plain = "\n".join(f"{'  ' * it['depth']}{it['name']}{'/' if it['kind'] == 'dir' else ''} ({it['kind']})" for it in items) or "(empty)"
    return _emit({"ok": True, "bin": idx, "name": row["name"], "items": items}, args.json, plain)


def cmd_find(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    items = srv.search_bin(root, args.query)
    plain = "\n".join(f"{it['kind']:7s}  {it['rel']}" for it in items) or f"(no files matching {args.query!r})"
    return _emit({"ok": True, "bin": idx, "name": row["name"], "query": args.query, "items": items}, args.json, plain)


def cmd_read_page(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    f = srv.page_file(srv.inside(root, args.rel))
    text, h = srv.read_text(f)
    headers, md = srv.split_page(text)
    cab = str(f.parent) if f.parent.suffix.lower() == ".rosedoc" else (str(f) if f.suffix.lower() == ".md" else "")
    data = {
        "ok": True, "bin": idx, "name": row["name"], "rel": args.rel,
        "file": str(f), "cabinet_path": cab, "sha": h, "headers": headers, "markdown": md,
    }
    plain = f"# {row['name']} / {args.rel} (sha: {h[:12]})\n---\n{headers}\n---\n{md}"
    return _emit(data, args.json, plain)


def cmd_write_page(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    f = srv.page_file(srv.inside(root, args.rel))
    cur_text, cur_sha = srv.read_text(f)
    cur_h, cur_m = srv.split_page(cur_text)
    new_h = _read_arg_text(args.headers, args.headers_file)
    new_m = _read_arg_text(args.markdown, args.markdown_file)
    if new_h is None and new_m is None:
        return _fail("Provide --headers/--headers-file and/or --markdown/--markdown-file.", args.json, code=2)
    if args.force and args.sha is not None:
        return _fail("Pass either --sha or --force, not both.", args.json, code=2)
    if not args.force and not args.sha:
        return _fail(f"{args.rel} was not changed: write-page needs --sha to overwrite an existing page.", args.json, code=1,
                     hint="Run 'mide read-page' with --json and pass its sha with --sha, or pass --force only to deliberately overwrite the page.")
    want_sha = cur_sha if args.force else args.sha
    joined = srv.join_page(cur_h if new_h is None else new_h, cur_m if new_m is None else new_m)
    res = srv.guarded_write(f, want_sha, joined)
    if res.get("_code") == 409:
        return _fail("File changed on disk since your last read (sha mismatch).", args.json, code=1,
                     hint="Run 'mide read-page' again to inspect the latest version before writing.")
    data = {"ok": True, "bin": idx, "rel": args.rel, "file": str(f), "sha": res["sha"], "by": args.by or ""}
    return _emit(data, args.json, f"Saved {row['name']} / {args.rel} (sha: {res['sha'][:12]})")


def _duplicate(res: dict, args: argparse.Namespace, action: str) -> int | None:
    if res.get("_code") == 409 or res.get("error"):
        path = res.get("path") or ""
        message = f"Cannot {action}: {path} already exists." if path else str(res.get("error"))
        return _fail(message, args.json, code=1, hint="Choose a different name. Nothing was overwritten.")
    return None


def cmd_new_file(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    res = srv.fs_new(root, args.dir or "", args.name, folder=False, ext=args.ext or "")
    err = _duplicate(res, args, "create file")
    if err is not None:
        return err
    data = {"ok": True, "bin": idx, **res}
    return _emit(data, args.json, f"Created {row['name']} / {res['rel']} ({res['kind']})")


def cmd_new_folder(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    res = srv.fs_new(root, args.dir or "", args.name, folder=True)
    err = _duplicate(res, args, "create folder")
    if err is not None:
        return err
    data = {"ok": True, "bin": idx, **res}
    return _emit(data, args.json, f"Created folder {row['name']} / {res['rel']}")


def cmd_rename(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    res = srv.fs_rename(root, args.rel, args.new_name)
    err = _duplicate(res, args, "rename " + args.rel)
    if err is not None:
        return err
    data = {"ok": True, "bin": idx, **res}
    return _emit(data, args.json, f"Renamed {res['from']} -> {res['rel']}")


def cmd_trash(args: argparse.Namespace) -> int:
    if not args.owner_asked:
        return _fail("Moving an item to .trash is owner-only and requires --owner-asked.", args.json, code=2,
                     hint="Only pass --owner-asked when the owner explicitly asked to move this exact item to .trash.")
    idx, row, root = _resolve_bin(args.bin)
    res = srv.fs_trash(root, args.rel)
    data = {"ok": True, "bin": idx, **res}
    return _emit(data, args.json, f"Moved {row['name']} / {args.rel} to {res['trash']}")


def cmd_sheets(args: argparse.Namespace) -> int:
    d = srv.styles_dir()
    sheets = sorted(p.name for p in d.glob("*.css")) if d.is_dir() else []
    plain = "\n".join(sheets) or f"(no .css sheets in {d})"
    return _emit({"ok": True, "dir": str(d), "sheets": sheets}, args.json, plain)


def cmd_read_sheet(args: argparse.Namespace) -> int:
    if args.bin is not None:
        idx, row, root = _resolve_bin(args.bin)
        f = srv.site_sheet(root, args.target)
        text, h = srv.read_text(f)
        data = {"ok": True, "scope": "bin", "bin": idx, "rel": args.target, "name": f.name, "file": str(f), "sha": h, "text": text}
    else:
        f = srv.sheet_path(args.target)
        text, h = srv.read_text(f)
        data = {"ok": True, "scope": "drawer", "name": f.name, "file": str(f), "sha": h, "text": text}
    return _emit(data, args.json, text)


def cmd_write_sheet(args: argparse.Namespace) -> int:
    new_text = _read_arg_text(args.text, args.text_file)
    if new_text is None:
        return _fail("Provide --text or --text-file.", args.json, code=2)
    if args.bin is not None:
        idx, _row, root = _resolve_bin(args.bin)
        f = srv.site_sheet(root, args.target)
    else:
        idx = None
        f = srv.sheet_path(args.target)
    _cur, cur_sha = srv.read_text(f)
    want_sha = args.sha if args.sha else cur_sha
    res = srv.guarded_write(f, want_sha, new_text)
    if res.get("_code") == 409:
        return _fail("Stylesheet changed on disk since your last read (sha mismatch).", args.json, code=1,
                     hint="Run 'mide read-sheet' again first.")
    data = {"ok": True, "bin": idx, "target": args.target, "file": str(f), "sha": res["sha"]}
    return _emit(data, args.json, f"Saved stylesheet {args.target} (sha: {res['sha'][:12]})")


def cmd_new_sheet(args: argparse.Namespace) -> int:
    name = (args.name or "").strip()
    if not name.lower().endswith(".css"):
        name += ".css"
    f = srv.sheet_path(name)
    if f.exists():
        return _fail(f"Stylesheet {f.name} already exists.", args.json, code=1)
    srv.atomic_write(f, srv.sheet_stub(f.name))
    return _emit({"ok": True, "name": f.name, "file": str(f)}, args.json, f"Created stylesheet {f.name}")


def cmd_preview_check(args: argparse.Namespace) -> int:
    idx, row, root = _resolve_bin(args.bin)
    f = srv.page_file(srv.inside(root, args.rel))
    text, _h = srv.read_text(f)
    headers, md = srv.split_page(text)
    res = srv.paint_preview(idx, args.rel, headers, md, nav=False)
    data = {"ok": True, "bin": idx, "rel": args.rel, "unfilled": res.get("unfilled", []), "seq": res.get("seq")}
    u = data["unfilled"]
    plain = f"Preview OK for {row['name']} / {args.rel} ({len(u)} unfilled field(s))" + (f": {', '.join(u)}" if u else "")
    return _emit(data, args.json, plain)


def cmd_add_bin(args: argparse.Namespace) -> int:
    if not args.owner_asked:
        return _fail("Adding a host bin is owner-only and requires --owner-asked.", args.json, code=2)
    res = srv.add_bin(args.path, args.name or "")
    if res.get("_code"):
        return _fail(res.get("error", "could not add bin"), args.json, code=1)
    b = res["bins"][res["index"]]
    return _emit({"ok": True, "index": res["index"], "bin": b, "note": res.get("note", "")},
                 args.json, f"Added bin [{res['index']}] {b['name']} -> {b['root']}")


def cmd_remove_bin(args: argparse.Namespace) -> int:
    if not args.owner_asked:
        return _fail("Removing a host bin is owner-only and requires --owner-asked.", args.json, code=2)
    _idx, row, _root = _resolve_bin(args.bin)
    res = srv.remove_bin(row["root"])
    if res.get("_code"):
        return _fail(res.get("error", "could not remove bin"), args.json, code=1)
    return _emit({"ok": True, "removed": row}, args.json, f"Removed bin {row['name']} (folder stays on disk)")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mide", description="miraIDE command-line driver (Drive it with Grok)")
    p.add_argument("--json", action="store_true", help="Output structured JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_sub(name: str, help_txt: str, fn):
        sp = sub.add_parser(name, help=help_txt)
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output structured JSON")
        sp.set_defaults(func=fn)
        return sp

    add_sub("status", "Show miraIDE status, bins file, and shared styles drawer", cmd_status)
    add_sub("bins", "List configured host bins", cmd_bins)

    sp = add_sub("ls", "List items in a bin folder", cmd_ls)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", nargs="?", default="", help="Relative folder path inside bin")

    sp = add_sub("tree", "List recursive file tree inside a bin", cmd_tree)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", nargs="?", default="", help="Relative folder path inside bin")
    sp.add_argument("--depth", type=int, default=4, help="Maximum folder depth (default 4)")

    sp = add_sub("find", "Search filenames/paths inside a bin", cmd_find)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("query", help="Search text")

    sp = add_sub("read-page", "Read YAML headers and Markdown/Sky body of a page", cmd_read_page)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", help="Relative page path (.sky, .md, .rosedoc, .txt)")

    sp = add_sub("write-page", "Write updated headers and/or body of an existing page", cmd_write_page)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", help="Relative page path")
    sp.add_argument("--headers", help="YAML headers text")
    sp.add_argument("--headers-file", help="Path to file containing YAML headers")
    sp.add_argument("--markdown", help="Markdown/Sky body text")
    sp.add_argument("--markdown-file", help="Path to file containing Markdown/Sky body")
    sp.add_argument("--sha", help="Required unless --force: expected sha256 from read-page (refuses if changed on disk)")
    sp.add_argument("--force", action="store_true", help="Deliberately overwrite the existing page without --sha")
    sp.add_argument("--by", help="Bot or author name for receipt attribution")

    sp = add_sub("new-file", "Create a new file inside a bin", cmd_new_file)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("dir", help="Relative folder inside bin (use '' for root)")
    sp.add_argument("name", help="New file name")
    sp.add_argument("--ext", default="", help="Default extension (.sky, .md, .rosedoc, .txt, .viz, .css)")

    sp = add_sub("new-folder", "Create a new folder inside a bin", cmd_new_folder)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("dir", help="Parent relative folder inside bin (use '' for root)")
    sp.add_argument("name", help="New folder name")

    sp = add_sub("rename", "Rename a file or folder inside a bin", cmd_rename)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", help="Current relative path")
    sp.add_argument("new_name", help="New name (stays in same folder)")

    sp = add_sub("trash", "Move a file or folder to the bin's .trash folder (owner-only)", cmd_trash)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", help="Relative path to move to .trash")
    sp.add_argument("--owner-asked", action="store_true", help="Required: owner explicitly requested this")

    add_sub("sheets", "List .css stylesheets in the shared styles drawer", cmd_sheets)

    sp = add_sub("read-sheet", "Read a shared stylesheet or a bin's .viz/.css sheet", cmd_read_sheet)
    sp.add_argument("target", help="Sheet name (drawer) or relative path (when --bin is given)")
    sp.add_argument("--bin", help="Bin index or name (for a bin's own .viz/.css sheet)")

    sp = add_sub("write-sheet", "Write updated CSS to an existing shared or bin stylesheet", cmd_write_sheet)
    sp.add_argument("target", help="Sheet name (drawer) or relative path (when --bin is given)")
    sp.add_argument("--bin", help="Bin index or name (for a bin's own .viz/.css sheet)")
    sp.add_argument("--text", help="Full stylesheet text")
    sp.add_argument("--text-file", help="Path to file containing stylesheet text")
    sp.add_argument("--sha", help="Expected sha256 from read-sheet")

    sp = add_sub("new-sheet", "Create a new .css sheet in the shared styles drawer", cmd_new_sheet)
    sp.add_argument("name", help="New stylesheet name")

    sp = add_sub("preview-check", "Paint a page with the Sky/Markdown previewer and report unfilled fields", cmd_preview_check)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("rel", help="Relative page path")

    sp = add_sub("add-bin", "Register an existing folder as a host bin (owner-only)", cmd_add_bin)
    sp.add_argument("path", help="Absolute folder path on disk")
    sp.add_argument("--name", default="", help="Optional display name")
    sp.add_argument("--owner-asked", action="store_true", help="Required: owner explicitly requested this")

    sp = add_sub("remove-bin", "Remove a bin from the list without deleting files (owner-only)", cmd_remove_bin)
    sp.add_argument("bin", help="Bin index or name")
    sp.add_argument("--owner-asked", action="store_true", help="Required: owner explicitly requested this")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "json"):
        args.json = False
    try:
        return args.func(args)
    except (ValueError, IndexError, KeyError, FileNotFoundError, OSError) as e:
        return _fail(str(e), args.json, code=1)


if __name__ == "__main__":
    raise SystemExit(main())
