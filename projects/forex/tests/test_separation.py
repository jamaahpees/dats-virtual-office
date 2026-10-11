"""Menegakkan aturan arsitektur #1: bot.news dan bot.quant tidak boleh saling impor.

Ini uji statis atas SUMBER, bukan atas modul yang sudah diimpor Python — sengaja,
supaya tidak tertipu oleh impor tidak langsung lewat modul ketiga.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent / "bot"
NEWS_DIR = BOT_DIR / "news"
QUANT_DIR = BOT_DIR / "quant"


def _imported_top_level_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module.split(".")[0])
            # `from . import quant` di dalam bot/ punya module=None dan level=1;
            # ambil dari alias-nya supaya kasus ini tetap tertangkap.
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
    return modules


def _submodule_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(node.module.split("."))
    return names


@pytest.mark.parametrize("py_file", sorted(NEWS_DIR.glob("*.py")))
def test_news_does_not_import_quant(py_file: Path) -> None:
    modules = _imported_top_level_modules(py_file) | _submodule_names(py_file)
    assert "quant" not in modules, f"{py_file.name} mengimpor bot.quant — melanggar pemisahan jalur"


@pytest.mark.parametrize("py_file", sorted(QUANT_DIR.glob("*.py")))
def test_quant_does_not_import_news(py_file: Path) -> None:
    modules = _imported_top_level_modules(py_file) | _submodule_names(py_file)
    assert "news" not in modules, f"{py_file.name} mengimpor bot.news — melanggar pemisahan jalur"


def test_both_directories_are_non_empty() -> None:
    """Jaga agar uji di atas tidak diam-diam lulus karena tidak ada file untuk diperiksa."""
    assert list(NEWS_DIR.glob("*.py")), "bot/news kosong — uji pemisahan tidak menguji apa pun"
    assert list(QUANT_DIR.glob("*.py")), "bot/quant kosong — uji pemisahan tidak menguji apa pun"


# ── Pemisahan 3-engine (sistem hierarchy) ──────────────────────────────────────
# Engine Pola/Struktur (quant/structure_view.py) dan engine Teknikal
# (quant/view.py) harus berdiri sendiri: boleh berbagi primitif quant, TIDAK boleh
# saling impor. Ketiga engine hanya bertemu di bot/synthesis.py.
STRUCTURE_ENGINE = QUANT_DIR / "structure_view.py"
TECHNICAL_ENGINE = QUANT_DIR / "view.py"


def _dotted_import_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def test_structure_engine_exists() -> None:
    assert STRUCTURE_ENGINE.exists(), "engine Pola/Struktur (structure_view.py) tidak ada"


def test_structure_engine_does_not_import_technical_engine() -> None:
    mods = _dotted_import_modules(STRUCTURE_ENGINE)
    assert "bot.quant.view" not in mods, (
        "structure_view.py mengimpor engine Teknikal (bot.quant.view) — "
        "engine harus terpisah, hanya bertemu di synthesis"
    )
    assert "news" not in (_imported_top_level_modules(STRUCTURE_ENGINE)
                          | _submodule_names(STRUCTURE_ENGINE)), (
        "structure_view.py mengimpor bot.news — engine harus terpisah"
    )


def test_technical_engine_does_not_import_structure_engine() -> None:
    mods = _dotted_import_modules(TECHNICAL_ENGINE)
    assert "bot.quant.structure_view" not in mods, (
        "view.py (engine Teknikal) mengimpor engine Pola/Struktur — harus terpisah"
    )
