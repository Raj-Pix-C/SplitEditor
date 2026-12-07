# Split File Editor

A desktop app that shows a file **side by side with your edited copy**, so you always see exactly what you changed. Built with Python and PySide6 (Qt), with first-class support for Bengali, Arabic and English text.

```
┌──────────────── ORIGINAL (read-only) ───────────────┬────────────────── EDITABLE ─────────────────┐
│ changed / removed lines highlighted red             │ added / changed parts highlighted green     │
│ click a highlighted line → "Undo change on line N"  │ live diff while you type                    │
└─────────────────────────────────────────────────────┴─────────────────────────────────────────────┘
```

## Supported files

| Format   | Extension           | Status                         |
|----------|---------------------|--------------------------------|
| Text     | `.txt`              | Available                      |
| CSV      | `.csv`              | Available                      |
| JSON     | `.json`             | Available                      |
| XML      | `.xml`              | Available                      |
| Markdown | `.md`, `.markdown`  | **Next increment** (see below) |

## Welcome screen

When the app opens it shows a short welcome screen for **at most 5 seconds**, then goes straight to the editor. Click anywhere or press any key to skip it.

```
Welcome to Split File Editor

Edit a file side by side and see every change.

You can open:
  • Text      (.txt)
  • CSV       (.csv)
  • JSON      (.json)
  • XML       (.xml)
  • Markdown  (.md) — coming in the next update

Thank you for using Split File Editor!
```

The list is generated from the supported-format registry, so it stays correct as formats are added. Once Markdown ships, the "coming in the next update" tag goes away automatically.

## Features

**Available now**

- **Split view**: untouched original on the left, editable copy on the right, with scrolling kept in sync.
- **Live diff**: line-level and character-level highlights, updated as you type (debounced).
- **Per-line undo**: click a highlighted line on the left to restore only that line.
- **Paging**: view X lines per page (25 to 1000, or All). Changing the page size keeps your edits and keeps page boundaries anchored to original line numbers.
- **Find / Replace / Delete**: plain text or regex, match case, whole word, and scopes of This page, Group of pages or Whole file. Includes Count, progress/cancel on big scopes, and *Undo last bulk* (last 5 operations).
- **Unicode-aware**: Bengali conjuncts, vowel signs, Arabic harakat and ZWJ/ZWNJ are never cut in half by highlights or matches ("Keep letters intact" option).
- **Format validation**: `.txt`, `.csv`, `.json`, `.xml`, with the error reported as *line, column*.
  - Live status bar (files up to 2 MB), or on demand with **Validate**.
  - Saving an invalid file offers *Go to error / Save anyway / Cancel*.
  - *Go to error* jumps to the right page, places the cursor and tints the line.
- **Encoding picker**: auto-detects BOMs and UTF-8, falls back to latin-1, and can be overridden. Saving preserves the file's dominant line ending (LF or CRLF).
- **Font picker**: lists Bengali-capable fonts, with sensible fallbacks for Arabic.
- **Welcome screen**: shown for at most 5 seconds at launch (see above). The format list comes from the registry.

**Upcoming**


- **Markdown editing** (see below).

## Markdown (next increment)

Open a `.md` / `.markdown` file and a toggle appears above the left pane:

```
Left pane:  ( ● Changes )  ( ○ Rendered )
```

| Mode        | What the left pane shows                                                                                     |
|-------------|---------------------------------------------------------------------------------------------------------------|
| **Changes** | Same as every other format: the original text with deletes, edits and additions highlighted. Click-to-undo works. |
| **Rendered**| The original as Markdown is normally read: headings, bold, lists, tables and code blocks, without the `**`, `_`, `#` signs. |

Things to know:

- The right pane is always the raw Markdown you edit, with the live diff highlights.
- Rendered mode is a read-only view of the **original**. It has no highlights and no click-to-undo, so switch back to *Changes* to undo a line.
- In Rendered mode the two panes no longer scroll in sync, because rendered text doesn't line up line-for-line with the source.
- Rendering works on the current page. If a page cuts through a code block, a notice suggests setting *Lines per page* to **All**.
- The toggle is hidden for all other file types.
- Links are not followed. Rendering is done with Qt's built-in Markdown support (CommonMark plus tables, task lists and strikethrough). Code blocks are not syntax-highlighted.

## Requirements

- Python 3.9+
- PySide6

```bash
pip install -e .          # installs PySide6 and the `split-editor` command
# or just the dependency:
pip install PySide6
```

Ubuntu: if Qt cannot load the `xcb` platform plugin:

```bash
sudo apt install libxcb-cursor0
```

## Run

```bash
python -m split_editor [path/to/file]
# after `pip install -e .` you can also run:
split-editor [path/to/file]
```

If you pass a file on the command line, it opens right after the welcome screen closes.

## Keyboard shortcuts

| Shortcut            | Action                                              |
|---------------------|-----------------------------------------------------|
| `Ctrl+O`            | Open file                                           |
| `Ctrl+S`            | Save As… (validates first)                          |
| `Ctrl+F` / `Ctrl+H` | Find / Replace panel                                |
| `F3` / `Shift+F3`   | Next / previous match                               |
| `Ctrl+Z`            | Undo (also undoes bulk replace on the current page) |
| Any key / click     | Skip the welcome screen                             |

## Typical workflows

**Clean a token out of a large file**
1. `Ctrl+F`, type the token, leave "Replace with" empty.
2. Set Scope to *Whole file*, click **Count** to preview, then **Delete All**.
3. Don't like it? Click **Undo last bulk**.

