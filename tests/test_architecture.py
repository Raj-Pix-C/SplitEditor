"""Enforce AGENT.md §3: UI -> formats -> core, dependencies point downward only."""
import ast
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "split_editor"


def imported_modules(path):
    """Absolute-ish module names imported by a file (relative imports resolved to the package)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    pkg_parts = ["split_editor", *path.relative_to(PKG).parts[:-1]]
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg_parts[:len(pkg_parts) - (node.level - 1)]
                found.append(".".join(base + ([node.module] if node.module else [])))
            elif node.module:
                found.append(node.module)
    return found


def files(layer):
    return sorted((PKG / layer).rglob("*.py"))


def test_core_has_no_qt_and_no_upward_imports():
    for f in files("core"):
        for mod in imported_modules(f):
            assert not mod.startswith("PySide6"), f"{f.name} imports Qt"
            assert not mod.startswith(("split_editor.formats", "split_editor.ui")), f"{f.name} -> {mod}"


def test_formats_have_no_qt_and_do_not_import_ui():
    for f in files("formats"):
        for mod in imported_modules(f):
            assert not mod.startswith("PySide6"), f"{f.name} imports Qt"
            assert not mod.startswith("split_editor.ui"), f"{f.name} -> {mod}"
