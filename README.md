![miraIDE](header.png)

# miraIDE

**Early-stage production — runs.**

By Dani and Grok · ALICE_BOX ([alicebox.io](https://alicebox.io), [dani@alicebox.io](mailto:dani@alicebox.io)), shared as part of [me & grok](https://github.com/meandgrok).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/miraide-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/miraide-light.png">
  <img alt="miraIDE editing the Evening Tea poem in the Moonpetal Tea House project folder." src="docs/screenshots/miraide-light.png" width="100%">
</picture>

## What MIRA IDE is

MIRA IDE (`mira.ide`) is a standalone local studio for the pages and shared styles of Pocket ROMs and small sites. It runs as a local server on `127.0.0.1` and opens in your browser. There is no build step, no CDN and no runtime dependency beyond the Python standard library.

It has two faces in one editor:

- **Page**: the YAML page header plus the markdown (or Sky page) of one page, with syntax colors for tokens, dress, links and tags.
- **CSS**: one sheet from the shared styles drawer, with **css** and **vars** tabs. The vars tab is the sheet's `:root` palette (colors, type, sizes and other values) and edits the sheet text in place, with a built-in color picker.

A live **preview** window paints the open page, including unsaved text, the way it will be published: page fields from the headers, folder shells and subshells, the environment ("coat") sheet, and a bin's own site sheets. Edits re-paint the preview while it is open.

Pages live in **bins**: folders you pick and see in the left rail, each with a file tree, new file / new folder / rename / delete (delete moves items to a `.trash` folder inside the bin, nothing is erased). KEEP (or Ctrl+S) saves, and refuses if the file changed on disk since it was opened.

MIRA IDE is part of the Pocket ROM family. It can run on its own, or be dropped into the `roms/` folder of [rom-deck-surface](https://github.com/meandgrok/rom-deck-surface), the ROM DECK Surface. Its look follows the shared skin system described in [dsc-format](https://github.com/meandgrok/dsc-format).

## Drive it with Grok!

`miraIDE` ships a full **Drive it with Grok** manual in [DRIVE.md](DRIVE.md) and a local CLI (`mide.py`) registered in `rom.manifest`, so Grok can browse bins, read and edit pages and shared stylesheets, and run preview checks safely inside your open project.

## Quick start

Needs Python 3.10 or newer.

```
git clone https://github.com/meandgrok/mira-ide-studio.git
cd mira-ide-studio
python run-standalone.py
```

Then open <http://127.0.0.1:43187/> (the launcher opens it for you unless you pass `--no-open`). Set `MIDE_PORT` to use another port. Press Ctrl+C, or send SIGTERM, to stop.

`run.bat` starts the server directly on Windows.

## Shared folders

The shared Sky painter, the color picker and the styles drawer are found automatically, first match wins:

1. `MYPI_ROOT` (and `COLORPICK_DIR` for the color picker), which the Surface sets for every ROM it starts.
2. A parent `.mypi/` folder above this repo, when MIRA IDE sits in `rom-deck-surface/roms/` or a wider Pocket ROMs tree.
3. The bundled copies in `prod/mira_sys/vendor/sky/` and `prod/mira_sys/vendor/colorpick/`, and the local `prod/mira_sys/styles/` folder, when cloned standalone.

`prod/mira_sys/mypi.yaml` documents this and can point `root:` at a shared folder explicitly. `prod/mira_sys/bins.yaml` starts empty; add bins from inside MIRA IDE.

## Layout

| Path | What it is |
| --- | --- |
| `run-standalone.py` | Standalone launcher |
| `prod/mira_sys/server.py` | The local server (standard library only) |
| `prod/mira_sys/app.js`, `index.html`, `css/` | The editor UI |
| `prod/mira_sys/preview.py`, `preview.html` | Preview: finds the Sky painter and shows the preview window |
| `prod/mira_sys/push.py` | Optional: link a bin to a site host and push pages |
| `prod/mira_sys/skins/` | Bundled `.dsc` skins and the skin loader |
| `prod/mira_sys/vendor/` | CodeMirror, the Sky painter, the color picker |
| `build_cfg/` | Optional Windows `.exe` build files |
| `tests/` | Unit tests |

## LAN mode (optional)

By default the server only listens on this computer. To reach it from other devices on your home network, create `prod/lan.local` (git-ignored) with `MIRA_LAN=on` and `MIRA_LAN_PASS=<your passphrase>`. Other devices then sign in once with the passphrase; addresses outside home networks are refused.

## Tests

```
python -m unittest discover -s tests
```

The push tests need a local site-host checkout and skip unless `BE_IMPORTED_DIR` points at one. The Sky module's own tests are in `prod/mira_sys/vendor/sky/tests/`.