**Edit structured data safely**
1. Open a `.json` / `.xml` / `.csv` file.
2. Edit on the right and watch the status bar. Any syntax error shows its line and column.
3. `Ctrl+S` re-validates the whole file before saving.

**Edit a Markdown document** *(next increment)*
1. Open the `.md` file. Set *Left pane* to **Rendered** to read the original the way it will look.
2. Edit the raw text on the right.
3. Switch *Left pane* to **Changes** to review exactly what you changed, or to undo a line.

## How it works (short version)

- `orig_lines` holds the original file and never changes.
- `edited_chunks` holds one list of lines per page, in **original-page coordinates**. Editing page *k* only touches chunk *k*, so left and right panes always line up.
- Diffs use `difflib.SequenceMatcher` on lines, refined to grapheme-like clusters for changed blocks.
- Qt counts text positions in UTF-16 units while Python counts code points, so conversion helpers are used wherever the two meet (emoji and other astral characters).

See `AGENT.md` for the full architecture and invariants.

## Adding a file format

Add a validator that takes the full text, returns a short status string, and raises `ValidationError(msg, line, col)` on failure:

```python
# split_editor/formats/toml_.py
import tomllib

from .errors import ValidationError


def _validate_toml(text):
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValidationError(str(exc))
    return "valid TOML"
```

Then register it with one line in `split_editor/formats/registry.py`:

```python
FORMATS[".toml"] = ("TOML", _validate_toml)
```

The Open/Save dialogs pick up the new extension automatically. When Markdown ships, entries become `FormatSpec(name, validate, renderer=None)`, and a format that sets a `renderer` (as Markdown will) gets the left-pane *Rendered* toggle.

## Known limitations

- **Save As only.** There is no in-place save yet.
- Page size changes clear typing-undo history and the bulk-undo stack.
- Files with U+2028 / U+2029 separators are shown with normal line breaks and saved with `\n`.
- Whole-file validation runs on the UI thread. Files above 2 MB are validated on demand only.
- The entire file is held in memory.
- Non-UTF-8 files without a BOM fall back to latin-1. Pick the right encoding manually if text looks garbled.
- Markdown (when added): Rendered mode shows the original only, one page at a time.

## Roadmap

**Increment 2: Welcome screen**
- [x] Welcome screen, max 5 s, skippable, with the supported-formats list and a thank-you

**Increment 3: Markdown**
- [ ] `.md` / `.markdown` support (registry entry, validator, tests)
- [ ] Left-pane **Changes / Rendered** toggle for Markdown files
- [ ] Welcome screen drops the "coming in the next update" tag

**Near term**
- [x] Split into a package (`core/`, `formats/`, `ui/`) with no Qt imports in `core/`
- [x] Unit tests for all pure logic (`pytest`), plus an offscreen UI smoke test
- [ ] In-place **Save** with atomic write and optional `.bak`
- [ ] Persist settings (font, page size, last folder, window geometry, left-pane mode) via `QSettings`
- [ ] Recent files menu
- [ ] App icon and application name/identity

**Medium term**
- [ ] Rendered preview of the *edited* side for Markdown
- [ ] Background validation and search (`QThread` / worker) so large files never freeze the UI
- [ ] Line-number gutter showing original line numbers
- [ ] More formats: YAML, TOML, INI
- [ ] Format-specific actions (pretty-print / minify JSON, XML indent, Markdown shortcuts such as bold/italic)
- [ ] Drag-and-drop open, command-line flags (`--page-size`, `--encoding`)
- [ ] Optional "don't show welcome again"

**Long term**
- [ ] Lazy / memory-mapped loading for very large files
- [ ] Accept-or-reject per change (hunk-level review)
- [ ] Plugin system for formats and diff algorithms
- [ ] Translated UI (Bengali, Arabic) and RTL-aware layout
- [ ] Packaged releases for Windows, macOS and Linux (PyInstaller) with CI

## Project layout

Current:

```
split_editor/
├── __main__.py        # python -m split_editor
├── app.py             # QApplication bootstrap, command-line file
├── core/              # pure Python, NO Qt imports
│   ├── text.py        # split_lines, clusters, newline normalisation
│   ├── encoding.py    # detect_encoding, ENCODINGS
│   ├── diff.py        # compute_diff, restore_line
│   ├── paging.py      # rechunk, boundary mapping, page sizes
│   └── search.py      # build_pattern, scan, apply_replace
├── formats/           # no Qt
│   ├── errors.py      # ValidationError
│   ├── registry.py    # FORMATS, QT_FILTER
│   └── txt.py csv_.py json_.py xml_.py
└── ui/
    ├── main_window.py # SplitEditor
    ├── pane.py        # PaneEdit
    ├── find_panel.py  # find / replace / bulk delete (mixed into SplitEditor)
    ├── welcome.py     # welcome screen
    └── theme.py       # colours, font stack
tests/                 # pytest: core, formats, architecture rules, UI smoke test
pyproject.toml
README.md
AGENT.md
```

Added together with the upcoming increments:

```
split_editor/core/markdown.py        # fence detection, heading counts (no rendering)
split_editor/formats/md.py           # Markdown validator (never raises)
split_editor/ui/markdown_view.py     # rendered left-pane widget
```

## Development

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"      # PySide6, pytest, ruff
pytest                       # on a machine without a display: QT_QPA_PLATFORM=offscreen pytest
ruff check .
```

Contributions should read `AGENT.md` first. It lists the invariants that are easy to break.

## License

Not yet chosen. Add a `LICENSE` file before publishing.