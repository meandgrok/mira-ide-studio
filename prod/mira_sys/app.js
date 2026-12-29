/* mira.ide - the MIRA editor, standalone. Faces: PAGE (yaml headers + pocket markdown) and
   CSS (a sheet from the shared styles drawer, or a bin's own .viz / .css (VIZCSS), css / vars tabs). Plain JS, no build. */
(function () {
  "use strict";
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };

  // ---------- themes: dropdown of MIRA tints, Follow Surface, and every skin on the shelf ----------
  var MIRA_THEMES = [
    { id: "blue", name: "Blue" }, { id: "red", name: "Red" },
    { id: "amber", name: "Amber" }, { id: "green", name: "Green" }
  ];
  var THEME_KEY = "mira-theme";
  var WWW_CODE = "elle.www";
  function miraApplyTheme(id, persist) {
    if (!MIRA_THEMES.some(function (t) { return t.id === id; })) id = "blue";
    document.documentElement.setAttribute("data-mira-theme", id);
    if (persist) { try { localStorage.setItem(THEME_KEY, id); } catch (e) {} }
    markTheme();
  }
  function dsc() {
    var d = window.__dsc;
    return d && typeof d.pick === "function" && typeof d.choice === "function" ? d : null;
  }
  function skinLabel(s) { return String((s && s.name) || (s && s.code) || "").replace(/_/g, " "); }
  function skinShelf() {
    var d = dsc(), list = d && typeof d.list === "function" ? d.list() : [];
    var rank = function (s) { return s.code === "cc.dxl" ? 0 : s.code === "cc.dex" ? 1 : 2; };
    return list.slice().sort(function (a, b) { return rank(a) - rank(b) || skinLabel(a).localeCompare(skinLabel(b)); });
  }
  function currentThemeKey() {
    var d = dsc();
    if (d) {
      var c = d.choice();
      if (c === "system") return "skin";
      if (c && c !== "native") return "dsc:" + c;
    }
    return document.documentElement.getAttribute("data-mira-theme") || "blue";
  }
  function markTheme() {
    var sel = $("#miraTheme");
    if (!sel) return;
    var cur = currentThemeKey();
    if (sel.value !== cur) {
      if ([].some.call(sel.options, function (o) { return o.value === cur; })) sel.value = cur;
    }
  }
  function pickTheme(k) {
    var d = dsc();
    if (k.indexOf("dsc:") === 0) { if (d) d.pick(k.slice(4)); }
    else if (k === "skin") { if (d) d.pick("system"); }
    else { if (d) d.pick("native"); miraApplyTheme(k, true); }
    markTheme();
  }
  var themeShelfN = -1;
  function buildThemeMenu() {
    var sel = $("#miraTheme");
    if (!sel) return;
    var shelf = skinShelf();
    themeShelfN = shelf.length;
    var html = '<optgroup label="MIRA">' + MIRA_THEMES.map(function (t) {
      return '<option value="' + t.id + '">' + t.name + "</option>";
    }).join("") + "</optgroup>";
    html += '<option value="skin">Follow Surface</option>';
    if (shelf.length) {
      html += '<optgroup label="Skins">' + shelf.map(function (s) {
        return '<option value="dsc:' + escapeHtml(s.code) + '">' + escapeHtml(skinLabel(s)) + "</option>";
      }).join("") + "</optgroup>";
    }
    sel.innerHTML = html;
    markTheme();
  }
  function defaultWwwIfPossible() { /* Rosewood OS Orbital Obsidian / Solar Alabaster lead by default */ }
  $("#miraTheme").addEventListener("change", function () { pickTheme($("#miraTheme").value); });
  buildThemeMenu();
  if (dsc()) {
    document.addEventListener("dsc:change", function () {
      if (skinShelf().length !== themeShelfN) buildThemeMenu(); else markTheme();
    });
    if (typeof window.__dsc.refresh === "function") {
      window.__dsc.refresh().then(function () {
        defaultWwwIfPossible();
        if (skinShelf().length !== themeShelfN) buildThemeMenu(); else markTheme();
      });
    }
  }
  (function () {
    var saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch (e) {}
    var c = dsc() ? dsc().choice() : null;
    // A saved MIRA tint applies when the Deck pick is "Rom's own look" (native), or there is no loader.
    if (saved && MIRA_THEMES.some(function (t) { return t.id === saved; }) && (!c || c === "native")) {
      miraApplyTheme(saved, false);
    }
  })();

  // Help: be.imported's live learn / help pages. Mira has no local copies.
  // In a Deck Host window, open_external uses the system browser and does not replace this page.
  function openHelp(url) {
    var api = window.pywebview && window.pywebview.api;
    if (api && typeof api.open_external === "function") {
      return Promise.resolve(api.open_external(url));
    }
    window.open(url, "_blank", "noopener");
  }
  function closeMoreMenu() {
    var btn = $("#moreBtn"), menu = $("#moreMenu");
    if (menu) menu.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }
  (function () {
    var btn = $("#moreBtn"), menu = $("#moreMenu");
    if (!btn || !menu) return;
    function openMenu() {
      closeMenu(); closeBinMenu();
      var cp = $("#menuCopyPath");
      if (cp) cp.hidden = !activeFilePath();
      menu.hidden = false;
      btn.setAttribute("aria-expanded", "true");
      var r = btn.getBoundingClientRect();
      var mw = menu.offsetWidth || 210;
      menu.style.left = Math.max(8, Math.min(r.right - mw, window.innerWidth - mw - 8)) + "px";
      menu.style.top = Math.min(r.bottom + 6, window.innerHeight - menu.offsetHeight - 8) + "px";
    }
    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      if (menu.hidden) openMenu(); else closeMoreMenu();
    });
    menu.addEventListener("click", function (e) {
      var h = e.target.closest("[data-help]");
      if (h) { e.preventDefault(); closeMoreMenu(); openHelp(h.getAttribute("data-help")); return; }
      if (e.target.closest("#menuShortcuts")) { closeMoreMenu(); RW.showShortcuts(); return; }
      if (e.target.closest("#menuCopyPath")) { closeMoreMenu(); copyTextPath(activeFilePath()); return; }
    });
    document.addEventListener("mousedown", function (e) {
      if (!menu.hidden && !e.target.closest("#moreMenu") && !e.target.closest("#moreBtn")) closeMoreMenu();
    }, true);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeMoreMenu(); });
  })();

  // ---------- helpers ----------
  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function status(msg, bad, toastKind) {
    var s = $("#status");
    if (s) {
      s.textContent = msg || "";
      s.style.color = bad ? "var(--dex-role-danger, var(--mira-mark))" : "";
    }
    if (bad && msg) RW.toast(msg, "error");
    else if (toastKind && msg) RW.toast(msg, toastKind);
  }
  function copyTextPath(p) {
    if (!p) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(p).then(
        function () { RW.toast("Path copied", "success"); },
        function () { RW.alert({ title: "File path", message: p, ok: "Done" }); }
      );
    } else {
      RW.alert({ title: "File path", message: p, ok: "Done" });
    }
  }
  function api(path, body) {
    var opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
    return fetch(path, opt).then(function (r) {
      return r.json().then(function (j) { j._status = r.status; return j; });
    });
  }

  // ---------- pocket-md mode (verbatim from DEVOPS) ----------
  CodeMirror.defineMode("pocket-md", function (config) {
    var md = CodeMirror.getMode(config, { name: "markdown", highlightFormatting: true, fencedCodeBlockHighlighting: false, xml: false });
    var pocket = {
      token: function (stream) {
        if (stream.match("{{")) {
          var inner = "";
          while (!stream.eol()) {
            if (stream.match("}}")) break;
            inner += stream.next();
          }
          return /^(div\b|\/div\b|span\b|\/span\b|\.|#)/i.test(inner.trim()) ? "pg-token-dress" : "pg-token";
        }
        if (stream.match(/^\[\[[^\]\n]*\]\]/)) return "pg-wiki";
        if (stream.match(/^#[A-Za-z0-9_][\w-]*/)) return "pg-hash";
        while (stream.next() != null) {
          if (stream.match("{{", false) || stream.match("[[", false) || stream.peek() === "#") break;
        }
        return null;
      }
    };
    return CodeMirror.overlayMode(md, pocket, true);
  });

  // ---------- sky-md mode: markdown + Sky's angle tokens (.sky pages) ----------
  CodeMirror.defineMode("sky-md", function (config) {
    var md = CodeMirror.getMode(config, { name: "markdown", highlightFormatting: true, fencedCodeBlockHighlighting: false, xml: false });
    function toClose(stream) { // to the > that ends this token; quoted text may hold a >
      var q = false, c;
      while ((c = stream.next()) != null) {
        if (q && c === "\\") { stream.next(); continue; }
        if (c === '"') q = !q;
        else if (c === ">" && !q) return;
      }
    }
    var sky = {
      token: function (stream) {
        if (stream.match("\\<")) return null;
        if (stream.match("</>")) return "pg-token-dress";
        if (stream.match(/^<[A-Za-z][\w-]*:/)) { toClose(stream); return "pg-token"; }
        // SKYSHARED: the colon is optional on list / nav / insert (<list files>, <nav prev "Back">)
        if (stream.match(/^<(list|nav|insert)\s+[A-Za-z][\w-]*(\s+[a-z0-9][\w-]*)?(\s*"(?:\\.|[^"\\])*")?\s*>/i)) return "pg-token";
        if (stream.match(/^<[A-Za-z][\w-]*(\s+#?[A-Za-z0-9_][\w-]*)*\s*>/)) return "pg-token-dress";
        if (stream.match(/^#[A-Za-z0-9_][\w-]*/)) return "pg-hash";
        while (stream.next() != null) {
          var n = stream.peek();
          if (n === "<" || n === "#" || n === "\\") break;
        }
        return null;
      }
    };
    return CodeMirror.overlayMode(md, sky, true);
  });
  function isSky(rel) { return /\.sky$/i.test(rel || ""); }
  function isTxt(rel) { return /\.txt$/i.test(rel || ""); }
  function isSiteSheet(kind) { return kind === "viz" || kind === "css"; }  // a bin's .viz / .css: the css face

  function cm(id, mode, extra) {
    var o = { mode: mode, theme: "material-darker", lineNumbers: true, lineWrapping: true, tabSize: 2, styleActiveLine: true };
    for (var k in extra || {}) o[k] = extra[k];
    return CodeMirror.fromTextArea(document.getElementById(id), o);
  }
  var edHdr = cm("hdr", "yaml");
  var edMd = cm("md", "pocket-md");
  // css hints: the stock css list, with var -> var(--), and inside var(-- the sheet's own
  // --vars (read from the editor text, so unsaved edits count)
  function sheetVars(text) {
    var seen = {}, out = [], re = /(--[\w-]+)\s*:\s*([^;}]*)/g, m;
    text = text.replace(/\/\*[\s\S]*?\*\//g, "");
    while ((m = re.exec(text))) {
      if (seen[m[1]]) continue;
      seen[m[1]] = 1;
      out.push({ name: m[1], value: m[2].trim() });
    }
    return out;
  }
  function renderVarHint(el, data, c) {
    el.appendChild(document.createTextNode(c.name));
    if (!c.value) return;
    var v = document.createElement("span");
    v.className = "mide-hint-val";
    v.textContent = c.value.length > 40 ? c.value.slice(0, 39) + "\u2026" : c.value;
    el.appendChild(v);
  }
  function cssHint(ed) {
    var cur = ed.getCursor(), line = ed.getLine(cur.line);
    var inVar = /var\(\s*(--[\w-]*)?$/.exec(line.slice(0, cur.ch));
    if (inVar) {
      var typed = inVar[1] || "", after = /^[\w-]*\)?/.exec(line.slice(cur.ch))[0];
      var list = sheetVars(ed.getValue()).filter(function (v) { return v.name.indexOf(typed) === 0; })
        .map(function (v) { return { text: v.name + ")", name: v.name, value: v.value, render: renderVarHint }; });
      return list.length ? { list: list, from: CodeMirror.Pos(cur.line, cur.ch - typed.length), to: CodeMirror.Pos(cur.line, cur.ch + after.length) } : null;
    }
    var r = CodeMirror.hint.css(ed);
    if (r) r.list = r.list.map(function (w) {
      return w !== "var" ? w : { text: "var(--)", displayText: "var", hint: function (cm, data, c) {
        cm.replaceRange("var(--)", c.from || data.from, c.to || data.to, "complete");
        var p = cm.getCursor();
        cm.setCursor(CodeMirror.Pos(p.line, p.ch - 1));
        setTimeout(function () { cm.showHint({ hint: cssHint, completeSingle: false }); }, 0);
      } };
    });
    return r;
  }
  var edCss = cm("css", "css", {
    extraKeys: {
      "Ctrl-Space": "autocomplete",
      // typing ; right before an existing ; steps over it instead of doubling it
      "';'": function (ed) {
        var c = ed.getCursor();
        if (ed.somethingSelected() || ed.getRange(c, CodeMirror.Pos(c.line, c.ch + 1)) !== ";") return CodeMirror.Pass;
        ed.setCursor(CodeMirror.Pos(c.line, c.ch + 1));
      }
    },
    hintOptions: { hint: cssHint, completeSingle: false }
  });
  edCss.on("inputRead", function (ed, ch) {
    if (/[\w-]/.test(ch.text.join(""))) ed.showHint({ hint: cssHint, completeSingle: false });
  });

  // ---------- state ----------
  var page = null;   // {bin, rel, sha, clean:{h,m}}
  var sheet = null;  // {name, sha, clean} (+ bin, root, siteName, rel, href for a bin's .viz / .css)
  var face = "page";
  function pageDirty() { return page && (edHdr.getValue() !== page.clean.h || edMd.getValue() !== page.clean.m); }
  function sheetDirty() { return sheet && edCss.getValue() !== sheet.clean; }
  function activeFilePath() {
    if (face === "page" && page) return page.file || "";
    if (face === "css" && sheet) return sheet.file || "";
    return "";
  }
  var lastActiveBroadcast = null;
  function broadcastActive(cabPath) {
    var de = window.__DESK_EMBED;
    if (!de || typeof de.post !== "function") return;
    var next = cabPath || "";
    if (lastActiveBroadcast === null && !next) return; // never wipe sideCAB on startup
    if (next === lastActiveBroadcast) return;
    lastActiveBroadcast = next;
    try { de.post("active", { path: next }); } catch (e) {}
  }
  function binFormDirty() {
    var f = $("#binForm");
    if (!f || f.hidden) return false;
    return !!($("#binPath").value.trim() || $("#binName").value.trim());
  }
  function driveDirtyState() {
    var pD = !!pageDirty(), sD = !!sheetDirty(), fD = binFormDirty();
    var dirty = pD || sD || fD;
    var item = "";
    if (pD && page) item = page.rel;
    else if (sD && sheet) item = sheet.rel || sheet.name;
    else if (fD) item = "Add bin form";
    return { dirty: dirty, title: document.title || "miraIDE", item: item };
  }
  var lastReportedDirty = null;
  function reportDriveDirty() {
    var st = driveDirtyState();
    document.documentElement.dataset.dirty = st.dirty ? "true" : "false";
    window.__rosewoodDirty = st.dirty;
    if (lastReportedDirty !== st.dirty) {
      lastReportedDirty = st.dirty;
      var de = window.__DESK_EMBED;
      if (de && typeof de.post === "function") {
        try { de.post("dirty", { dirty: st.dirty, title: st.title, item: st.item }); } catch (e) {}
      }
    }
  }
  window.addEventListener("message", function (e) {
    var de = window.__DESK_EMBED;
    var d = e && e.data;
    if (!de || !d || typeof d !== "object" || d.desk !== "cc.srf" || d.t !== "query-dirty") return;
    if (e.source !== window.parent || e.origin !== de.desk) return;
    reportDriveDirty();
    var st = driveDirtyState();
    de.post("dirty-state", { query_id: d.query_id, dirty: st.dirty, title: st.title, item: st.item });
  });
  function updateWinTitle() {
    var name = "";
    var dirty = false;
    if (face === "page" && page) {
      name = page.rel.split("/").pop();
      dirty = !!pageDirty();
    } else if (face === "css" && sheet) {
      name = (sheet.rel || sheet.name).split("/").pop();
      dirty = !!sheetDirty();
    }
    var full = name ? ("miraIDE · " + name + (dirty ? " •" : "")) : "miraIDE";
    document.title = full;
    var wt = $("#winTitle");
    if (wt) wt.textContent = full;
    var mb = $("#modeBadge");
    if (mb) {
      if (face === "page" && page) {
        mb.textContent = /\.rosedoc$/i.test(page.rel) ? "roseDOC" : isSky(page.rel) ? "Sky" : isTxt(page.rel) ? "Text" : "Markdown";
      } else if (face === "css" && sheet) {
        mb.textContent = /\.viz$/i.test(sheet.name) ? "Site CSS (.viz)" : "Stylesheet (.css)";
      } else {
        mb.textContent = "";
      }
    }
  }
  function showPath() {
    var t = face === "page"
      ? (page ? page.siteName + " / " + page.rel + (pageDirty() ? " •" : "") : "No page open")
      : (sheet ? (sheet.rel != null ? sheet.siteName + " / " + sheet.rel : "Styles / " + sheet.name) + (sheetDirty() ? " •" : "") : "No stylesheet open");
    $("#path").textContent = t;
    updateWinTitle();
    reportDriveDirty();
  }
  [edHdr, edMd, edCss].forEach(function (e) { e.on("change", showPath); });

  // ---------- faces ----------
  function setFace(f) {
    face = f === "css" ? "css" : "page";
    markOpen();
    $$(".readme-tab").forEach(function (b) { b.classList.toggle("is-on", b.getAttribute("data-face") === face); });
    $$("[data-face-body]").forEach(function (s) { s.hidden = s.getAttribute("data-face-body") !== face; });
    try { localStorage.setItem("mide.face", face); } catch (e) {}
    showPath();
    (face === "page" ? [edHdr, edMd] : [edCss]).forEach(function (e) { e.refresh(); });
    editGate();
  }
  function editGate() {
    var pageOn = !!page, sheetOn = !!sheet;
    edHdr.setOption("readOnly", pageOn ? false : "nocursor");
    edMd.setOption("readOnly", pageOn ? false : "nocursor");
    edCss.setOption("readOnly", sheetOn ? false : "nocursor");
    var canKeep = face === "css" ? sheetOn : pageOn;
    $("#keepBtn").hidden = !canKeep;
    $("#keepBtn").disabled = !canKeep;
    broadcastActive(face === "page" && page ? (page.cabinetPath || "") : "");
  }
  $$(".readme-tab").forEach(function (b) { b.addEventListener("click", function () { setFace(b.getAttribute("data-face")); }); });

  // coat tabs (same key as DEVOPS)
  function setCoatTab(t) {
    t = t === "vars" ? "vars" : "css";
    $("#readmeCoatSplit").setAttribute("data-coat-tab", t);
    $$(".readme-coat-tab").forEach(function (b) {
      var on = b.getAttribute("data-coat-tab") === t;
      b.classList.toggle("is-on", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    try { localStorage.setItem("pocketgo.coat.tab", t); } catch (e) {}
    if (t === "vars") renderCoatPalette(); else edCss.refresh();
  }
  $$(".readme-coat-tab").forEach(function (b) { b.addEventListener("click", function () { setCoatTab(b.getAttribute("data-coat-tab")); }); });

  // ---------- open / keep ----------
  function openPage(binIdx, binName, rel, quiet) {
    if (page && page.bin === binIdx && page.rel === rel) { setFace("page"); return; }
    var proceed = function () {
      api("/api/page?bin=" + binIdx + "&rel=" + encodeURIComponent(rel)).then(function (j) {
        if (j.error) return status(j.error, true);
        page = { bin: binIdx, root: bins[binIdx].root, siteName: binName, rel: rel, file: j.file || "", cabinetPath: j.cabinet_path || "", sha: j.sha, clean: { h: j.headers, m: j.markdown } };
        var sky = isSky(rel), txt = isTxt(rel);
        var mode = sky ? "sky-md" : txt ? "text/plain" : "pocket-md";
        if (edMd.getOption("mode") !== mode) edMd.setOption("mode", mode);
        var bar = $("#mdPaneLabel");
        if (bar) bar.textContent = sky ? "Page · Sky" : txt ? "Page · Text" : "Page · Markdown";
        edHdr.setValue(j.headers); edMd.setValue(j.markdown);
        edHdr.clearHistory(); edMd.clearHistory();
        setFace("page"); markOpen();
        if (narrowRail.matches && railOpen()) setRail(false); status("Opened " + rel); pvSoon();
        broadcastActive(page.cabinetPath || "");
      });
    };
    if (pageDirty()) {
      if (quiet) { status("Preview moved to " + rel + " (unsaved page stays here)"); return; }
      RW.confirm({ title: "Discard unsaved changes?", message: "You have unsaved edits in " + page.rel + ". Drop them and open " + rel + "?", ok: "Discard & open", danger: true }).then(function (ok) { if (ok) proceed(); });
      return;
    }
    proceed();
  }
  function openSheet(name) {
    var proceed = function () {
      api("/api/sheet?name=" + encodeURIComponent(name)).then(function (j) {
        if (j.error) return status(j.error, true);
        sheet = { name: j.name, file: j.file || "", sha: j.sha, clean: j.text };
        edCss.setValue(j.text); edCss.clearHistory();
        $("#sheetBar").textContent = "Sheet · " + j.name;
        closePicker(); setFace("css"); renderCoatPalette(); markOpen(); status("Opened " + j.name);
      });
    };
    if (sheetDirty()) {
      RW.confirm({ title: "Discard unsaved stylesheet changes?", message: "You have unsaved edits in " + sheet.name + ". Drop them and open " + name + "?", ok: "Discard & open", danger: true }).then(function (ok) { if (ok) proceed(); });
      return;
    }
    proceed();
  }
  // a bin's own sheet (style.viz, any .viz / .css): same css face, kept back into the bin
  function openSiteSheet(binIdx, binName, rel) {
    var proceed = function () {
      api("/api/site-sheet?bin=" + binIdx + "&rel=" + encodeURIComponent(rel)).then(function (j) {
        if (j.error) return status(j.error, true);
        sheet = { name: j.name, file: j.file || "", sha: j.sha, clean: j.text, bin: binIdx, root: bins[binIdx].root, siteName: binName, rel: rel };
        edCss.setValue(j.text); edCss.clearHistory();
        $("#sheetBar").textContent = "Sheet · " + rel + (/\.viz$/i.test(rel) ? " (plain CSS)" : "");
        setFace("css"); renderCoatPalette(); markOpen(); status("Opened " + rel);
        if (narrowRail.matches && railOpen()) setRail(false);
      });
    };
    if (sheetDirty()) {
      RW.confirm({ title: "Discard unsaved stylesheet changes?", message: "You have unsaved edits in " + (sheet.rel || sheet.name) + ". Drop them and open " + rel + "?", ok: "Discard & open", danger: true }).then(function (ok) { if (ok) proceed(); });
      return;
    }
    proceed();
  }
  function sheetReq(extra) {  // what names the open sheet to the server
    var o = sheet.rel != null ? { bin: sheet.bin, rel: sheet.rel } : { name: sheet.name };
    for (var k in extra) o[k] = extra[k];
    return o;
  }
  function keep() {
    var req;
    if (face === "page") {
      if (!page) return status("no page open", true);
      req = api("/api/page", { bin: page.bin, rel: page.rel, sha: page.sha, headers: edHdr.getValue(), markdown: edMd.getValue() })
        .then(function (j) { if (j.ok) { page.sha = j.sha; page.clean = { h: edHdr.getValue(), m: edMd.getValue() }; pvSoon(); } return j; });
    } else {
      if (!sheet) return status("no sheet open", true);
      req = api(sheet.rel != null ? "/api/site-sheet" : "/api/sheet", sheetReq({ sha: sheet.sha, text: edCss.getValue() }))
        .then(function (j) { if (j.ok) { sheet.sha = j.sha; sheet.clean = edCss.getValue(); sheetSoon(); } return j; });
    }
    req.then(function (j) {
      if (j.ok) status("Saved " + (face === "page" ? page.rel : (sheet.rel != null ? sheet.rel : sheet.name)), false, "success");
      else if (j._status === 409) status("not kept: the file changed on disk since you opened it. Reopen it first.", true);
      else status("not kept: " + (j.error || j._status), true);
      showPath();
    }).catch(function () {
      var name = face === "page" ? (page && page.rel) : (sheet && (sheet.rel != null ? sheet.rel : sheet.name));
      status("Could not save" + (name ? " " + name : "") + ": miraIDE could not reach the server or read its response. Your text is still here and unsaved. Try KEEP again when the server is back.", true);
      showPath();
    });
  }
  $("#keepBtn").addEventListener("click", keep);
  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); keep(); }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      var modal = document.querySelector(".mide-modal:not([hidden]), .mide-ctx:not([hidden])");
      if (!modal) { e.preventDefault(); keep(); }
    }
    if (e.key === "Escape" && !$("#picker").hidden) closePicker();
    if (e.key === "Escape" && !$("#fileMenu").hidden) closeMenu();
    if (e.key === "Escape" && !$("#nameDlg").hidden) closeName(null);
    if (e.key === "Escape" && !$("#askDlg").hidden) closeAsk(false);
  });

  // ---------- sheet picker (css face) ----------
  function closePicker() { $("#picker").hidden = true; }
  function openPicker() {
    $("#picker").hidden = false;
    api("/api/sheets").then(function (j) {
      $("#pickWhere").textContent = j.dir || j.error || "";
      $("#pickList").innerHTML = (j.sheets || []).map(function (n) {
        return '<button class="bios-dd-opt" data-sheet="' + escapeHtml(n) + '">' + escapeHtml(n) + "</button>";
      }).join("") || '<div class="mide-empty">no sheets</div>';
    });
  }
  $("#pickList").addEventListener("click", function (e) {
    var b = e.target.closest("[data-sheet]");
    if (b) openSheet(b.dataset.sheet);
  });
  // "+ new sheet": styles/<name>.css with a stub + empty :root, never over an existing one
  $("#pickNew").addEventListener("click", function () {
    askName("new sheet", $("#pickWhere").textContent, "", "make sheet").then(function loop(name) {
      if (name == null) return;
      if (!name) { nameErr("type a name"); return nextName(loop); }
      api("/api/sheet/new", { name: name }).then(function (j) {
        if (j.error) { $("#nameDlg").hidden = false; nameErr(j.error); return nextName(loop); }
        status("made " + j.name);
        openSheet(j.name);
      });
    });
  });
  $("#pickCancel").addEventListener("click", closePicker);
  $("#picker").addEventListener("click", function (e) { if (e.target.id === "picker") closePicker(); });
  $("#openBtn").addEventListener("click", function () { openPicker(); });

  // ---------- host bins: the left rail (Collapsed Sidebar Rail Rule) ----------
  var bins = [];
  var active = -1;
  var BIN_KEY = "mide.bin";
  function railOpen() { return !$("#stage").classList.contains("is-rail-shut"); }
  function setRail(open) {
    $("#stage").classList.toggle("is-rail-shut", !open);
    var btn = $("#railToggle");
    if (btn) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      var tip = open ? "Hide bins" : "Show bins";
      btn.setAttribute("aria-label", tip);
      RW.setTip(btn, tip, "Ctrl+B");
    }
    if (!narrowRail.matches) {
      try { localStorage.setItem("mide.rail", open ? "open" : "folded"); } catch (e) {}
    }
    setTimeout(function () { [edHdr, edMd, edCss].forEach(function (e) { e.refresh(); }); }, 150);
  }
  var narrowRail = window.matchMedia("(max-width: 720px)");
  function savedRailOpen() {
    try { return localStorage.getItem("mide.rail") !== "folded"; } catch (e) { return true; }
  }
  narrowRail.addEventListener("change", function () {
    setRail(narrowRail.matches ? false : savedRailOpen());
  });
  $("#railToggle").addEventListener("click", function () { setRail(!railOpen()); });

  function renderBins() {
    $("#bins").innerHTML = bins.map(function (b, i) {
      return '<div class="it bin' + (i === active ? " on" : "") + '" tabindex="0" data-bin="' + i + '" data-tip="' + escapeHtml(b.root) + '">' +
        RW.icon("folder") +
        "<span>" + escapeHtml(b.name) + '</span><button type="button" class="mide-bin-x" data-unbin="' + i + '" data-tip="Remove from list (folder stays on disk)" aria-label="Remove bin">' + RW.icon("x") + '</button></div>';
    }).join("") || '<div class="mide-empty">No bins yet. Click <b>+ Bin</b> to add a project folder.</div>';
  }
  function loadBins(pick) {
    return api("/api/bins").then(function (j) {
      bins = j.bins || [];
      if (page) page.bin = bins.findIndex(function (b) { return b.root === page.root; });
      if (sheet && sheet.rel != null) sheet.bin = bins.findIndex(function (b) { return b.root === sheet.root; });
      var keepRoot = typeof pick === "string" ? pick : null;
      if (keepRoot) active = bins.findIndex(function (b) { return b.root === keepRoot; });
      if (active >= bins.length) active = -1;
      if (active < 0 && bins.length) active = 0;
      renderBins(); renderTree(); pushRefresh();
    });
  }
  function removeBinAt(idx) {
    var b = bins[idx];
    if (!b) return;
    RW.confirm({
      title: "Remove bin from list?",
      message: 'Remove "' + b.name + '" from Host Bins? The folder on disk stays untouched.',
      ok: "Remove",
      danger: true
    }).then(function (yes) {
      if (!yes) return;
      api("/api/bins/remove", { root: b.root }).then(function (j) {
        if (j.error) return status(j.error, true);
        var cur = bins[active] && bins[active].root;
        active = -1; loadBins(cur === b.root ? null : cur);
        status("Removed " + b.name + " from bins", false, "info");
      });
    });
  }
  $("#bins").addEventListener("click", function (e) {
    var x = e.target.closest("[data-unbin]");
    if (x) { removeBinAt(+x.dataset.unbin); return; }
    var row = e.target.closest("[data-bin]");
    if (!row) return;
    active = +row.dataset.bin;
    try { localStorage.setItem(BIN_KEY, bins[active].root); } catch (err) {}
    if ($("#railSearch")) $("#railSearch").value = "";
    renderBins(); renderTree(); pushRefresh();
  });

  $("#bins").addEventListener("keydown", function (e) {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches(".it.bin[data-bin]")) {
      e.preventDefault();
      e.target.click();
    }
  });

  // In-place search inside active bin (Ctrl+K)
  var searchTimer = 0;
  function renderSearchResults(q) {
    if (active < 0) return;
    api("/api/search?bin=" + active + "&q=" + encodeURIComponent(q)).then(function (j) {
      if (j.error) return;
      var items = j.items || [];
      if (!items.length) {
        $("#tree").innerHTML = '<div class="mide-empty">No files matching "' + escapeHtml(q) + '".</div>';
        return;
      }
      $("#tree").innerHTML = items.map(function (it) {
        var isPage = it.kind === "md" || it.kind === "sky" || it.kind === "rosedoc" || it.kind === "txt" || isSiteSheet(it.kind);
        var cls = it.kind === "dir" ? "dir" : isPage ? "card" : "other";
        var label = it.kind === "rosedoc" ? it.rel.replace(/\.rosedoc$/i, "") : it.rel;
        return '<div class="it ' + cls + '" style="--d:0" data-rel="' + escapeHtml(it.rel) + '" data-kind="' + it.kind + '" data-tip="' + escapeHtml(it.rel) + '">' +
          RW.icon(it.kind === "dir" ? "folder" : isSiteSheet(it.kind) ? "sheet" : "file") +
          "<span>" + escapeHtml(label) + "</span></div>";
      }).join("");
      markOpen();
    });
  }
  $("#railSearch").addEventListener("input", function () {
    clearTimeout(searchTimer);
    var q = this.value.trim();
    if (!q) { renderTree(); return; }
    searchTimer = setTimeout(function () { renderSearchResults(q); }, 140);
  });

  // tree: lazy, one folder at a time
  var openDirs = {};
  function kids(rel, depth) {
    var holder = document.createElement("div");
    holder.className = "mide-kids";
    holder.dataset.of = rel;
    api("/api/ls?bin=" + active + "&rel=" + encodeURIComponent(rel)).then(function (j) {
      if (j.error) { holder.innerHTML = '<div class="it other" style="--d:' + depth + '">' + escapeHtml(j.error) + "</div>"; return; }
      holder.innerHTML = j.items.map(function (it) {
        var isPage = it.kind === "md" || it.kind === "sky" || it.kind === "rosedoc" || it.kind === "txt" || isSiteSheet(it.kind);
        var cls = it.kind === "dir" ? "dir" : isPage ? "card" : "other";
        var label = it.kind === "rosedoc" ? it.name.replace(/\.rosedoc$/i, "") : it.name;
        return '<div class="it ' + cls + (openDirs[it.rel] ? " open" : "") + '" style="--d:' + depth + '" data-kind="' + it.kind + '" data-rel="' + escapeHtml(it.rel) + '"' +
          (isPage ? "" : it.kind === "dir" ? "" : ' data-tip="Not an editable page"') + "><span>" + escapeHtml(label) + "</span>" +
          (it.kind === "rosedoc" ? '<span class="n">doc</span>' : isSiteSheet(it.kind) ? '<span class="n">' + it.kind + "</span>" : "") + "</div>";
      }).join("") || '<div class="it other" style="--d:' + depth + '">empty</div>';
      holder.querySelectorAll(".it.dir.open").forEach(function (d) { d.after(kids(d.dataset.rel, depth + 1)); });
      markOpen();
    });
    return holder;
  }
  function renderTree() {
    var t = $("#tree");
    t.innerHTML = "";
    $("#railWhere").textContent = bins[active] ? bins[active].root : "";
    if (active < 0) {
      t.innerHTML = '<div class="mide-guide"><p><b>A bin</b> is a folder on this computer that holds your site\'s pages. Click <b>+ bin</b> above to add one (browse... can make a new folder).</p>' +
        "<p><b>KEEP</b> saves the page you are editing to its file. Nothing is written until you press KEEP.</p></div>";
      return;
    }
    t.appendChild(kids("", 0));
  }
  function treeRows() {
    return $$("#tree .it[data-rel]");
  }
  function setTreeTab(row) {
    treeRows().forEach(function (n) { n.tabIndex = n === row ? 0 : -1; });
  }
  function markOpen() {
    var selected = null;
    if (face === "page" && page && page.bin === active) selected = { rel: page.rel, sheet: false };
    else if (face === "css" && sheet && sheet.rel != null && sheet.bin === active) selected = { rel: sheet.rel, sheet: true };
    var tree = $("#tree"), rows = treeRows();
    tree.setAttribute("role", "tree");
    tree.setAttribute("aria-label", "Files");
    $$("#tree .mide-kids").forEach(function (n) { n.setAttribute("role", "none"); });
    rows.forEach(function (n) {
      var on = !!selected && n.dataset.rel === selected.rel &&
        (isSiteSheet(n.dataset.kind) === selected.sheet) && n.classList.contains("card");
      n.classList.toggle("on", on);
      n.setAttribute("role", "treeitem");
      n.setAttribute("aria-selected", on ? "true" : "false");
      n.setAttribute("aria-level", String(+(n.style.getPropertyValue("--d") || 0) + 1));
      if (n.dataset.kind === "dir") n.setAttribute("aria-expanded", n.classList.contains("open") ? "true" : "false");
    });
    var focused = rows.indexOf(document.activeElement) >= 0 ? document.activeElement : null;
    var previous = rows.filter(function (n) { return n.getAttribute("tabindex") === "0"; })[0];
    setTreeTab(focused || rows.filter(function (n) { return n.classList.contains("on"); })[0] || previous || rows[0] || null);
  }
  $("#tree").addEventListener("click", function (e) {
    var row = e.target.closest(".it[data-rel]");
    if (!row) return;
    var rel = row.dataset.rel, kind = row.dataset.kind;
    if (kind === "dir") {
      var depth = +(row.style.getPropertyValue("--d") || 0);
      if (openDirs[rel]) {
        delete openDirs[rel]; row.classList.remove("open");
        row.setAttribute("aria-expanded", "false");
        var k = row.nextElementSibling;
        if (k && k.classList.contains("mide-kids")) k.remove();
      } else {
        openDirs[rel] = 1; row.classList.add("open");
        row.setAttribute("aria-expanded", "true");
        row.after(kids(rel, depth + 1));
      }
      return;
    }
    if (kind === "md" || kind === "sky" || kind === "rosedoc" || kind === "txt") openPage(active, bins[active].name, rel);
    else if (isSiteSheet(kind)) openSiteSheet(active, bins[active].name, rel);
    else status(row.textContent + " is not a page", true);
  });

  $("#tree").addEventListener("focusin", function (e) {
    var row = e.target.closest(".it[data-rel]");
    if (row) setTreeTab(row);
  });
  $("#tree").addEventListener("keydown", function (e) {
    var row = e.target.closest(".it[data-rel]");
    if (!row || e.target !== row || e.ctrlKey || e.metaKey || e.altKey) return;
    var rows = treeRows(), i = rows.indexOf(row), next = null;
    if (e.key === "ArrowDown") next = rows[Math.min(rows.length - 1, i + 1)];
    else if (e.key === "ArrowUp") next = rows[Math.max(0, i - 1)];
    else if (e.key === "Home") next = rows[0];
    else if (e.key === "End") next = rows[rows.length - 1];
    else if (e.key === "ArrowRight") {
      if (row.dataset.kind === "dir") {
        if (!row.classList.contains("open")) row.click();
        else {
          var child = row.nextElementSibling;
          if (child && child.classList.contains("mide-kids")) next = child.querySelector(".it[data-rel]");
        }
      }
    } else if (e.key === "ArrowLeft") {
      if (row.dataset.kind === "dir" && row.classList.contains("open")) row.click();
      else {
        var parent = row.parentElement;
        if (parent && parent.dataset.of) {
          next = rows.filter(function (n) { return n.dataset.rel === parent.dataset.of; })[0] || null;
        }
      }
    } else if (e.key === "Enter" || e.key === " ") {
      row.click();
    } else if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
      var box = row.getBoundingClientRect();
      row.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: box.left + 20, clientY: box.bottom }));
    } else return;
    e.preventDefault();
    e.stopPropagation();
    if (next) { setTreeTab(next); next.focus(); }
  });

  // ---------- rail right-click: new file / new folder / rename / delete ----------
  // Delete never erases: the server moves it to <bin>\.trash\<time>\<same path>.
  var fsAt = null;   // {rel, kind, dir, name} of the row (or folder) right-clicked
  function parentOf(rel) { var i = rel.lastIndexOf("/"); return i < 0 ? "" : rel.slice(0, i); }
  function baseOf(rel) { return rel.slice(rel.lastIndexOf("/") + 1); }
  function under(rel, top) { return rel === top || rel.indexOf(top + "/") === 0; }
  function closeMenu() {
    $("#fileMenu").hidden = true;
    $$("#tree .it.is-ctx").forEach(function (n) { n.classList.remove("is-ctx"); });
  }
  $("#tree").addEventListener("contextmenu", function (e) {
    if (active < 0 || !bins[active]) return;
    e.preventDefault();
    closeMenu();
    var row = e.target.closest(".it[data-rel]");
    var holder = e.target.closest(".mide-kids");
    if (row) {
      var k = row.dataset.kind, r = row.dataset.rel;
      fsAt = { rel: r, kind: k, dir: k === "dir" ? r : parentOf(r), name: baseOf(r) };
      row.classList.add("is-ctx");
    } else {
      fsAt = { rel: "", kind: "root", dir: holder ? holder.dataset.of || "" : "", name: "" };
    }
    var m = $("#fileMenu");
    m.querySelectorAll('[data-fs-act="rename"],[data-fs-act="copypath"],[data-fs-act="trash"]').forEach(function (b) { b.hidden = !row; });
    var sep1 = $("#fileMenuItemSep"), sep2 = $("#fileMenuTrashSep");
    if (sep1) sep1.hidden = !row;
    if (sep2) sep2.hidden = !row;
    m.hidden = false;
    var w = m.offsetWidth, h = m.offsetHeight;
    m.style.left = Math.max(6, Math.min(e.clientX, window.innerWidth - w - 6)) + "px";
    m.style.top = Math.max(6, Math.min(e.clientY, window.innerHeight - h - 6)) + "px";
    var firstBtn = m.querySelector("button:not([hidden])");
    if (firstBtn) firstBtn.focus();
  });
  document.addEventListener("mousedown", function (e) {
    if (!$("#fileMenu").hidden && !e.target.closest("#fileMenu")) closeMenu();
  }, true);
  window.addEventListener("blur", closeMenu);
  window.addEventListener("resize", closeMenu);
  $("#tree").addEventListener("scroll", closeMenu);
  $("#fileMenu").addEventListener("keydown", function (e) {
    var items = $$("#fileMenu button:not(:disabled)"), i = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
    }
  });
  $("#fileMenu").addEventListener("click", function (e) {
    var b = e.target.closest("[data-fs-act]");
    if (!b || b.disabled || !fsAt) return;
    var at = fsAt, act = b.dataset.fsAct;
    closeMenu();
    if (act === "new" || act === "mkdir") fsNew(at, act === "mkdir");
    else if (act === "shell" || act === "style") fsNewNamed(at, act === "shell" ? "_shell.sky" : "style.viz");
    else if (act === "rename") fsRename(at);
    else if (act === "copypath") {
      var b = bins[active];
      if (b && at.rel) copyTextPath(b.root.replace(/[\\/]+$/, "") + "/" + at.rel);
    }
    else if (act === "trash") fsTrash(at);
  });

  // DEX dialogs: a name, or a yes / no. Esc or a click outside is cancel.
  var dlgDone = null;
  function askName(title, where, value, okLabel, withType) {
    $("#nameTitle").textContent = title;
    $("#nameTypeRow").hidden = !withType;  // new file only: .sky (default) / .md / .rosedoc / .txt / .viz / .css
    $("#nameType").value = ".sky";
    $("#nameWhere").textContent = where;
    $("#nameOk").textContent = okLabel;
    $("#nameErr").textContent = "";
    $("#nameIn").value = value || "";
    $("#nameDlg").hidden = false;
    var dot = (value || "").lastIndexOf(".");
    $("#nameIn").focus();
    $("#nameIn").setSelectionRange(0, dot > 0 ? dot : (value || "").length);
    return new Promise(function (res) { dlgDone = res; });
  }
  function nameErr(msg) { $("#nameErr").textContent = msg; $("#nameIn").focus(); }
  function closeName(v) { $("#nameDlg").hidden = true; var d = dlgDone; dlgDone = null; if (d) d(v); }
  $("#nameOk").addEventListener("click", function () { closeName($("#nameIn").value.trim()); });
  $("#nameCancel").addEventListener("click", function () { closeName(null); });
  $("#nameDlg").addEventListener("click", function (e) { if (e.target.id === "nameDlg") closeName(null); });
  $("#nameIn").addEventListener("keydown", function (e) { if (e.key === "Enter") closeName($("#nameIn").value.trim()); });
  var askDone = null;
  function askYes(title, htmlText, okLabel) {
    $("#askTitle").textContent = title;
    $("#askText").innerHTML = htmlText;
    $("#askOk").textContent = okLabel;
    $("#askDlg").hidden = false;
    $("#askCancel").focus();
    return new Promise(function (res) { askDone = res; });
  }
  function closeAsk(v) { $("#askDlg").hidden = true; var d = askDone; askDone = null; if (d) d(v); }
  $("#askOk").addEventListener("click", function () { closeAsk(true); });
  $("#askCancel").addEventListener("click", function () { closeAsk(false); });
  $("#askDlg").addEventListener("click", function (e) { if (e.target.id === "askDlg") closeAsk(false); });

  // reload one folder in the tree (opening it if it was shut)
  function refreshDir(dir) {
    if (!dir) return renderTree();
    var row = $$("#tree .it.dir").filter(function (r) { return r.dataset.rel === dir; })[0];
    if (!row) return renderTree();
    var depth = +(row.style.getPropertyValue("--d") || 0) + 1;
    var next = row.nextElementSibling;
    if (next && next.classList.contains("mide-kids")) next.remove();
    openDirs[dir] = 1; row.classList.add("open");
    row.after(kids(dir, depth));
  }
  function moveOpenDirs(from, to) {
    Object.keys(openDirs).forEach(function (k) {
      if (!under(k, from)) return;
      delete openDirs[k];
      if (to != null) openDirs[to + k.slice(from.length)] = 1;
    });
  }
  function openPageUnder(rel) { return page && page.bin === active && under(page.rel, rel); }
  function openSheetUnder(rel) { return sheet && sheet.rel != null && sheet.bin === active && under(sheet.rel, rel); }
  function closePage() {
    page = null;
    edHdr.setValue(""); edMd.setValue("");
    edHdr.clearHistory(); edMd.clearHistory();
    markOpen(); showPath(); pvBlank(); editGate();
  }

  function closeSheet() {
    sheet = null;
    edCss.setValue(""); edCss.clearHistory();
    $("#sheetBar").textContent = "sheet";
    renderCoatPalette(); markOpen(); showPath(); editGate();
  }

  function fsNew(at, folder) {
    var where = bins[active].name + " / " + (at.dir || "");
    askName(folder ? "new folder" : "new file", where, "", folder ? "make folder" : "make file", !folder).then(function loop(name) {
      if (name == null) return;
      if (!name) { nameErr("type a name"); return nextName(loop); }
      var binIdx = active;
      // a name typed with .sky / .md / .rosedoc / .txt wins over the dropdown (server side)
      api(folder ? "/api/fs/mkdir" : "/api/fs/new", { bin: binIdx, dir: at.dir, name: name, ext: folder ? "" : $("#nameType").value }).then(function (j) {
        if (j.error) { $("#nameDlg").hidden = false; nameErr(j.error); return nextName(loop); }
        refreshDir(at.dir);
        status((folder ? "made folder " : "made ") + j.rel + (j.kind === "rosedoc" ? " (a folder with file.md inside)" : ""));
        if (!folder && /^(md|sky|rosedoc|txt)$/.test(j.kind)) openPage(binIdx, bins[binIdx].name, j.rel);
        else if (!folder && isSiteSheet(j.kind)) openSiteSheet(binIdx, bins[binIdx].name, j.rel);
      });
    });
  }
  // "new _shell.sky" / "new style.viz": be.imported's two site files, made right here in one click
  function fsNewNamed(at, name) {
    var binIdx = active;
    api("/api/fs/new", { bin: binIdx, dir: at.dir, name: name, ext: "" }).then(function (j) {
      if (j.error) return status(name + ": " + j.error, true);
      refreshDir(at.dir);
      status("made " + j.rel);
      if (j.kind === "viz") openSiteSheet(binIdx, bins[binIdx].name, j.rel);
      else openPage(binIdx, bins[binIdx].name, j.rel);
    });
  }
  // keep the name dialog up after a refusal so the name can be fixed
  function nextName(loop) {
    $("#nameDlg").hidden = false;
    new Promise(function (res) { dlgDone = res; }).then(loop);
  }
  function fsRename(at) {
    var shown = at.kind === "rosedoc" ? at.name.replace(/\.rosedoc$/i, "") : at.name;
    askName("rename", bins[active].name + " / " + at.rel, shown, "rename").then(function loop(name) {
      if (name == null || name === shown) return;
      if (!name) { nameErr("type a name"); return nextName(loop); }
      api("/api/fs/rename", { bin: active, rel: at.rel, name: name }).then(function (j) {
        if (j.error) { nameErr(j.error); return nextName(loop); }
        if (at.kind === "dir") moveOpenDirs(j.from, j.rel);
        if (openPageUnder(j.from)) {
          page.rel = j.rel + page.rel.slice(j.from.length);
          showPath(); pvSoon();
        }
        if (openSheetUnder(j.from)) {
          sheet.rel = j.rel + sheet.rel.slice(j.from.length);
          sheet.name = baseOf(sheet.rel);
          $("#sheetBar").textContent = "sheet - " + sheet.rel;
          showPath();
        }
        refreshDir(parentOf(j.from));
        status("renamed " + j.from + " to " + baseOf(j.rel));
      });
    });
  }
  function fsTrash(at) {
    var lose = (openPageUnder(at.rel) && pageDirty()) || (openSheetUnder(at.rel) && sheetDirty());
    var what = at.kind === "dir" ? "this folder and everything in it" : at.kind === "rosedoc" ? "this page" : "this file";
    askYes("delete", "Move <code>" + escapeHtml(at.rel) + "</code> (" + what + ") to the bin's <code>.trash</code> folder?<br>" +
      "Nothing is erased: it goes to <code>.trash\\&lt;date-time&gt;\\" + escapeHtml(at.rel.replace(/\//g, "\\")) + "</code>." +
      (lose ? '<br><span class="mide-ask-note">The open file has unsaved changes. They go with it.</span>' : ""),
      "move to .trash").then(function (yes) {
      if (!yes) return;
      api("/api/fs/trash", { bin: active, rel: at.rel }).then(function (j) {
        if (j.error) return status("not deleted: " + j.error, true);
        if (at.kind === "dir") moveOpenDirs(at.rel, null);
        if (openPageUnder(at.rel)) closePage();
        if (openSheetUnder(at.rel)) closeSheet();
        refreshDir(parentOf(at.rel));
        status("moved to " + j.trash);
      });
    });
  }

  // ---------- MIRAPUSH: link a bin to be.imported, push it (preflight, conflicts side by side, publish) ----------
  // The push key is typed once (link) and stays on the server side (sealed, outside the bin). The browser only
  // ever sees the site and account a bin is linked to.
  var linked = {};   // bin root -> {site, user}
  function pushRefresh() {  // which bins are linked (site + account only): the rail mark and the footer push button
    var list = bins.slice();
    return Promise.all(list.map(function (b, i) {
      return api("/api/push/link?bin=" + i).then(function (j) {
        if (j && j.linked) linked[b.root] = { site: j.site, user: j.user }; else delete linked[b.root];
      }, function () {});
    })).then(function () {
      if (bins.length !== list.length) return;
      var b = bins[active], on = b && linked[b.root];
      $("#pushBtn").hidden = !on;
      RW.setTip($("#pushBtn"), on ? "Push " + b.name + " to " + on.user + " @ " + on.site : "");
      $("#pushBtn").classList.toggle("is-linked", !!on);
      $$("#bins .it.bin").forEach(function (n) { var x = bins[+n.dataset.bin]; n.classList.toggle("is-linked", !!(x && linked[x.root])); });
    });
  }
  var binAt = -1;
  function closeBinMenu() { $("#binMenu").hidden = true; }
  $("#bins").addEventListener("contextmenu", function (e) {
    var row = e.target.closest("[data-bin]");
    if (!row) return;
    e.preventDefault();
    closeMenu();
    binAt = +row.dataset.bin;
    var b = bins[binAt], on = !!linked[b.root];
    var m = $("#binMenu");
    var linkSpan = m.querySelector('[data-bin-act="link"] span');
    if (linkSpan) linkSpan.textContent = on ? "Change be.imported link…" : "Link to be.imported…";
    m.querySelector('[data-bin-act="push"]').hidden = !on;
    m.querySelector('[data-bin-act="unlink"]').hidden = !on;
    m.hidden = false;
    var w = m.offsetWidth, h = m.offsetHeight;
    m.style.left = Math.max(6, Math.min(e.clientX, window.innerWidth - w - 6)) + "px";
    m.style.top = Math.max(6, Math.min(e.clientY, window.innerHeight - h - 6)) + "px";
    var fb = m.querySelector("button:not([hidden])");
    if (fb) fb.focus();
  });
  document.addEventListener("mousedown", function (e) {
    if (!$("#binMenu").hidden && !e.target.closest("#binMenu")) closeBinMenu();
  }, true);
  window.addEventListener("blur", closeBinMenu);
  $("#binMenu").addEventListener("click", function (e) {
    var b = e.target.closest("[data-bin-act]");
    if (!b || b.disabled || binAt < 0) return;
    closeBinMenu();
    var act = b.dataset.binAct, i = binAt;
    if (act === "link") linkOpen(i);
    else if (act === "push") pushOpen(i);
    else if (act === "remove") removeBinAt(i);
    else if (act === "unlink") {
      askYes("unlink", "Unlink <code>" + escapeHtml(bins[i].name) + "</code> from be.imported? mira forgets the push key " +
        "and what it last pushed. Nothing on the site or in the bin changes.", "unlink").then(function (yes) {
        if (!yes) return;
        api("/api/push/unlink", { bin: i }).then(function (j) {
          if (j.error) return status(j.error, true);
          status("unlinked " + bins[i].name); pushRefresh();
        });
      });
    }
  });

  var linkBin = -1;
  function linkOpen(i) {
    linkBin = i;
    var on = linked[bins[i].root];
    $("#linkWhere").textContent = bins[i].name + " - " + bins[i].root;
    $("#linkSite").value = on ? on.site : "https://be.imported.to";
    $("#linkKey").value = "";
    $("#linkErr").textContent = "";
    $("#linkDlg").hidden = false;
    (on ? $("#linkKey") : $("#linkSite")).focus();
  }
  function linkClose() { $("#linkDlg").hidden = true; $("#linkKey").value = ""; }
  function linkGo() {
    var i = linkBin;
    $("#linkErr").textContent = "checking the key with the site...";
    $("#linkOk").disabled = true;
    api("/api/push/link", { bin: i, site: $("#linkSite").value, key: $("#linkKey").value }).then(function (j) {
      $("#linkOk").disabled = false;
      if (j.error) { $("#linkErr").textContent = j.error; return; }
      linkClose();
      status("linked " + bins[i].name + " to " + j.user + " @ " + j.site + (j.can_publish ? "" : " (publishing is locked: " + j.why + ")"));
      pushRefresh();
    }, function () { $("#linkOk").disabled = false; $("#linkErr").textContent = "mira.ide didn't answer"; });
  }
  $("#linkOk").addEventListener("click", linkGo);
  $("#linkCancel").addEventListener("click", linkClose);
  $("#linkDlg").addEventListener("click", function (e) { if (e.target.id === "linkDlg") linkClose(); });
  ["#linkSite", "#linkKey"].forEach(function (s) { $(s).addEventListener("keydown", function (e) { if (e.key === "Enter") linkGo(); }); });

  var pushBin = -1, pushPlan = null, pushDone = false;
  function kb(n) { return n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB"; }
  function sideText(side) {
    if (!side) return "";
    if (side.gone) return "(not on the site)";
    if (side.text == null) return side.size != null ? "(picture, " + kb(side.size) + ")" : "";
    return side.text;
  }
  function sidesHtml(mine, site) {  // the two versions, lines that differ marked
    var a = sideText(mine).split("\n"), b = sideText(site).split("\n");
    function pre(lines, other) {
      return "<pre>" + lines.map(function (l, n) { var t = escapeHtml(l) || " "; return other[n] === l ? t : '<span class="dl">' + t + "</span>"; }).join("\n") + "</pre>";
    }
    return '<div class="mide-push-sides"><div><b>mine (this bin)</b>' + pre(a, b) + '</div><div><b>on the site</b>' + pre(b, a) + "</div></div>";
  }
  function pushGate() {  // a conflict is never skipped silently: each one needs an explicit choice
    var open = $$("#pushBody [data-cf]").some(function (n) { return !n.querySelector("input[type=radio]:checked"); });
    $("#pushOk").disabled = open;
    if (open) $("#pushErr").textContent = "pick keep the site's or use mine for each conflict first";
    else if (/^pick keep/.test($("#pushErr").textContent)) $("#pushErr").textContent = "";
  }
  $("#pushBody").addEventListener("change", function (e) { if (!pushDone && e.target.type === "radio") pushGate(); });
  function cfHtml(c, choose) {
    return '<div class="mide-push-cf" data-cf="' + escapeHtml(c.path) + '"><div class="mide-push-row"><span class="mide-push-tag is-conflict">conflict</span><code>' +
      escapeHtml(c.path) + '</code></div><div class="why">' + escapeHtml(c.why || "changed on the site since your last push") + "</div>" +
      '<div class="mide-push-cf-sides">loading both versions...</div>' +
      (choose ? '<div class="mide-push-pick"><label><input type="radio" name="cf-' + escapeHtml(c.path) + '" value="site"> keep the site\'s (skip this file)</label>' +
        '<label><input type="radio" name="cf-' + escapeHtml(c.path) + '" value="mine"> use mine (replace the site\'s)</label></div>' : "") + "</div>";
  }
  function fillSides(i, holder, c) {
    var box = holder.querySelector('[data-cf="' + CSS.escape(c.path) + '"] .mide-push-cf-sides');
    if (!box) return;
    if (c.mine && c.remote) { box.innerHTML = sidesHtml(c.mine, c.remote); return; }
    api("/api/push/conflict", { bin: i, path: c.path }).then(function (j) {
      box.innerHTML = j.error ? escapeHtml(j.error) : sidesHtml(j.mine, j.site);
    });
  }
  function pushOpen(i) {
    pushBin = i; pushPlan = null; pushDone = false;
    var b = bins[i];
    var dirty = (page && page.bin === i && pageDirty()) || (sheet && sheet.rel != null && sheet.bin === i && sheetDirty());
    $("#pushTitle").textContent = "push to be.imported";
    $("#pushWhere").textContent = b.name + (linked[b.root] ? "  ->  " + linked[b.root].user + " @ " + linked[b.root].site : "");
    $("#pushErr").textContent = dirty ? "the open file has unsaved typing: KEEP it first, or the site gets the kept version" : "";
    $("#pushOpts").hidden = false;
    $("#pushDeletes").checked = false; $("#pushDraft").checked = false;
    $("#pushOk").hidden = false; $("#pushOk").disabled = true; pushOkLabel();
    $("#pushCancel").textContent = "cancel";
    $("#pushBody").innerHTML = '<div class="mide-push-row">looking at the site...</div>';
    $("#pushDlg").hidden = false;
    pushLoad();
  }
  function pushOkLabel() { $("#pushOk").textContent = $("#pushDraft").checked ? "push as drafts" : "push & publish"; }
  $("#pushDraft").addEventListener("change", pushOkLabel);
  $("#pushDeletes").addEventListener("change", function () { if (!pushDone) pushLoad(); });
  function pushLoad() {
    var i = pushBin;
    $("#pushOk").disabled = true;
    api("/api/push/plan", { bin: i, deletes: $("#pushDeletes").checked }).then(function (j) {
      if (i !== pushBin || pushDone) return;
      if (j.error) { $("#pushBody").innerHTML = ""; $("#pushErr").textContent = j.error; return; }
      pushPlan = j;
      var send = j.files.filter(function (f) { return f.state === "new" || f.state === "changed" || f.state === "starter"; });
      var same = j.files.filter(function (f) { return f.state === "same"; });
      var cfs = j.files.filter(function (f) { return f.state === "conflict"; });
      var notLive = same.filter(function (f) { return f.pub === "changed" || f.pub === "never"; });
      var h = "";
      h += '<div class="mide-push-sec"><h5>to push (' + send.length + ")</h5>" + (send.map(function (f) {
        return '<label class="mide-push-row"><input type="checkbox" data-send="' + escapeHtml(f.path) + '" checked>' +
          '<span class="mide-push-tag' + (f.state === "new" || f.state === "starter" ? " is-new" : "") + '">' + (f.state === "starter" ? "replaces starter" : f.state) + "</span><code>" + escapeHtml(f.path) + "</code>" +
          (f.rel !== f.path ? ' <span class="n">from ' + escapeHtml(f.rel) + "</span>" : '<span class="n">' + kb(f.size) + "</span>") + "</label>";
      }).join("") || '<div class="mide-push-row mide-push-skip">nothing changed since the site\'s copy</div>') + "</div>";
      if (cfs.length) h += '<div class="mide-push-sec"><h5>conflicts (' + cfs.length + ")</h5>" +
        '<div class="mide-push-row mide-push-skip">these files are already on the site and were edited there: pick one for each, nothing is skipped until you choose</div>' + cfs.map(function (c) { return cfHtml(c, true); }).join("") + "</div>";
      if (j.deletes.length) h += '<div class="mide-push-sec"><h5>delete on the site (' + j.deletes.length + ")</h5>" + j.deletes.map(function (d) {
        return '<label class="mide-push-row"><input type="checkbox" data-del="' + escapeHtml(d.path) + '" checked><span class="mide-push-tag is-del">delete</span><code>' +
          escapeHtml(d.path) + '</code><span class="n">goes to the site\'s .trash</span></label>';
      }).join("") + "</div>";
      if (notLive.length) h += '<div class="mide-push-sec"><h5>already there, not live yet (' + notLive.length + ")</h5>" + notLive.map(function (f) {
        return '<div class="mide-push-row"><code>' + escapeHtml(f.path) + '</code><span class="n">published with this push</span></div>';
      }).join("") + "</div>";
      if (j.skipped.length) h += '<details class="mide-push-sec mide-push-skip"><summary>left at home (' + j.skipped.length + ")</summary>" + j.skipped.map(function (s) {
        return '<div class="mide-push-row"><code>' + escapeHtml(s.rel) + '</code><span class="n">' + escapeHtml(s.why) + "</span></div>";
      }).join("") + "</details>";
      h += '<div class="mide-push-row mide-push-skip">' + same.length + " file" + (same.length === 1 ? "" : "s") + " already the same on the site" +
        (j.can_publish ? "" : ' &middot; <b>publishing is locked on the site</b> (verify your email there): this push goes as drafts') + "</div>";
      $("#pushBody").innerHTML = h;
      cfs.forEach(function (c) { fillSides(i, $("#pushBody"), c); });
      if (!j.can_publish) { $("#pushDraft").checked = true; pushOkLabel(); }
      $("#pushOk").disabled = !(send.length || cfs.length || j.deletes.length || notLive.length);
      if (cfs.length) pushGate();
    }, function () { $("#pushErr").textContent = "mira.ide didn't answer"; });
  }
  function pushGo() {
    if (pushDone) return pushClose();
    var i = pushBin, body = $("#pushBody");
    var paths = $$("#pushBody [data-send]").filter(function (c) { return c.checked; }).map(function (c) { return c.dataset.send; });
    var force = [];
    $$("#pushBody [data-cf]").forEach(function (n) {
      var pick = n.querySelector("input[type=radio]:checked");
      if (pick && pick.value === "mine") { paths.push(n.dataset.cf); force.push(n.dataset.cf); }
    });
    (pushPlan ? pushPlan.files : []).forEach(function (f) {  // already there but not live: sent again (no write), so it publishes
      if (f.state === "same" && (f.pub === "changed" || f.pub === "never")) paths.push(f.path);
    });
    var dels = $$("#pushBody [data-del]").filter(function (c) { return c.checked; }).map(function (c) { return c.dataset.del; });
    var draft = $("#pushDraft").checked;
    $("#pushOk").disabled = true; $("#pushErr").textContent = draft ? "pushing..." : "pushing and publishing...";
    api("/api/push/run", { bin: i, paths: paths, force: force, deletes: dels, publish: !draft }).then(function (j) {
      $("#pushOk").disabled = false;
      if (j.error) { $("#pushErr").textContent = j.error; return; }
      pushDone = true;
      $("#pushOpts").hidden = true; $("#pushErr").textContent = j.publish_error ? "pushed, but not published: " + j.publish_error : "";
      $("#pushTitle").textContent = draft ? "pushed as drafts" : "pushed and published";
      var h = '<div class="mide-push-sec mide-push-done"><h5>done</h5>' +
        '<div class="mide-push-row">' + j.written.length + " written, " + j.unchanged.length + " already the same" +
        (j.deleted.length ? ", " + j.deleted.length + " deleted" : "") + (draft ? " (drafts: publish from the site when ready)" : ", " + j.published.length + " published") + "</div>" +
        '<div class="mide-push-row"><a href="' + escapeHtml(j.site_url) + '" target="_blank" rel="noopener">' + escapeHtml(j.site_url) + "</a></div></div>";
      if (j.conflicts.length) h += '<div class="mide-push-sec"><h5>not pushed: changed on the site meanwhile (' + j.conflicts.length + ")</h5>" +
        j.conflicts.map(function (c) { return cfHtml(c, false); }).join("") + "</div>";
      var bad = j.refused.concat(j.publish_skipped || []);
      if (bad.length) h += '<div class="mide-push-sec"><h5>the site said no (' + bad.length + ")</h5>" + bad.map(function (r) {
        return '<div class="mide-push-row"><code>' + escapeHtml(r.path) + '</code><span class="n">' + escapeHtml(r.error) + "</span></div>";
      }).join("") + "</div>";
      body.innerHTML = h;
      j.conflicts.forEach(function (c) { fillSides(i, body, c); });
      $("#pushOk").textContent = "close"; $("#pushCancel").textContent = "push again";
      status((draft ? "pushed " : "pushed and published ") + bins[i].name + ": " + j.written.length + " file" + (j.written.length === 1 ? "" : "s"),
        !!(j.conflicts.length || bad.length || j.publish_error));
    }, function () { $("#pushOk").disabled = false; $("#pushErr").textContent = "mira.ide didn't answer"; });
  }
  function pushClose() { $("#pushDlg").hidden = true; pushBin = -1; pushPlan = null; }
  $("#pushOk").addEventListener("click", pushGo);
  $("#pushCancel").addEventListener("click", function () { if (pushDone) pushOpen(pushBin); else pushClose(); });
  $("#pushDlg").addEventListener("click", function (e) { if (e.target.id === "pushDlg") pushClose(); });
  $("#pushBtn").addEventListener("click", function () { if (active >= 0) pushOpen(active); });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    if (!$("#binMenu").hidden) closeBinMenu();
    else if (!$("#linkDlg").hidden) linkClose();
    else if (!$("#pushDlg").hidden) pushClose();
  });

  // Inline Add Bin form (HIG: one consistent bronze toggle, inline form pushes content down)
  function setBinForm(open) {
    var form = $("#binForm"), btn = $("#binAdd");
    form.hidden = !open;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    var g = btn.querySelector(".rw-toggle-glyph");
    if (g) g.textContent = open ? "−" : "+";
    $("#binErr").textContent = "";
    if (open) {
      $("#binPath").focus();
    } else {
      $("#binPath").value = "";
      $("#binName").value = "";
    }
    reportDriveDirty();
  }
  $("#binAdd").addEventListener("click", function () {
    setBinForm($("#binForm").hidden);
  });
  $("#binCancel").addEventListener("click", function () { setBinForm(false); });
  function pickFolder() {
    var pw = window.pywebview && window.pywebview.api;
    if (pw && typeof pw.pick_folder === "function" && !window.__desk) {
      return Promise.resolve(pw.pick_folder()).then(function (p) { return { ok: true, path: p || "" }; });
    }
    return api("/api/pick-folder", {});
  }
  $("#binBrowse").addEventListener("click", function () {
    $("#binErr").textContent = "Opening folder picker…";
    pickFolder().then(function (j) {
      $("#binErr").textContent = j && j.path ? "" : "No folder picker available here. Type the full path instead.";
      if (j && j.path) { $("#binPath").value = j.path; reportDriveDirty(); }
    });
  });
  function addBin(e) {
    if (e && e.preventDefault) e.preventDefault();
    api("/api/bins/add", { root: $("#binPath").value, name: $("#binName").value }).then(function (j) {
      if (j.error) { $("#binErr").textContent = j.error; return; }
      setBinForm(false);
      var b = j.bins[j.index];
      try { localStorage.setItem(BIN_KEY, b.root); } catch (err) {}
      openDirs = {}; loadBins(b.root); status(j.note || "Added bin " + b.name, false, "success");
    });
  }
  $("#binForm").addEventListener("submit", addBin);
  ["#binPath", "#binName"].forEach(function (s) {
    $(s).addEventListener("input", reportDriveDirty);
  });

  // ---------- :root palette (ported from DEVOPS librarian.js) ----------
  var COAT_FONT_SUGGESTIONS = ['"Departure Mono", monospace', '"IBM Plex Mono", monospace', "Georgia, serif",
    "system-ui, sans-serif", "monospace", "serif", "sans-serif"];
  $("#coatFonts").innerHTML = COAT_FONT_SUGGESTIONS.map(function (f) { return '<option value="' + escapeHtml(f) + '">'; }).join("");

  function clamp01(n) { n = Number(n); if (isNaN(n)) return 1; if (n < 0) return 0; if (n > 1) return 1; return n; }
  function hexToPickerValue(hex) {
    var h = String(hex || "").replace(/^#/, "");
    if (h.length === 3 || h.length === 4) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    if (h.length === 8) h = h.slice(0, 6);
    if (h.length !== 6 || /[^0-9a-fA-F]/.test(h)) return "";
    return "#" + h.toLowerCase();
  }
  function hexAlphaPair(hex) {
    var h = String(hex || "").replace(/^#/, "");
    if (h.length === 4) return clamp01(parseInt(h[3] + h[3], 16) / 255);
    if (h.length === 8) return clamp01(parseInt(h.slice(6, 8), 16) / 255);
    return 1;
  }
  function parseRgbChannels(val) {
    var m = String(val || "").trim().match(/^rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)(?:\s*,\s*([0-9.]+))?\s*\)$/i);
    if (!m) return null;
    var c = function (x) { return Math.max(0, Math.min(255, Math.round(Number(x)))); };
    return { r: c(m[1]), g: c(m[2]), b: c(m[3]), a: m[4] != null && m[4] !== "" ? clamp01(Number(m[4])) : 1 };
  }
  function byte2(n) { var s = Math.max(0, Math.min(255, n | 0)).toString(16); return s.length === 1 ? "0" + s : s; }
  function rgbToHex(r, g, b) { return "#" + byte2(r) + byte2(g) + byte2(b); }
  function hexToRgb(hex) {
    var h = hexToPickerValue(hex).replace(/^#/, "");
    if (!h) return { r: 0, g: 0, b: 0 };
    return { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16), b: parseInt(h.slice(4, 6), 16) };
  }
  function parseRootColorValue(val) {
    var s = String(val || "").trim();
    var rgb = parseRgbChannels(s);
    if (rgb) return { kind: s.toLowerCase().indexOf("rgba") === 0 ? "rgba" : "rgb", hex: rgbToHex(rgb.r, rgb.g, rgb.b), alpha: rgb.a, display: s };
    var m = s.match(/#([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b/);
    if (!m || m[0] !== s) return null;
    var raw = m[0];
    return { kind: raw.length === 5 || raw.length === 9 ? "hex8" : "hex", hex: hexToPickerValue(raw), alpha: hexAlphaPair(raw), display: raw.toLowerCase() };
  }
  function formatRootColor(kind, hex, alpha) {
    alpha = clamp01(alpha);
    var rgb = hexToRgb(hex);
    if (kind === "rgba" || (kind === "rgb" && alpha < 1)) {
      var a = Math.round(alpha * 1000) / 1000;
      return "rgba(" + rgb.r + ", " + rgb.g + ", " + rgb.b + ", " + a + ")";
    }
    if (kind === "rgb") return "rgb(" + rgb.r + ", " + rgb.g + ", " + rgb.b + ")";
    if (kind === "hex8" || (kind === "hex" && alpha < 1)) return hexToPickerValue(hex) + byte2(Math.round(alpha * 255));
    return hexToPickerValue(hex);
  }
  function classifyRootVar(name, val) {
    if (parseRootColorValue(val)) return "color";
    if (/font|family|face/i.test(name)) return "font";
    if (/^-?[0-9.]+(px|rem|em|%|vh|vw|ch|pt)?$/.test(String(val).trim()) || /size|space|gap|pad|width|height|radius|line/i.test(name)) return "measure";
    return "text";
  }
  function rootBlock(cssText) {
    var m = /:root\s*\{/.exec(cssText);
    if (!m) return null;
    var start = m.index + m[0].length, depth = 1, i = start;
    for (; i < cssText.length && depth; i++) {
      if (cssText[i] === "{") depth++;
      else if (cssText[i] === "}") depth--;
    }
    return { open: m.index, start: start, end: i - 1 };
  }
  function parseRootAllVars(cssText) {
    var b = rootBlock(cssText);
    if (!b) return [];
    var body = cssText.slice(b.start, b.end), re = /(--[A-Za-z0-9-_]+)\s*:\s*([^;]+);/g, seen = {}, out = [], m;
    while ((m = re.exec(body))) {
      if (seen[m[1]]) continue;
      seen[m[1]] = 1;
      out.push({ name: m[1], value: m[2].trim() });
    }
    return out;
  }
  function rewriteRootVar(cssText, varName, newValue) {
    var b = rootBlock(cssText);
    if (!b) return ":root {\n  " + varName + ": " + newValue + ";\n}\n\n" + cssText;
    var body = cssText.slice(b.start, b.end);
    var re = new RegExp("(" + varName.replace(/[-]/g, "\\-") + "\\s*:\\s*)([^;]+)(;)");
    var nb = re.test(body) ? body.replace(re, function (_, a, __, c) { return a + newValue + c; })
      : body.replace(/\s*$/, "") + "\n  " + varName + ": " + newValue + ";\n";
    return cssText.slice(0, b.start) + nb + cssText.slice(b.end);
  }
  function setVar(name, value) {
    var sc = edCss.getScrollInfo();
    edCss.setValue(rewriteRootVar(edCss.getValue(), name, value));
    edCss.scrollTo(sc.left, sc.top);
  }
  function renderCoatPalette() {
    var el = $("#palette");
    if (!sheet) { el.innerHTML = '<div class="mide-empty">open a sheet first</div>'; return; }
    var vars = parseRootAllVars(edCss.getValue());
    if (!vars.length) {
      el.innerHTML = '<div class="mide-empty">no :root vars in this sheet<br><button class="librarian-store" data-pal="seed">+ seed :root palette</button></div>';
      return;
    }
    var groups = { color: [], font: [], measure: [], text: [] };
    vars.forEach(function (v) { groups[classifyRootVar(v.name, v.value)].push(v); });
    var title = { color: "root colors", font: "type / fonts", measure: "size / space", text: "other vars" };
    var html = "";
    ["color", "font", "measure", "text"].forEach(function (g) {
      if (!groups[g].length) return;
      html += '<div class="readme-coat-group"><div class="readme-coat-label">' + title[g] + "</div>";
      groups[g].forEach(function (v) {
        var n = escapeHtml(v.name);
        html += '<div class="readme-coat-row" data-var="' + n + '"><span class="readme-coat-name">' + n + "</span>";
        if (g === "color") {
          var c = parseRootColorValue(v.value);
          html += '<button type="button" class="readme-coat-swatch" data-k="swatch" data-kind="' + c.kind +
            '" style="--sw:' + c.hex + '" data-tip="Pick a color" aria-label="' + n + ' color" aria-haspopup="dialog"></button>' +
            '<input type="text" data-k="hextext" class="readme-coat-hex" spellcheck="false" value="' + escapeHtml(c.display) + '">';
        } else {
          html += '<input type="text" data-k="text" value="' + escapeHtml(v.value) + '"' + (g === "font" ? ' list="coatFonts"' : "") + ">";
        }
        html += "</div>";
      });
      html += "</div>";
    });
    html += '<div class="readme-coat-adds"><button class="librarian-store" data-pal="color">+ color</button>' +
      '<button class="librarian-store" data-pal="type">+ type var</button></div>';
    el.innerHTML = html;
  }
  $("#palette").addEventListener("input", function (e) {
    var row = e.target.closest("[data-var]");
    if (!row) return;
    var name = row.getAttribute("data-var"), k = e.target.getAttribute("data-k");
    if (k === "text") return setVar(name, e.target.value);
    if (k === "hextext") {
      var parsed = parseRootColorValue(e.target.value);
      if (!parsed) return;
      var swIn = row.querySelector(".readme-coat-swatch");
      if (swIn) { swIn.style.setProperty("--sw", parsed.hex); swIn.setAttribute("data-kind", parsed.kind); }
      return setVar(name, e.target.value.trim());
    }
  });
  $("#palette").addEventListener("change", function (e) {
    if (e.target && e.target.closest && e.target.closest(".cp, .cp-pop")) return;
    renderCoatPalette();
  });
  $("#palette").addEventListener("click", function (e) {
    var sw = e.target.closest(".readme-coat-swatch");
    if (sw && window.ColorPick) {
      var row = sw.closest("[data-var]");
      if (!row) return;
      var name = row.getAttribute("data-var");
      var txt = row.querySelector('[data-k="hextext"]');
      var kind = sw.getAttribute("data-kind") || "hex";
      ColorPick.openPopover(sw, {
        value: (txt && txt.value) || sw.style.getPropertyValue("--sw") || "#808080",  // skin-lint: data (her sheet's colors)
        onInput: function (col) {
          var val = formatRootColor(kind, col.hex, col.a);
          if (txt) txt.value = val;
          sw.style.setProperty("--sw", hexToPickerValue(col.hex) || col.hex);
          setVar(name, val);
        },
        saved: {
          load: function () {
            return fetch("/api/colorpick/favorites", { cache: "no-store" })
              .then(function (res) { return res.ok ? res.json() : { colors: [] }; })
              .catch(function () { return { colors: [] }; });
          }
        }
      });
      return;
    }
    var b = e.target.closest("[data-pal]");
    if (!b) return;
    var what = b.getAttribute("data-pal"), t = edCss.getValue();
    if (what === "seed") {
      var seed = [["--bg", "#101418"], ["--ink", "#e8e6e1"], ["--accent", "#6f9bff"], ["--accent-2", "#f0d67a"], ["--lamp", "#ffd27a"],  // skin-lint: data (her sheet's colors)
        ["--font", '"Departure Mono", monospace'], ["--font-head", '"Departure Mono", monospace'], ["--font-mono", '"Departure Mono", monospace'],
        ["--font-size", "16px"], ["--line-height", "1.5"]];
      seed.forEach(function (p) { t = rewriteRootVar(t, p[0], p[1]); });
      edCss.setValue(t);
    } else {
      RW.prompt({
        title: what === "color" ? "Add color variable" : "Add type variable",
        message: "Enter a CSS custom property name starting with --",
        label: "Variable name",
        value: "--",
        ok: "Add"
      }).then(function (n) {
        if (!n || !/^--[A-Za-z0-9-_]+$/.test(n)) return;
        setVar(n, what === "color" ? "#808080" : '"Departure Mono", monospace');
        renderCoatPalette();
      });
      return;
    }
    renderCoatPalette();
  });

  // ---------- preview: the open page as DEVOPS paints it (server: preview.py) ----------
  // The editor posts its text; the server keeps that paint and the preview window pulls it.
  // The button paints and opens (or brings up) the window. While the window is watching,
  // edits re-paint after a short pause. In the Deck Host it is a sidecar window
  // (pywebview new_window); in a browser it is a sized window.open.
  var pvOn = false, pvTimer = 0, pvAt = 0;
  try {
    var pvCh = new BroadcastChannel("mide-preview");
    pvCh.onmessage = function (ev) {
      var m = ev && ev.data;
      if (!m || m.op !== "open" || m.bin == null || !m.rel) return;
      if (!bins[m.bin]) return;
      openPage(m.bin, bins[m.bin].name, m.rel, true);
    };
  } catch (e) {}
  function pvMark() { $("#pvBtn").classList.toggle("is-live", pvOn); $("#pvBtn").setAttribute("aria-pressed", pvOn ? "true" : "false"); }
  function pvPaint() {
    if (!page) return Promise.resolve(null);
    var at = page;
    return api("/api/preview", { bin: at.bin, rel: at.rel, headers: edHdr.getValue(), markdown: edMd.getValue() }).then(function (j) {
      if (j.error) { status("preview: " + j.error, true); return null; }
      var u = j.unfilled || [];
      if (j.minted) { status("preview painted - made " + j.minted + " in the styles drawer"); return j; }
      status(u.length ? "preview: " + u.length + " DEVOPS-only token" + (u.length > 1 ? "s" : "") + " shown as-is (" +
        u.slice(0, 4).join(", ") + (u.length > 4 ? ", ..." : "") + ")" : "preview painted");
      return j;
    });
  }
  function pvSoon() {
    if (!pvOn || !page) return;
    clearTimeout(pvTimer);
    pvTimer = setTimeout(function () {
      pvPaint().then(function (j) { if (j && !j.watching && Date.now() - pvAt > 6000) { pvOn = false; pvMark(); } });
    }, 450);
  }
  function pvBlank() { pvOn = false; pvMark(); }
  function pvWindow() {
    var pw = window.pywebview && window.pywebview.api;
    if (pw && typeof pw.new_window === "function") {
      return Promise.resolve(pw.new_window("/preview", 1040, 780, 0, 0, "MIRA preview", "mira-preview")).then(function (r) {
        return r === "ok";
      });
    }
    var w = Math.min(1100, screen.availWidth - 80), h = Math.min(820, screen.availHeight - 80);
    var win = window.open("/preview", "mide-preview", "popup=yes,width=" + w + ",height=" + h +
      ",left=" + Math.max(0, screen.availWidth - w - 40) + ",top=40,resizable=yes,scrollbars=yes");
    if (win === window) return Promise.resolve(false);  // never navigate this tab
    if (win) win.focus();
    return Promise.resolve(!!win);
  }
  $("#pvBtn").addEventListener("click", function () {
    if (!page) return status("open a page to preview it", true);
    var opening = pvWindow();  // must run in this click, or the IDE tab may navigate
    pvPaint().then(function (j) {
      if (!j) return;
      return opening.then(function (ok) {
        if (!ok) return status("the preview window did not open", true);
        pvOn = true; pvAt = Date.now(); pvMark();
      });
    });
  });
  [edHdr, edMd].forEach(function (e) { e.on("change", pvSoon); });
  // css face (typing or the vars palette): send the sheet text so the preview window swaps that
  // sheet live; text equal to the kept file is sent as null = use the file on disk.
  var shTimer = 0;
  function sheetSoon() {
    if (!sheet) return;
    clearTimeout(shTimer);
    shTimer = setTimeout(function () {
      if (!sheet) return;
      var t = edCss.getValue();
      api("/api/pv-sheet", sheetReq({ text: t === sheet.clean ? null : t }));
    }, 250);
  }
  edCss.on("change", sheetSoon);

  // ---------- boot ----------
  setCoatTab((function () { try { return localStorage.getItem("pocketgo.coat.tab"); } catch (e) { return null; } })());
  setFace((function () { try { return localStorage.getItem("mide.face"); } catch (e) { return null; } })());
  setRail(narrowRail.matches ? false : savedRailOpen());
  loadBins((function () { try { return localStorage.getItem("mide.bin"); } catch (e) { return null; } })());
  // ---------- Rosewood Keyboard Shortcuts ----------
  document.addEventListener("keydown", function (e) {
    var mod = e.ctrlKey || e.metaKey;
    var tag = (e.target && e.target.tagName || "").toLowerCase();
    var inInput = tag === "input" || tag === "textarea" || tag === "select" || (e.target && e.target.isContentEditable);
    if (mod && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "b") {
      e.preventDefault(); setRail(!railOpen()); return;
    }
    if (mod && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (!railOpen()) setRail(true);
      $("#railSearch").focus(); $("#railSearch").select();
      return;
    }
    if (mod && !e.shiftKey && !e.altKey && e.key === "1") { e.preventDefault(); setFace("page"); return; }
    if (mod && !e.shiftKey && !e.altKey && e.key === "2") { e.preventDefault(); setFace("css"); return; }
    if (mod && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "o") { e.preventDefault(); openPicker(); return; }
    if (mod && e.shiftKey && !e.altKey && e.key.toLowerCase() === "p") { e.preventDefault(); pvWindow(); return; }
    if (mod && e.key === "/") { e.preventDefault(); RW.showShortcuts(); return; }
    if (!mod && !e.altKey && e.key === "?" && !inInput) { e.preventDefault(); RW.showShortcuts(); return; }
    if (e.key === "F2" && !inInput) {
      var sel = $("#tree .it.on[data-rel]");
      if (sel && active >= 0) {
        e.preventDefault();
        var r = sel.dataset.rel, k = sel.dataset.kind;
        fsRename({ rel: r, kind: k, dir: k === "dir" ? r : parentOf(r), name: baseOf(r) });
      }
      return;
    }
    if (e.key === "Escape" && !$("#binForm").hidden) { setBinForm(false); }
  });
  // Rosewood keeps saved window sizes when the desktop shrinks. On a narrow desktop,
  // use the host's existing maximize action so this editor stays fully visible.
  if (window.parent !== window && window.IntersectionObserver) {
    var hostMaximized = null;
    var autoMaximized = false;
    var waitingForMax = false;
    var lastVisible = null;
    window.addEventListener("message", function (e) {
      var de = window.__DESK_EMBED, d = e.data;
      if (!de || e.source !== window.parent || !d || d.desk !== "cc.srf" || d.t !== "state") return;
      try { if (de.desk && de.desk !== "null" && e.origin !== de.desk) return; } catch (err) { return; }
      hostMaximized = !!d.max;
      waitingForMax = false;
    });
    function fitHostedWindow() {
      var de = window.__DESK_EMBED;
      if (!de || typeof de.post !== "function" || waitingForMax) return;
      if (autoMaximized) {
        if (window.innerWidth > 720) {
          autoMaximized = false;
          if (hostMaximized) { waitingForMax = true; de.post("max", {}); }
        }
        return;
      }
      if (!lastVisible || hostMaximized === true) return;
      var visibleW = lastVisible.width;
      var clipped = visibleW > 0 && visibleW < lastVisible.fullWidth - 8;
      if (clipped && visibleW <= 720) {
        autoMaximized = true;
        waitingForMax = true;
        de.post("max", {});
      }
    }
    var visibilitySteps = [];
    for (var vi = 0; vi <= 100; vi++) visibilitySteps.push(vi / 100);
    new IntersectionObserver(function (entries) {
      var en = entries[entries.length - 1];
      if (!en || !en.isIntersecting) return;
      lastVisible = { width: en.intersectionRect.width, fullWidth: en.boundingClientRect.width };
      fitHostedWindow();
    }, { threshold: visibilitySteps }).observe(document.body);
    window.addEventListener("resize", function () { setTimeout(fitHostedWindow, 0); });
  }

  reportDriveDirty();
  window.addEventListener("beforeunload", function (e) { if (pageDirty() || sheetDirty()) { e.preventDefault(); e.returnValue = ""; } });
})();
