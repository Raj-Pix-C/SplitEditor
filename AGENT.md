# AGENT.md — guide for AI coding agents and contributors

This file tells you how this project is built, what must not break, and how to extend it. Read it fully before changing code.

## 1. What this project is

**Split File Editor**: a PySide6 (Qt) desktop **app**. Left pane = original file (read-only), right pane = editable copy, with a live diff, paging, find/replace and format validation for `.txt .csv .json .xml`. It must handle **Bengali, Arabic and English** text correctly.

Current state: a structured Python package, `split_editor/`, with `core/`, `formats/` and `ui/` (see §11). Increment 2 (Welcome screen, §7) is **done**. Increment 3 (Markdown, §8) is **not implemented yet**. New logic that doesn't need a widget belongs in `core/` or `formats/`.

**Done:** Increment 2, the Welcome screen (max 5 seconds) listing the supported file types, with Markdown tagged as coming next (§7).

**Next:** Increment 3, Markdown support, including a left-pane toggle between the normal diff view and a rendered view (§8).

Do increments as separate changes. Don't ship Markdown inside an unrelated change.

## 2. Commands

```bash
pip install -e ".[dev]"            # PySide6 + pytest + ruff, editable install
python -m split_editor [file]      # run (or the `split-editor` command after install)
pytest                             # tests
ruff check .                       # lint (config in pyproject.toml)
```

Linux without display / CI: `QT_QPA_PLATFORM=offscreen pytest`.

## 3. Architecture

Three layers, with dependencies pointing **downward only**:

```
UI (Qt widgets)  →  formats (validators, specs)  →  core (pure logic)
```

| Layer     | Contents                                                                                                                                                                       | Rules                                                  |
|-----------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------|
| `core`    | `split_lines`, `_joins`, `_clusters`, `detect_encoding`, `normalize_newlines`, `compute_diff`, `restore_line`, `rechunk`, `build_pattern`, `scan`, `apply_replace`, `cluster_safe`, (new) Markdown helpers | **No Qt imports.** Pure, deterministic, unit-testable. |
| `formats` | `FORMATS` registry, `FormatSpec`, `ValidationError`, `_validate_*`                                                                                                              | No Qt. Raise `ValidationError`.                        |
| `ui`      | `PaneEdit`, `SplitEditor`, find panel, dialogs, (new) welcome screen, rendered Markdown view                                                                                    | Only layer allowed to touch Qt.                        |

If you write new logic inside `SplitEditor` that doesn't need a widget, put it in a pure function instead.

`tests/test_architecture.py` enforces this: `core/` may not import Qt, `formats/` or `ui/`, and `formats/` may not import Qt or `ui/`. If that test fails, the fix is moving code, not editing the test.

## 4. Data model and invariants (do not break)

1. **`orig_lines`** never changes after load. It is a list of lines, each keeping its trailing `"\n"`.
2. **`edited_chunks`** has one list of lines per page, in *original-page coordinates*. Page *k* of the original always pairs with `edited_chunks[k]`, even if the edit added or removed lines. This is why left and right panes always line up.
3. **Internal newline is always `"\n"`.** `normalize_newlines` converts on load and `save_file` converts back with `self.newline`. Never leave `"\r"` in the model.
4. **`split_lines` splits on `"\n"` only**, never `str.splitlines()` (which also splits on U+2028, U+0085 and others and would break line numbering against Qt blocks). `_validate_text` is the one place that uses `splitlines()` for a display count.
5. **Always call `_sync_model()` before reading the model** (before saving, validating, paging, rechunking, searching). The right pane is the source of truth for the current page until synced.
6. **`_render_page()` must disconnect and reconnect `contentsChanged`** around `setPlainText`, otherwise it triggers spurious diffs and dirty flags.
7. **`_dirty`** is the set of page numbers whose chunk differs from `_orig_chunk(k)`. Update it whenever a chunk is assigned (`_sync_model`, `_apply_bulk`, `undo_bulk`, `rechunk`, `revert`).
8. **Page size changes go through `rechunk`**, which anchors boundaries to original line numbers. Never re-split `edited_chunks` naively.
9. **Scroll sync** uses the `_syncing` re-entrancy guard. Don't remove it or you get infinite signal loops. Scroll sync only applies while the left pane is in **Changes** mode (see §8).
10. **Programmatic edits to the right pane use `_replace_right`**, so they are a single undoable step (`beginEditBlock`/`endEditBlock`).
11. **`self.left` always remains the diff pane (`PaneEdit`).** The rendered Markdown view is a *separate* widget. Diff code (`_refresh_diff`, `_left_changed`, extra selections) must keep working unchanged.
12. **Never strip or normalise whitespace in the model.** Two trailing spaces are a hard line break in Markdown, and trailing whitespace is meaningful in CSV and text files.

