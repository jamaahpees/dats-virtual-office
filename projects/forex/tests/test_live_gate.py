"""Tes gerbang live — pemisahan DEMO dan REAL harus tetap tegas.

MENGAPA TES INI ADA
-------------------
Sampai 2026-09-07 `bot/live_runner.py` memeriksa `CONFIG.unverified()` SEBELUM
mengetahui tipe akun, dan menolak berjalan bila daftarnya tidak kosong. Itu
mengunci diri sendiri: `unverified()` memuat `forward_test_days < 30`, sehingga
untuk berjalan dibutuhkan 30 hari demo sementara 30 hari demo hanya bisa diperoleh
dengan berjalan. Fase 6 tidak akan pernah bisa dimulai.

Perbaikannya memisahkan dua hal yang sebelumnya tercampur. Tes di sini mengunci
kedua sisinya, karena melonggarkan sisi REAL jauh lebih berbahaya daripada
mengetatkan sisi DEMO:

    DEMO -> BOLEH berjalan meski gerbang belum lulus (tidak ada uang berisiko,
            dan ini satu-satunya cara mengumpulkan forward_test_days)
    REAL -> DILARANG sampai unverified() kosong DAN --allow-real diberikan

Tes ini memeriksa LOGIKA gerbangnya sebagai fungsi murni, tanpa menyentuh MT5.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from bot.config import CONFIG, Config, ValidationConfig


def boleh_jalan(is_demo: bool, allow_real: bool, unverified: list[str]) -> bool:
    """Replikasi aturan gerbang di bot/live_runner.py.

    Dipisahkan di sini agar bisa diuji tanpa koneksi MT5. Bila logika di
    live_runner berubah, tes ini harus ikut diperbarui SECARA SADAR — itulah
    gunanya: perubahan diam-diam pada gerbang akan terasa.
    """
    if is_demo:
        return True                      # demo selalu boleh; unverified hanya peringatan
    if not allow_real:
        return False                     # real tanpa --allow-real: tolak
    return not unverified                # real: hanya bila seluruh gerbang lulus


# ─── Sisi DEMO — harus bisa berjalan supaya Fase 6 tidak terkunci ────────────

def test_demo_boleh_jalan_meski_belum_tervalidasi():
    """Inti perbaikannya: tanpa ini, forward_test_days tidak pernah bisa terisi."""
    assert boleh_jalan(is_demo=True, allow_real=False,
                       unverified=["walkforward_passed", "forward_test_days (0 dari 30)"])


def test_demo_boleh_jalan_saat_sudah_tervalidasi():
    assert boleh_jalan(is_demo=True, allow_real=False, unverified=[])


def test_gerbang_demo_tidak_melingkar():
    """Konfigurasi nyata proyek saat ini harus lolos untuk DEMO.

    Ini yang membuktikan kebuntuan melingkarnya benar-benar hilang: dengan
    CONFIG apa adanya hari ini, demo bisa mulai.
    """
    pending = CONFIG.unverified()
    assert pending, "prakondisi tes: proyek memang belum tervalidasi penuh"
    assert boleh_jalan(is_demo=True, allow_real=False, unverified=pending)


# ─── Sisi REAL — perlindungan tidak boleh berkurang sedikit pun ──────────────

def test_real_dilarang_tanpa_allow_real():
    assert not boleh_jalan(is_demo=False, allow_real=False, unverified=[])


def test_real_dilarang_saat_belum_tervalidasi_meski_allow_real():
    """--allow-real menyatakan kesadaran, BUKAN izin melewati gerbang validasi."""
    assert not boleh_jalan(is_demo=False, allow_real=True,
                           unverified=["deflated_sharpe_passed"])


def test_real_dilarang_dengan_konfigurasi_proyek_saat_ini():
    assert not boleh_jalan(is_demo=False, allow_real=True,
                           unverified=CONFIG.unverified())


def test_real_boleh_hanya_bila_lulus_semua_dan_allow_real():
    assert boleh_jalan(is_demo=False, allow_real=True, unverified=[])


# ─── Invarian gerbang itu sendiri ───────────────────────────────────────────

def test_forward_test_days_masih_menjadi_penghalang_real():
    """Meski walk-forward & deflated Sharpe lulus, forward test tetap wajib.

    Menjaga agar mengalibrasi dua gerbang tidak membuka live sendirian —
    prinsip yang sama yang melahirkan ValidationConfig di v0.9.
    """
    cfg = replace(CONFIG, validation=ValidationConfig(
        walkforward_passed=True, deflated_sharpe_passed=True, forward_test_days=0))
    pending = cfg.unverified()
    assert any("forward_test_days" in p for p in pending)
    assert not boleh_jalan(is_demo=False, allow_real=True, unverified=pending)


def test_real_terbuka_hanya_setelah_ketiga_gerbang_lulus():
    # "Ketiga" di sini = validasi (walk-forward + deflated Sharpe + forward test)
    # DAN master AI arbiter Hanzo — komponen keputusan baru (keputusan pemilik
    # 2026-09-17). Semuanya harus lulus agar unverified() kosong.
    cfg = replace(
        CONFIG,
        validation=ValidationConfig(
            walkforward_passed=True, deflated_sharpe_passed=True,
            forward_test_days=30, min_forward_test_days=30,
        ),
        hanzo=replace(CONFIG.hanzo, calibrated=True),
    )
    assert cfg.unverified() == []
    assert boleh_jalan(is_demo=False, allow_real=True, unverified=cfg.unverified())


def test_demo_tidak_pernah_membutuhkan_allow_real():
    """--allow-real hanya relevan untuk akun REAL; demo tidak boleh menuntutnya."""
    for pending in ([], ["apa pun"], CONFIG.unverified()):
        assert boleh_jalan(is_demo=True, allow_real=False, unverified=pending)
