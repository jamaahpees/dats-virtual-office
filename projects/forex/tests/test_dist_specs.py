"""Test verifikasi konfigurasi distribusi dan PyInstaller specs.

Menegakkan aturan v0.35:
- HANZTRADE_Dashboard onedir dihapus dari SPECS di build_dist.py (dashboard in-process).
- Semua data files yang didaftarkan di build_dist.py benar-benar ada di disk.
- Spec files (Control & Runner) memuat modul quant baru.
"""

from __future__ import annotations

from pathlib import Path
import build_dist

ROOT = Path(__file__).resolve().parent.parent


def test_specs_list_has_no_standalone_dashboard():
    """Dashboard berjalan in-process di Control.exe, tidak boleh ada spec dashboard terpisah."""
    spec_names = [s[0] for s in build_dist.SPECS]
    assert "HANZTRADE_Dashboard.spec" not in spec_names
    assert "HANZTRADE_Control.spec" in spec_names
    assert "HANZTRADE_Watchdog.spec" in spec_names
    assert "HANZTRADE_Runner.spec" in spec_names
    assert len(build_dist.SPECS) == 3


def test_all_specs_exist():
    """Pastikan semua file .spec yang didaftarkan ada di root."""
    for spec_name, _artifact, _kind in build_dist.SPECS:
        spec_path = ROOT / spec_name
        assert spec_path.exists(), f"Spec file tidak ditemukan: {spec_name}"


def test_data_files_exist():
    """Pastikan file data wajib ada di repository."""
    for src_rel, _dst_rel in build_dist.DATA_FILES:
        # news_sentiment.csv bersifat opsional/dibuat LLM, lainnya wajib
        if "news_sentiment.csv" in src_rel:
            continue
        src = ROOT / src_rel
        assert src.exists(), f"Data file terdaftar tidak ada di disk: {src_rel}"


def test_control_spec_includes_market_regime():
    """Control spec harus menyertakan bot.quant.market_regime."""
    spec_content = (ROOT / "HANZTRADE_Control.spec").read_text(encoding="utf-8")
    assert "bot.quant.market_regime" in spec_content
    assert "dashboard.status_app" in spec_content


def test_runner_spec_includes_market_regime():
    """Runner spec harus menyertakan bot.quant.market_regime."""
    spec_content = (ROOT / "HANZTRADE_Runner.spec").read_text(encoding="utf-8")
    assert "bot.quant.market_regime" in spec_content


def test_cara_pakai_mentions_web_setup_and_dynamic():
    """Instruksi CARA_PAKAI harus mencerminkan arsitektur 1 mode dinamis quant & web setup."""
    build_py_content = (ROOT / "build_dist.py").read_text(encoding="utf-8")
    assert "1 Mode Dinamis Quant" in build_py_content
    assert "http://127.0.0.1:5057" in build_py_content
    assert "HANZTRADE_Dashboard/" not in build_py_content
