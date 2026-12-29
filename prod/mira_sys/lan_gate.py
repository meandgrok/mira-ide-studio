"""LAN passphrase gate for mira.ide. Copied from cc.srf rom-surface lan_gate.py (also in
elle.gls and sky.rpt); this copy adds a home-network-only check and the DEX header form.

Requests from this PC (loopback) always pass. Other devices must come from a private
home-network address (10.x, 172.16-31.x, 192.168.x); anyone else gets 403. They enter the
passphrase once on a small form and get an HttpOnly cookie signed with that passphrase,
so changing the passphrase signs everyone out. The passphrase itself lives only in the
git-ignored prod/lan.local.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import ipaddress
import time
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

LOOPBACK = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}
HOME_NETS = tuple(ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
LOGIN = "/__lan/login"
MAX_AGE = 30 * 24 * 3600
NAME = "guest"


def _addr(h: Any) -> str:
    try:
        return str(h.client_address[0])
    except (AttributeError, IndexError, TypeError):
        return ""


def is_local(h: Any) -> bool:
    return _addr(h) in LOOPBACK


def is_home(h: Any) -> bool:
    a = _addr(h)
    if a.startswith("::ffff:"):
        a = a[7:]
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return False
    return any(ip in n for n in HOME_NETS)


def _sign(secret: str, name: str) -> str:
    return hmac.new(secret.encode("utf-8"), ("lan:" + name).encode("utf-8"), hashlib.sha256).hexdigest()


def _cookies(h: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in str(h.headers.get("Cookie") or "").split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def passed(h: Any, secret: str, cookie: str) -> bool:
    if is_local(h):
        return True
    if not secret:
        return False
    val = _cookies(h).get(cookie, "")
    if "." not in val:
        return False
    name, sig = val.rsplit(".", 1)
    return name == NAME and hmac.compare_digest(sig, _sign(secret, NAME))


def _send(h: Any, code: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
    h.close_connection = True
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Cache-Control", "no-store")
    for k, v in (extra or {}).items():
        h.send_header(k, v)
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(body)


def _safe_next(raw: str) -> str:
    nxt = str(raw or "/")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt else "/"


def _form(title: str, chip: str, nxt: str, err: str = "") -> bytes:
    t = html.escape(title)
    c = html.escape(chip)
    e = f'<p class="err">{html.escape(err)}</p>' if err else ""
    page = f"""<!doctype html><html lang="en" data-theme="DEX_DARK"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{t} - come in</title>
<style>
:root, [data-theme="DEX_DARK"] {{
  --dex-cap-h: 36px; --dex-cap-bg: #0a0c12; --dex-cap-ink: #d8dee8; --dex-cap-rule: rgba(120, 140, 200, .35);
  --dex-panel: #12151e; --dex-panel-hi: #1c2030; --dex-paper-deep: #1a1e2a; --dex-ink: #e4e8f0; --dex-mute: #8b93a7;
  --dex-accent: #6a8cff; --dex-accent-lo: #4a6ad4; --dex-chip-ink: #0a0c12; --dex-radius: 10px;
  --dex-font: "Segoe UI", system-ui, sans-serif; --dex-font-chip: "Courier New", monospace;
  --dex-win-shadow: 0 10px 34px rgba(0, 0, 0, .55), 0 2px 6px rgba(0, 0, 0, .35);
  --gate-bad: #e0a040;
  color-scheme: dark;
}}
html, body {{ margin: 0; height: 100%; }}
body {{ display: flex; flex-direction: column; background: var(--dex-panel); color: var(--dex-ink); font-family: var(--dex-font); }}
header {{ display: flex; align-items: center; gap: 8px; height: var(--dex-cap-h); flex: 0 0 var(--dex-cap-h); box-sizing: border-box;
  padding: 0 8px; background: var(--dex-cap-bg); color: var(--dex-cap-ink); border-bottom: 1px solid var(--dex-cap-rule); }}
header .chip {{ font-family: var(--dex-font-chip); font-size: 11px; letter-spacing: .06em; background: var(--dex-accent);
  color: var(--dex-chip-ink); padding: 2px 6px; border-radius: 4px; }}
header .title {{ font-size: 13px; }}
main {{ flex: 1; display: grid; place-items: center; }}
form {{ background: var(--dex-panel-hi); border: 1px solid var(--dex-cap-rule); border-radius: var(--dex-radius);
  box-shadow: var(--dex-win-shadow); padding: 22px; width: min(320px, 86vw); display: grid; gap: 12px; }}
