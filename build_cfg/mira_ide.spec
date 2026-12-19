# PyInstaller spec: Mira.IDE.exe (windowed, one-folder). Build: build_cfg\build.ps1 (do not run by hand).
# Same shape as Deck Host's build_cfg\deck_host.spec. The exe opens Mira in a DECK HOST window: the real
# Maker_CC\ROM_DECK\shell\deck_host.py is frozen in (pywebview + WebView2) and runs in-process, so no browser, no extra Python. Output goes to --distpath / --workpath (<build output>\Mira.IDE\...).
# Ships only code and static files. Never bins.yaml, mypi.yaml, lan.local, push keys, or the maker's .mypi styles.
import os, re, shutil
from PyInstaller.config import CONF
from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
                                                 StringStruct, VarFileInfo, VarStruct)

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))                  # MIRA-IDE
SYS = os.path.join(ROOT, "prod", "mira_sys")
SKY = os.environ.get("MIRA_SKY_LIB") or os.path.abspath(os.path.join(ROOT, "..", "..", ".mypi", "libs", "sky"))
CLR = os.environ.get("MIRA_COLORPICK_LIB") or os.path.abspath(os.path.join(ROOT, "..", "..", ".mypi", "libs", "colorpick"))
DECK = os.environ.get("MIRA_DECK_SHELL") or os.path.abspath(os.path.join(ROOT, "..", "..", "Maker_CC", "ROM_DECK", "shell"))  # deck_host.py + its caption files
if not os.path.isfile(os.path.join(DECK, "deck_host.py")):
    raise SystemExit("Deck Host source not found: " + DECK + " (set MIRA_DECK_SHELL to Maker_CC\\ROM_DECK\\shell)")
ICON = os.path.join(SPECPATH, "icon", "mira-ide.ico")
VERSION = open(os.path.join(SPECPATH, "VERSION"), encoding="utf-8").read().strip()

STAGE = os.path.join(CONF["workpath"], "stage")                               # transformed copies live in the work folder
shutil.rmtree(STAGE, ignore_errors=True)
os.makedirs(STAGE)

# index.html ships with the push-key field's example text neutral (the real field takes a key from the user's own account)
html = open(os.path.join(SYS, "index.html"), encoding="utf-8").read()
html = html.replace('placeholder="bip_..."', 'placeholder="paste your push key"')
with open(os.path.join(STAGE, "index.html"), "w", encoding="utf-8", newline="\n") as f:
    f.write(html)

# css + bundled skins: ship staged copies with Windows disk paths cut out of comments
# (a maker path in a CSS comment, or a compile path, must not ship to a stranger)
scrub = re.compile('[A-Za-z]:\\\\[^\\s)\\"\']+')
shutil.copytree(os.path.join(SYS, "css"), os.path.join(STAGE, "css"), ignore=shutil.ignore_patterns("__pycache__"))
for name in os.listdir(os.path.join(STAGE, "css")):
    fp = os.path.join(STAGE, "css", name)
    txt = open(fp, encoding="utf-8").read()
    with open(fp, "w", encoding="utf-8", newline="\n") as f:
        f.write(scrub.sub("", txt))
shutil.copytree(os.path.join(SYS, "skins"), os.path.join(STAGE, "skins"), ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
for dirpath, _, files in os.walk(os.path.join(STAGE, "skins")):
    for name in files:
        if name.lower().endswith((".css", ".js", ".py", ".manifest", ".md", ".txt")):
            fp = os.path.join(dirpath, name)
            txt = open(fp, encoding="utf-8").read()
            with open(fp, "w", encoding="utf-8", newline="\n") as f:
                f.write(scrub.sub("", txt))

# Windows version resource (Details tab of the exe)
nums = tuple((int(x) for x in re.findall(r"\d+", VERSION)[:3])) + (0,) * (3 - len(re.findall(r"\d+", VERSION)[:3])) + (0,)
vi = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("FileDescription", "Mira.IDE"), StringStruct("ProductName", "Mira.IDE"),
        StringStruct("ProductVersion", VERSION), StringStruct("FileVersion", VERSION),
        StringStruct("InternalName", "Mira.IDE"), StringStruct("OriginalFilename", "Mira.IDE.exe")])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])
VERFILE = os.path.join(STAGE, "version_info.txt")
with open(VERFILE, "w", encoding="utf-8", newline="\n") as f:
    f.write(str(vi))

datas = [
    (os.path.join(STAGE, "index.html"), "."),
    (os.path.join(SYS, "app.js"), "."), (os.path.join(SYS, "base.css"), "."),
    (os.path.join(SYS, "preview.html"), "."), (os.path.join(SYS, "pick_folder.ps1"), "."),
    (os.path.join(STAGE, "css"), "css"), (os.path.join(SYS, "fonts"), "fonts"), (os.path.join(SYS, "vendor"), "vendor"),
    (os.path.join(SKY, "sky-read.css"), "."),                          # sky.READ_SHEET sits beside sky.py
    (os.path.join(CLR, "colorpick.js"), "colorpick"), (os.path.join(CLR, "colorpick.css"), "colorpick"),
    (os.path.join(CLR, "colorpick-bind.js"), "colorpick"), (os.path.join(CLR, "palettes"), "colorpick/palettes"),
    (os.path.join(SPECPATH, "VERSION"), "."), (ICON, "."),
    (os.path.join(STAGE, "skins"), "skins"),  # DEX_DARK, DEX_LIGHT, POCKET WWW + dsc-load.js (default theme, no Deck Host required)

    # Deck Host's window files, the same four deck_host.spec ships (found by deck_host.py next to itself in the bundle)
    (os.path.join(DECK, "caption.js"), "."), (os.path.join(DECK, "go_out_chrome.js"), "."),
    (os.path.join(DECK, "launcher.html"), "."), (os.path.join(DECK, "themes"), "themes"),
]
a = Analysis([os.path.join(SPECPATH, "mira_ide_launcher.py")], pathex=[SYS, SKY, DECK, os.path.join(SYS, "skins")], datas=datas,
             hiddenimports=["server", "push", "lan_gate", "colorpick_favs", "sky", "deck_host", "rom_restart", "webview", "dsc_serve"],
             excludes=["preview", "tkinter", "unittest", "pydoc_data"])  # preview.py is replaced by the bundled sky module
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Mira.IDE", console=False, icon=ICON, version=VERFILE)
coll = COLLECT(exe, a.binaries, a.datas, name="Mira.IDE")
# ship a short README beside the exe (source: build_cfg\README.dist.txt; LF, no BOM)
dst = os.path.join(CONF["distpath"], "Mira.IDE")
txt = open(os.path.join(SPECPATH, "README.dist.txt"), encoding="utf-8").read().replace("{{VERSION}}", VERSION)
with open(os.path.join(dst, "README.txt"), "w", encoding="utf-8", newline="\n") as f:
    f.write(txt)