## 5. Unicode rules (the part that is easiest to get wrong)

- **Qt positions are UTF-16 code units. Python indices are code points.** They differ for astral characters (emoji, some CJK). Always convert with `_cp_to_pos` / `_pos_to_cp` / the `astral` + `bisect` logic in `_range_selections`. Never pass a Python index directly to `QTextCursor.setPosition`.
- **Never cut inside a letter.** Highlights use `_clusters()` (simplified grapheme clusters). Search and replace use `cluster_safe()` when "Keep letters intact" is on. `_joins()` is the single definition of "continues the previous letter". Extend it there, not in callers.
- **"Whole word" uses `_word_class()`**, which adds all combining marks (Mn, Mc, Me) plus ZWJ/ZWNJ to `\w`. Plain `\w` breaks on Bengali vowel signs and Arabic harakat.
- Font fallback order lives in `FONT_CANDIDATES` / `FALLBACK_FONTS`. Keep a Bengali-capable family first. **Every text widget, including the welcome screen and the rendered Markdown view, must use the same font stack.** Get it from `font_families()` in `ui/theme.py` (the welcome screen already does).
- **Test any text-handling change with Bengali conjuncts (ক্ষ), vowel signs (কি, বা), Arabic with harakat, mixed RTL/LTR, ZWJ/ZWNJ, and an emoji.**

## 6. Validation system and format registry

- A validator is `def _validate_x(text) -> str` returning a short status, or raising `ValidationError(msg, line=None, col=None)`.
- `line` and `col` are **1-based, in the full edited text** (not per page). `_goto_error` maps them to page and local line.
- **Registry shape (to introduce with the Markdown increment):** replace the `(name, validator)` tuple with a small `FormatSpec(name, validate, renderer=None)` (namedtuple or dataclass). `renderer` is `None` for all current formats and `"markdown"` for Markdown. Update every reader of the tuple: `_format_info`, `_update_status`, `_run_validation`, `validate`. `QT_FILTER` and the welcome list are derived from the registry.
- Validators must not mutate state and must tolerate empty text.
- `_run_validation` validates the **whole file** and catches stray exceptions (e.g. `RecursionError`) into a `ValidationError`.
- Live validation runs only when `len(self.raw) <= VALIDATE_AUTO_BYTES` (2 MB). Don't remove that guard. Move validation to a worker thread instead (roadmap).

## 7. Increment 2: Welcome screen (DONE)

*Implemented in `ui/welcome.py`, wired by `launch()` in `app.py`. The spec below is kept as the reference for how it must keep behaving.*

**Goal:** a very simple welcome screen shown when the app opens, lasting **at most 5 seconds**.

**Content (exact script):**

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

Plus a small muted footer line: "Click or press any key to start".

**Behaviour**
- Implement as a frameless, centred, always-on-top `QWidget` (`Qt.SplashScreen | Qt.FramelessWindowHint`) in `ui/welcome.py`. Do not use `QSplashScreen` (it is built around a pixmap).
- A single-shot `QTimer(5000)` starts when the widget is first shown. Hard maximum 5 s.
- Click, any key, or Esc ends it early.
- It emits a `finished` signal **exactly once** (guard with a flag), because the timer and a click can race. Stop the timer on early close.
- Wire it in `app.py`: on `finished`, show `SplitEditor`. **If a file path was passed on the command line, load it after the main window is shown** (`QTimer.singleShot(0, ...)`). Loading during the splash would block the event loop and break the 5-second maximum.
- Same font stack as the editor (§5). No images or animations, to keep it simple and fast.