h1 {{ margin: 0; font-size: 15px; font-weight: 600; }}
p {{ margin: 0; color: var(--dex-mute); font-size: 13px; line-height: 1.4; }}
input {{ padding: 9px 10px; border-radius: 6px; border: 1px solid var(--dex-cap-rule); background: var(--dex-paper-deep);
  color: var(--dex-ink); font: inherit; }}
input:focus {{ outline: 1px solid var(--dex-accent); }}
button {{ padding: 9px; border: 0; border-radius: 6px; background: var(--dex-accent); color: var(--dex-chip-ink);
  font: 600 13px var(--dex-font); cursor: pointer; }}
button:hover {{ background: var(--dex-accent-lo); }}
.err {{ color: var(--gate-bad); }}
</style></head><body>
<header><span class="chip">{c}</span><span class="title">{t}</span></header>
<main><form method="post" action="{LOGIN}">
<p class="err" id="loginError" role="alert"></p>
<h1>{t} is on the home network</h1><p>Enter the passphrase to come in.</p>{e}
<input name="pass" type="password" placeholder="passphrase" autocomplete="current-password" autofocus required>
<input type="hidden" name="next" value="{html.escape(nxt, quote=True)}">
<button type="submit">Come in</button>
</form></main><script>
document.querySelector("form").addEventListener("submit", function (e) {{
  e.preventDefault();
  var f = e.currentTarget;
  fetch("/__lan/login", {{
    method: "POST", headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{pass: f.elements["pass"].value, next: f.elements["next"].value}})
  }}).then(function (r) {{
    return r.json().then(function (d) {{
      if (r.ok && d.ok) {{ window.location.href = d.next; return; }}
      throw new Error(d.error || "Could not sign in.");
    }});
  }}).catch(function (err) {{
    document.getElementById("loginError").textContent = err.message || "Could not sign in.";
  }});
}});
</script></body></html>"""
    return page.encode("utf-8")


def gate(h: Any, secret: str, cookie: str, title: str, chip: str) -> bool:
    """Call after parse_request. True = let the request through.
    False = this answered it (login form, login result, or a refusal)."""
    if not is_local(h) and not is_home(h):
        _send(h, 403, b"home network only\n", "text/plain; charset=utf-8")
        return False
    path = urlparse(h.path).path
    if path == LOGIN:
        if h.command == "POST":
            try:
                n = int(h.headers.get("Content-Length") or 0)
                if n < 0 or n > 8192:
                    raise ValueError("bad length")
                form = json.loads(h.rfile.read(n).decode("utf-8"))
                if not isinstance(form, dict) or not isinstance(form.get("pass"), str):
                    raise ValueError("bad login")
            except (ValueError, UnicodeError):
                _send(h, 400, b'{"ok":false,"error":"invalid sign-in request"}', "application/json; charset=utf-8")
                return False
            given = form["pass"]
            nxt = _safe_next(str(form.get("next") or "/"))
            if secret and hmac.compare_digest(given.encode("utf-8"), secret.encode("utf-8")):
                _send(h, 200, json.dumps({"ok": True, "next": nxt}).encode("utf-8"), "application/json; charset=utf-8", {
                    "Set-Cookie": f"{cookie}={NAME}.{_sign(secret, NAME)}; Path=/; Max-Age={MAX_AGE}; HttpOnly; SameSite=Lax",
                })
                return False
            time.sleep(1.0)  # slow down guessing
            _send(h, 401, b'{"ok":false,"error":"That passphrase didn\'t match."}', "application/json; charset=utf-8")
            return False
        _send(h, 200, _form(title, chip, _safe_next((parse_qs(urlparse(h.path).query).get("next") or ["/"])[0])),
              "text/html; charset=utf-8")
        return False
    if passed(h, secret, cookie):
        return True
    if h.command in ("GET", "HEAD") and not path.startswith("/api/"):
        _send(h, 200, _form(title, chip, _safe_next(h.path)), "text/html; charset=utf-8")
    else:
        _send(h, 401, b'{"ok":false,"error":"passphrase needed"}', "application/json; charset=utf-8",
              {"Location": LOGIN + "?next=" + quote(path)})
    return False