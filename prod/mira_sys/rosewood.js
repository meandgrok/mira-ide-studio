/* miraIDE · Rosewood OS shared UI helpers (tooltips, toast bus, modals, shortcuts, icons) */
(function () {
  "use strict";

  var SPRITE = "/assets/rosewood-action-icons-sprite.svg";

  var EXTRA_ICONS = {
    "rail": '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M9.5 4.5v15"/>',
    "search": '<circle cx="10.75" cy="10.75" r="6.25"/><path d="m15.5 15.5 4.5 4.5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "folder": '<path d="M3.5 17.5V7a2 2 0 0 1 2-2h3.8l2 2.2h6.2a2 2 0 0 1 2 2v8.3a2 2 0 0 1-2 2h-12a2 2 0 0 1-2-2Z"/>',
    "file": '<path d="M6.5 3.5h7.5L18.5 8v12.5a1.5 1.5 0 0 1-1.5 1.5h-10a1.5 1.5 0 0 1-1.5-1.5V5a1.5 1.5 0 0 1 1.5-1.5Z"/><path d="M13.5 3.5V8.5h5"/>',
    "preview": '<path d="M2.8 12S6.2 5.8 12 5.8 21.2 12 21.2 12 17.8 18.2 12 18.2 2.8 12 2.8 12Z"/><circle cx="12" cy="12" r="2.8"/>',
    "push": '<path d="M12 16V5"/><path d="m7.5 9.5 4.5-4.5 4.5 4.5"/><path d="M4.5 19h15"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "unlink": '<path d="m18.8 12.2 1.1-1.1a4 4 0 0 0-5.7-5.7l-1.1 1.1"/><path d="m5.2 11.8-1.1 1.1a4 4 0 0 0 5.7 5.7l1.1-1.1"/><path d="m4 4 16 16"/>',
    "trash": '<path d="M4.5 6.5h15"/><path d="M9.5 6.5V4.8a1.3 1.3 0 0 1 1.3-1.3h2.4a1.3 1.3 0 0 1 1.3 1.3v1.7"/><path d="M6.5 6.5 7.4 19a1.8 1.8 0 0 0 1.8 1.6h5.6a1.8 1.8 0 0 0 1.8-1.6l.9-12.5"/>',
    "keyboard": '<rect x="3" y="6" width="18" height="12" rx="2.5"/><path d="M7 10h.01M10.3 10h.01M13.7 10h.01M17 10h.01M8 14h8"/>',
    "help": '<circle cx="12" cy="12" r="8.5"/><path d="M9.5 9.5a2.6 2.6 0 0 1 5 .9c0 1.8-2.5 2.1-2.5 3.6"/><path d="M12 17.2h.01"/>',
    "palette": '<circle cx="12" cy="12" r="8.5"/><circle cx="8.5" cy="10" r="1.1" fill="currentColor" stroke="none"/><circle cx="12" cy="8" r="1.1" fill="currentColor" stroke="none"/><circle cx="15.5" cy="10" r="1.1" fill="currentColor" stroke="none"/><circle cx="15" cy="14" r="1.1" fill="currentColor" stroke="none"/>',
    "shell": '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9.5h17"/><path d="M8.5 14.5h7"/>',
    "sheet": '<path d="M4.5 6.5h15M4.5 12h15M4.5 17.5h10"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>'
  };

  function spriteIcon(name, cls) {
    var c = cls || "rw-ic";
    if (EXTRA_ICONS[name]) {
      return '<svg class="' + c + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + EXTRA_ICONS[name] + '</svg>';
    }
    return '<svg class="' + c + '" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="' + SPRITE + '#rw-ic-' + name + '"/></svg>';
  }

  function isHosted() {
    try { return !!(window.__DESK_EMBED || (window.parent && window.parent !== window)); }
    catch (e) { return true; }
  }

  // ---------- Unified Toast Bus ----------
  var toastEl = null;
  var toastTimer = 0;

  function toast(message, kind) {
    var text = String(message || "").trim();
    if (!text) return;
    var k = kind || "info";
    if (isHosted()) {
      try {
        window.parent.postMessage({
          type: "rosewood:toast",
          message: text,
          kind: k,
          rom: "mira.ide",
          source: "miraIDE"
        }, "*");
      } catch (e) {}
      return;
    }
    if (!toastEl) {
      toastEl = document.createElement("div");
      toastEl.className = "rw-toast";
      toastEl.setAttribute("role", "status");
      toastEl.setAttribute("aria-live", "polite");
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = text;
    toastEl.setAttribute("data-kind", k);
    toastEl.classList.add("is-show");
    clearTimeout(toastTimer);
    var ms = (k === "warn" || k === "error") ? 5200 : 3600;
    toastTimer = setTimeout(function () {
      if (toastEl) toastEl.classList.remove("is-show");
    }, ms);
  }

  // ---------- Custom Rosewood Tooltip Engine (zero native title=) ----------
  var tipEl = null;
  var tipTarget = null;
  var tipTimer = 0;

  function ensureTip() {
    if (!tipEl) {
      tipEl = document.createElement("div");
      tipEl.className = "rw-tooltip";
      tipEl.setAttribute("role", "tooltip");
      tipEl.hidden = true;
      document.body.appendChild(tipEl);
    }
    return tipEl;
  }

  function hideTip() {
    clearTimeout(tipTimer);
    tipTarget = null;
    if (tipEl) {
      tipEl.classList.remove("is-show");
      tipEl.hidden = true;
    }
  }

  function showTipFor(el) {
    if (!el || !el.isConnected) return hideTip();
    var text = el.getAttribute("data-tip");
    if (!text) return hideTip();
    var key = el.getAttribute("data-key") || "";
    var t = ensureTip();
    t.innerHTML = "";
    var span = document.createElement("span");
    span.className = "rw-tooltip-txt";
    span.textContent = text;
    t.appendChild(span);
    if (key) {
      var kbd = document.createElement("kbd");
      kbd.className = "rw-tooltip-key";
      kbd.textContent = key;
      t.appendChild(kbd);
    }
    t.hidden = false;
    t.classList.add("is-show");
    var r = el.getBoundingClientRect();
    var tw = t.offsetWidth, th = t.offsetHeight;
    var left = r.left + (r.width - tw) / 2;
    left = Math.max(8, Math.min(window.innerWidth - tw - 8, left));
    var top = r.bottom + 8;
    if (top + th > window.innerHeight - 8) top = r.top - th - 8;
    top = Math.max(8, top);
    t.style.left = Math.round(left) + "px";
    t.style.top = Math.round(top) + "px";
  }

  function setTip(el, text, key) {
    if (!el) return;
    if (text) el.setAttribute("data-tip", text);
    else el.removeAttribute("data-tip");
    if (key !== undefined) {
      if (key) el.setAttribute("data-key", key);
      else el.removeAttribute("data-key");
    }
    if (tipTarget === el && tipEl && !tipEl.hidden) showTipFor(el);
  }

  document.addEventListener("pointerover", function (e) {
    var el = e.target && e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!el) return;
    if (el === tipTarget) return;
    hideTip();
    tipTarget = el;
    tipTimer = setTimeout(function () { showTipFor(el); }, 360);
  });
  document.addEventListener("pointerout", function (e) {
    if (!tipTarget) return;
    var rel = e.relatedTarget;
    if (rel && rel.closest && rel.closest("[data-tip]") === tipTarget) return;
    hideTip();
  });
  document.addEventListener("pointerdown", hideTip);
  document.addEventListener("keydown", hideTip);
  window.addEventListener("blur", hideTip);

  // ---------- Custom Rosewood Modal (confirm / prompt / alert) ----------
  var modalEl = null;
  var modalResolve = null;

  function closeModal(val) {
    if (modalEl) modalEl.hidden = true;
    var r = modalResolve;
    modalResolve = null;
    if (r) r(val);
  }

  function ensureModal() {
    if (modalEl) return modalEl;
    modalEl = document.createElement("div");
    modalEl.className = "mide-modal rw-modal";
    modalEl.id = "rwModal";
    modalEl.hidden = true;
    modalEl.innerHTML =
      '<div class="librarian-modal-card rw-modal-card" role="dialog" aria-modal="true" aria-labelledby="rwModalTitle">' +
        '<strong id="rwModalTitle"></strong>' +
        '<div class="mide-ask-text" id="rwModalMsg"></div>' +
        '<label class="mide-field" id="rwModalField" hidden><span id="rwModalLabel"></span><input id="rwModalInput" spellcheck="true" autocomplete="off"></label>' +
        '<div class="librarian-modal-actions">' +
          '<button type="button" class="rw-btn-quiet" id="rwModalCancel">Cancel</button>' +
          '<button type="button" class="rw-btn-primary" id="rwModalOk">OK</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(modalEl);
    modalEl.addEventListener("click", function (e) { if (e.target === modalEl) closeModal(null); });
    modalEl.querySelector("#rwModalCancel").addEventListener("click", function () { closeModal(null); });
    modalEl.querySelector("#rwModalOk").addEventListener("click", function () {
      var fld = modalEl.querySelector("#rwModalField");
      if (!fld.hidden) closeModal(modalEl.querySelector("#rwModalInput").value.trim());
      else closeModal(true);
    });
    modalEl.querySelector("#rwModalInput").addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); closeModal(this.value.trim()); }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && modalEl && !modalEl.hidden) { e.preventDefault(); closeModal(null); }
    });
    return modalEl;
  }

  function confirmModal(opts) {
    var m = ensureModal();
    opts = opts || {};
    m.querySelector("#rwModalTitle").textContent = opts.title || "Confirm";
    m.querySelector("#rwModalMsg").textContent = opts.message || "";
    m.querySelector("#rwModalField").hidden = true;
    var cancelBtn = m.querySelector("#rwModalCancel");
    cancelBtn.hidden = false;
    cancelBtn.textContent = opts.cancel || "Cancel";
    var okBtn = m.querySelector("#rwModalOk");
    okBtn.textContent = opts.ok || "Continue";
    okBtn.className = opts.danger ? "rw-btn-danger" : "rw-btn-primary";
    m.hidden = false;
    cancelBtn.focus();
    return new Promise(function (res) { modalResolve = function (v) { res(v === true); }; });
  }

  function promptModal(opts) {
    var m = ensureModal();
    opts = opts || {};
    m.querySelector("#rwModalTitle").textContent = opts.title || "Enter value";
    m.querySelector("#rwModalMsg").textContent = opts.message || "";
    var fld = m.querySelector("#rwModalField");
    fld.hidden = false;
    m.querySelector("#rwModalLabel").textContent = opts.label || "Name";
    var inp = m.querySelector("#rwModalInput");
    inp.value = opts.value || "";
    inp.placeholder = opts.placeholder || "";
    var cancelBtn = m.querySelector("#rwModalCancel");
    cancelBtn.hidden = false;
    cancelBtn.textContent = opts.cancel || "Cancel";
    var okBtn = m.querySelector("#rwModalOk");
    okBtn.textContent = opts.ok || "Save";
    okBtn.className = "rw-btn-primary";
    m.hidden = false;
    inp.focus();
    inp.setSelectionRange(inp.value.length, inp.value.length);
    return new Promise(function (res) { modalResolve = res; });
  }

  function alertModal(opts) {
    var m = ensureModal();
    opts = opts || {};
    m.querySelector("#rwModalTitle").textContent = opts.title || "Notice";
    m.querySelector("#rwModalMsg").textContent = opts.message || "";
    m.querySelector("#rwModalField").hidden = true;
    m.querySelector("#rwModalCancel").hidden = true;
    var okBtn = m.querySelector("#rwModalOk");
    okBtn.textContent = opts.ok || "Done";
    okBtn.className = "rw-btn-primary";
    m.hidden = false;
    okBtn.focus();
    return new Promise(function (res) { modalResolve = function () { res(); }; });
  }

  // ---------- Keyboard Shortcuts Modal ----------
  var scEl = null;
  var SHORTCUTS = [
    ["Save (KEEP)", "Ctrl+S"],
    ["Show or hide bins rail", "Ctrl+B"],
    ["Search files in active bin", "Ctrl+K"],
    ["Switch to Page face", "Ctrl+1"],
    ["Switch to CSS face", "Ctrl+2"],
    ["Open shared stylesheet", "Ctrl+O"],
    ["Open or refresh Preview", "Ctrl+Shift+P"],
    ["Rename selected file or folder", "F2"],
    ["CSS variable autocomplete", "Ctrl+Space"],
    ["Keyboard shortcuts", "? or Ctrl+/"],
    ["Close menu or dialog", "Esc"]
  ];

  function showShortcuts() {
    if (!scEl) {
      scEl = document.createElement("div");
      scEl.className = "mide-modal rw-modal";
      scEl.id = "shortcutsDlg";
      scEl.hidden = true;
      var rows = SHORTCUTS.map(function (r) {
        return '<div class="rw-sc-row"><span>' + r[0] + '</span><kbd>' + r[1] + '</kbd></div>';
      }).join("");
      scEl.innerHTML =
        '<div class="librarian-modal-card rw-sc-card" role="dialog" aria-modal="true" aria-labelledby="rwScTitle">' +
          '<strong id="rwScTitle">Keyboard shortcuts</strong>' +
          '<div class="rw-sc-list">' + rows + '</div>' +
          '<div class="librarian-modal-actions">' +
            '<button type="button" class="rw-btn-primary" id="rwScClose">Done</button>' +
          '</div>' +
        '</div>';
      document.body.appendChild(scEl);
      scEl.addEventListener("click", function (e) { if (e.target === scEl) scEl.hidden = true; });
      scEl.querySelector("#rwScClose").addEventListener("click", function () { scEl.hidden = true; });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && scEl && !scEl.hidden) { e.preventDefault(); scEl.hidden = true; }
      });
    }
    scEl.hidden = false;
    scEl.querySelector("#rwScClose").focus();
  }

  window.RosewoodModal = { confirm: confirmModal, prompt: promptModal, alert: alertModal };
  window.RosewoodToast = { show: function (msg, opts) { toast(msg, opts && opts.kind); } };
  window.RW = {
    icon: spriteIcon,
    toast: toast,
    setTip: setTip,
    hideTip: hideTip,
    confirm: confirmModal,
    prompt: promptModal,
    alert: alertModal,
    showShortcuts: showShortcuts,
    isHosted: isHosted
  };
})();