**The format list comes from the registry, not hard-coded text:**
- Available formats: one line per registry entry, `f"{name} ({primary_ext})"`. For formats with several extensions (Markdown: `.md`, `.markdown`), show the first.
- A constant `COMING_SOON = [("Markdown", ".md")]` in `welcome.py` adds the tagged line **only if that format is not already in the registry**.
- When Markdown ships (§8), delete it from `COMING_SOON`. Because the registry now has it, the welcome screen lists it plainly. That is the only welcome-screen change needed. Do not edit the script by hand.

**Acceptance**
- [x] Appears on launch and closes by itself within 5 s.
- [x] Click and keypress dismiss it, and the main window appears once, never twice.
- [x] Lists Text, CSV, JSON, XML, plus Markdown tagged "coming in the next update", before the Markdown increment.
- [x] `python -m split_editor file.txt` shows the welcome screen, then opens the file.
- [x] Offscreen test: build the widget, assert the text contains each registry name, fire the timer, assert `finished` emitted once (`tests/test_welcome.py`).

## 8. Increment 3: Markdown support

**Goal:** edit `.md` / `.markdown` like any other format, plus a **left-pane toggle** between the normal diff view and a rendered view.

**Registry and validation**
- Add to `FORMATS`: `.md` and `.markdown` → `FormatSpec("Markdown", _validate_markdown, renderer="markdown")`.
- `_validate_markdown` **never raises** (Markdown has no invalid syntax, and blocking saves would be wrong). It returns a status such as `"120 lines, 7 headings"`. If a code fence is left open, append `" — ⚠ unclosed code fence"` to the status text, but don't raise.
- Pure helpers go in `core/markdown.py` (no Qt): `count_headings(lines)` and `has_open_fence(lines)` (odd number of lines starting, after leading whitespace, with ``` or ~~~).
- Editing logic is unchanged: right pane stays a plain-text editor, with diff, find/replace, paging, encoding and CRLF handling exactly as for other formats (see invariant 12 on whitespace).

**The toggle**
- Control: a two-state toggle in toolbar row 2, labelled `Left pane: ● Changes  ○ Rendered`.
- **Visible only when the loaded file's `FormatSpec.renderer` is set.** Hidden for all other formats.
- Default is **Changes** every time a file is opened. Reset to Changes when opening a non-Markdown file.
- State: `self.left_mode in ("changes", "rendered")`.

**Left pane widgets**
- Put `self.left` (the `PaneEdit`) and a new read-only rendered view (`ui/markdown_view.py`, a `QTextBrowser`) in a `QStackedWidget`. Keep `self.left` as the attribute name (invariant 11).
- Render with Qt's built-in `QTextBrowser.setMarkdown(text)` (CommonMark plus tables, task lists and strikethrough). **Do not add a third-party Markdown library.**
- Set `setOpenLinks(False)` and `setOpenExternalLinks(False)`: clicking a link must do nothing. Set the search path to the file's folder so local images can display. Never fetch remote images.
- Apply the same font as the panes (extend `_apply_font` to the rendered view). Check that Arabic/RTL paragraphs lay out correctly. If they don't, set the document's default text direction to auto.

**What each mode shows**

| | Changes (default) | Rendered |
|---|---|---|
| Left content | original text + red diff highlights | **original** page, rendered Markdown |
| Left title | `ORIGINAL (read-only) — click a highlighted line to undo it` | `ORIGINAL (rendered)` |
| Click-to-undo | yes | no (hint: "Switch to Changes to undo lines") |
| Scroll sync with right pane | yes | **off** (rendered height ≠ source lines) |
| Right pane | raw text + green highlights | unchanged |

**Behaviour rules**
- Rendered mode shows the **original** only, never the edited text. The original is immutable, so render in `_render_page` (page change) and on toggle or font change. No debounce is needed.
- Render the **current page's original chunk**. A page boundary can cut a fenced code block, so if `has_open_fence(chunk)` is true, show a small notice under the left title: "This page cuts a code block — set Lines per page to All for a faithful preview." Don't try to repair the text.
- `_make_scroll_sync` must return early when `left_mode != "changes"`.
- Changes mode must behave **exactly** as it does today (no regressions to diff, highlights or click-to-undo).
- The rendered view is never editable and never writes to the model.

**Acceptance**
- [ ] Opening `.md` and `.markdown` files works. Save, validate, find/replace, paging and encoding behave as for `.txt`.
- [ ] The toggle is visible only for Markdown files, defaults to Changes, and switches instantly.
- [ ] Rendered mode shows no `**`, `_`, `#` markers, but shows headings, bold, lists, tables and code blocks properly.
- [ ] Bengali, Arabic and emoji render correctly in both modes.
- [ ] The open-fence notice appears when a page boundary splits a code block.
- [ ] `COMING_SOON` entry removed, and the welcome screen lists Markdown without the tag.
- [ ] README (supported-files table, Markdown section, roadmap) updated.

## 9. Conventions

- Python 3.9+ compatible syntax (no `match`, no `X | Y` type unions at runtime without `from __future__ import annotations`).
- Lint: `ruff check .` (rules and line length 110 are set in `pyproject.toml`). Moves between modules keep code verbatim, so don't run a repo-wide `ruff format` as part of a refactor.
- Pure functions get docstrings that state **inputs, outputs and edge cases**, as the current ones do.
- UI strings are plain English literals for now. Keep them in one place per dialog so they can be translated later. The welcome script counts as one of those places.
- Colours and font stacks are module constants in `ui/theme.py` (`LEFT_CHAR_COLOR`, `FONT_CANDIDATES`, …). Don't inline hex values in widgets.
- Keep the two documented extension points named: **#1 format registry**, **#2 `compute_diff`**. If you add more, document them in this file.
- No new dependencies without a strong reason. Currently the app needs only PySide6 and the standard library.
- Set `QApplication.setApplicationName` / `setOrganizationName` when settings persistence is added, so `QSettings` is stable.

## 10. Common tasks — how to do them right

**Add a file format**: write a validator (§6) in its own module under `formats/` (import `ValidationError` from `.errors`, not from `registry`, to avoid a circular import), add one entry to `FORMATS` in `formats/registry.py`, add tests in `tests/test_formats.py` (valid, invalid with position, empty, Bengali content). The welcome list and file dialogs update automatically.

**Add a toolbar control**: build it in `SplitEditor._build_ui` (`ui/main_window.py`), connect with the `button()` helper style, and make sure it's a no-op when `not self.loaded`.

**Change diff behaviour**: edit only `compute_diff` in `core/diff.py`. It must keep returning `(ops, left_ranges, right_ranges)` with ranges as **code-point offsets** into the joined lines. `_refresh_diff` and `restore_line` depend on that contract. `MAX_CHAR_DIFF` exists to keep huge replaced blocks from freezing the UI.

**Add a find/replace option** (all in `ui/find_panel.py`, which is the `FindReplaceMixin` that `SplitEditor` inherits): add the checkbox in `_build_find_panel`, connect `toggled` to `_on_find_changed`, thread it through `build_pattern` / `scan` / `apply_replace`, and keep live highlighting (`_find_selections`) consistent with bulk behaviour.

**Add a bulk operation**: it must go through `_apply_bulk` so it is recorded in `_bulk_history` and undoable. Operate on `edited_chunks` per page and use `_run_pages` for progress and cancel.

**Implement in-place Save**: write to a temp file in the same directory, `fsync`, then `os.replace`. Reuse the validation prompt and encoding fallback from `save_file`. Don't duplicate them; factor out a shared helper.

**Add a renderer for another format**: set `renderer` on its `FormatSpec`. The toggle logic keys off `renderer`, not off the extension.

## 11. Structure

Current layout (the package split is done; code was moved verbatim from the old single-file `split_editor.py`):

```
split_editor/
  __main__.py            # python -m split_editor
  app.py                 # launch(path): welcome → main window; main(): QApplication + event loop
  core/                  # no Qt
    text.py              # split_lines, _joins, _clusters, normalize_newlines, ASTRAL_RE
    encoding.py          # ENCODINGS, detect_encoding
    diff.py              # compute_diff (extension point #2), restore_line, MAX_CHAR_DIFF
    paging.py            # rechunk, _map_boundary, PAGE_SIZES, DEFAULT_PAGE_SIZE
    search.py            # build_pattern, scan, apply_replace, cluster_safe, _word_class
  formats/               # no Qt
    errors.py            # ValidationError
    txt.py csv_.py json_.py xml_.py   # one _validate_* each
    registry.py          # FORMATS (extension point #1), QT_FILTER; re-exports ValidationError
  ui/
    theme.py             # colours, FONT_CANDIDATES, FALLBACK_FONTS, font_families()
    pane.py              # PaneEdit
    find_panel.py        # FindReplaceMixin: find/replace/bulk delete (methods of SplitEditor)
    welcome.py           # WelcomeScreen, available_formats, format_lines, COMING_SOON
    main_window.py       # SplitEditor: panes, paging, diff, validation, file handling
tests/                   # test_text, test_encoding, test_diff, test_paging, test_search,
                         # test_formats, test_architecture, test_ui (offscreen smoke),
                         # test_welcome
pyproject.toml
```

`ValidationError` lives in `formats/errors.py` and not in `registry.py`, because `registry.py` imports the validators and the validators raise `ValidationError`. Importing it from `registry` still works for callers (re-export).

**Still to add with the upcoming increment** (create them in the same change as the feature, never as empty stubs):
- Increment 3: `core/markdown.py`, `formats/md.py`, `ui/markdown_view.py`, `tests/test_markdown.py`, and `FormatSpec` in `formats/registry.py` (§6)

`SplitEditor` is `class SplitEditor(FindReplaceMixin, QMainWindow)`. The mixin is plain Python and reaches host state through `self` (`loaded`, `page`, `edited_chunks`, `right`, `_timer`, `_sync_model`, `_refresh_diff`, `_range_selections`, `_goto`, `_n_pages`, `_orig_chunk`, `_replace_right`, `_dirty`, `_bulk_history`). Keep those names stable, or update the mixin in the same change.

When refactoring, **move code without changing behaviour** in one commit, then change behaviour in another. Don't rename public function names during the move. A good check for a pure move: parse the old and new code with `ast` and compare each function body. Next refactor step: give `SplitEditor` a thin controller role. State such as `orig_lines`, `edited_chunks` and `page` could later move into a plain `Document` class in `core/` (no Qt) so it can be tested headlessly.

## 12. Testing expectations

`tests/` exists and covers everything below except Markdown (its tests arrive with Increment 3). Add to the matching file when you change behaviour.

- **`core/` and `formats/`**: pytest, no Qt, no display. Cover the following:
  - `split_lines`: empty text, no trailing newline, only newlines.
  - `compute_diff` and `restore_line`: insert, delete and replace, last line of a replaced block, and a block that grew.
  - `rechunk`: round-trips (`flat` text identical before and after), sizes larger than the file, `All`.
  - `scan` and `apply_replace`: cluster-safe skips, whole word with Bengali marks, regex group references, zero-width matches ignored.
  - `detect_encoding`: each BOM, plain UTF-8, invalid UTF-8.
  - Validators: error line and column correct for multi-line input.
  - Markdown: `count_headings`, `has_open_fence` (none, balanced, odd, `~~~`, indented fences), validator never raises, trailing double-space preserved through load, edit and save.
- **UI** (`QT_QPA_PLATFORM=offscreen`): load a file, edit, page, undo a line, bulk replace and undo. Also:
  - Welcome: finishes within 5 s, emits `finished` once, lists registry formats.
  - Markdown: toggle hidden for `.txt` and visible for `.md`, rendered view text contains no `**`, scroll sync inactive in Rendered mode.
- A bug fix needs a regression test first when it touches `core/` or `formats/`.

## 13. Known gotchas

- `QPlainTextEdit.cursorForPosition` + `cursorRect` is used for line hit-testing (`PaneEdit.line_at`). Click on empty space below the last line returns `-1` on purpose.
- Extra selections are applied in order (error line, diff, find). Later ones paint over earlier ones.
- `_goto_error` calls `_render_page()` only if the page changed. `_render_page` resets `_error_line`, so set `_error_line` **after** any page switch.
- `QFontComboBox` is deliberately avoided (it previews every installed font and can crash on broken fonts).
- Changing encoding re-decodes `self.raw` and **discards edits** (the user is asked first).
- `_find_step` can switch pages via `_goto`, which calls `_sync_model`. Don't hold stale references to `self.edited_chunks[k]` across it.
- Welcome screen: a blocked event loop delays its timer. Never load files or do heavy work while it is visible.
- Welcome screen: `closeEvent` is the single exit (timer, click, key and window-manager close all call `close()`), and it emits `finished` behind the `_done` flag. Qt does not re-send close events to a hidden window, so test the guard by calling `closeEvent` directly. The timer is a `PreciseTimer` because the default coarse timer can be about 5% off, which matters for a hard 5 s limit.
- Welcome screen: it uses `Qt.SplashScreen`, and some Linux window managers don't give such windows keyboard focus. Click-to-skip always works. Key-to-skip depends on `activateWindow()` being honoured, and tests can't prove it because `QTest` bypasses the window manager. Check on a real desktop after changing the window flags.
- `launch()` returns `(welcome, windows)` and the caller must keep both alive: a top-level Qt widget whose last Python reference is dropped is destroyed.
- Markdown rendered view: Qt's renderer is not GitHub's. Raw HTML, footnotes and syntax-highlighted code are not supported. Document differences rather than working around them.
- Markdown paging: pages cut by line count, not by structure. Tables and lists can also be split across pages, so a rendered page may look slightly off. That is expected, and "All" fixes it.

## 14. Do / don't

**Do**
- Keep `core/` free of Qt.
- Preserve every invariant in §4 and every Unicode rule in §5.
- Make changes small, with tests, and explain the *why* in docstrings or commit messages.
- Update `README.md` (supported files, features, limitations, roadmap) and this file when behaviour or structure changes.
- Derive lists of formats from the registry.

**Don't**
- Don't use `str.splitlines()` for model lines.
- Don't pass Python string indices to Qt cursors.
- Don't block the UI thread with new heavy work. Add it to the worker-thread roadmap item or chunk it with progress.
- Don't silently drop user edits. Any destructive action needs a confirmation (see `revert`, `_on_encoding_change`).
- Don't write files without going through the encoding fallback and newline restoration.
- Don't let the rendered Markdown view write to the model, follow links, or fetch remote content.
- Don't hard-code the supported-format list in the welcome screen.
- Don't add new third-party dependencies casually.

## 15. Definition of done

- [ ] Behaviour works on a Bengali + Arabic + English sample, including an emoji.
- [ ] Invariants in §4 still hold (paging, dirty set, undo).
- [ ] Tests added or updated, and `pytest` and `ruff check .` pass.
- [ ] No new UI-thread stalls on a large file (about 100k lines).
- [ ] The relevant acceptance list (§7 or §8) is fully ticked.
- [ ] `README.md` and `AGENT.md` updated if user-visible behaviour or structure changed.

## 16. Roadmap pointer

The canonical roadmap lives in `README.md`. Order of work for an agent (the package split, `core/` + `formats/` tests and the welcome screen are already done):
1. **Markdown support + left-pane toggle** (§8). Also delete the `COMING_SOON` entry in `ui/welcome.py`.
2. In-place Save with atomic write.
3. Worker threads for validation and search.
4. Persist settings with `QSettings`, including the left-pane mode.