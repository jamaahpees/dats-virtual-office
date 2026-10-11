"""Tes pembaca status RiskGuard — sisi gagal-aman harus tetap ketat.

Aturan yang dijaga: setiap keadaan yang TIDAK BISA DIPASTIKAN harus dibaca
sebagai "diblokir" saat `require_present=True` (akun REAL). Melonggarkan sisi
itu jauh lebih berbahaya daripada mengetatkan sisi demo.

Ini juga menutup pola yang sudah menghukum proyek ini: memetakan GALAT ke nilai
kosong yang punya arti sah (SSLError -> [] di fetch_dukascopy, v0.19). Berkas
hilang dan berkas rusak adalah dua hal berbeda, dan keduanya diuji terpisah.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bot.riskguard_link import RiskGuardStatus, baca_status


def tulis_status(tmp_path: Path, blocked, state="ok", detail="",
                 equity="10000.00", peak="10500.00") -> Path:
    p = tmp_path / "riskguard_status.csv"
    p.write_text(
        "timestamp,state,blocked,equity,peak_equity,detail\n"
        f"2026-09-07 12:00:00,{state},{blocked},{equity},{peak},{detail}\n",
        encoding="latin-1",
    )
    return p


# ── Jalur normal ─────────────────────────────────────────────────────────────

def test_status_sehat_boleh_kirim_order(tmp_path):
    s = baca_status(tulis_status(tmp_path, 0))
    assert s.ada and not s.blocked and s.boleh_kirim_order
    assert s.equity == pytest.approx(10000.0)
    assert s.peak_equity == pytest.approx(10500.0)


def test_status_diblokir_menolak_order(tmp_path):
    s = baca_status(tulis_status(tmp_path, 1, state="blocked",
                                 detail="KILL SWITCH: drawdown 17%"))
    assert s.blocked and not s.boleh_kirim_order
    assert "KILL SWITCH" in s.detail


def test_dryrun_yang_melanggar_belum_memblokir(tmp_path):
    """Mode dry-run melaporkan tanpa menutup; blocked tetap 0."""
    s = baca_status(tulis_status(tmp_path, 0, state="violation_dryrun",
                                 detail="LOT MELAMPAUI BATAS"))
    assert not s.blocked and s.boleh_kirim_order
    assert s.state == "violation_dryrun"


# ── Gagal-aman: berkas hilang ────────────────────────────────────────────────

def test_berkas_hilang_memblokir_bila_diwajibkan(tmp_path):
    """Akun REAL: pengaman yang keadaannya tidak diketahui = tidak ada pengaman."""
    s = baca_status(tmp_path / "tidak_ada.csv", require_present=True)
    assert not s.ada and s.blocked and not s.boleh_kirim_order


def test_berkas_hilang_mengizinkan_bila_tidak_diwajibkan(tmp_path):
    """Akun DEMO: memaksa EA terpasang akan mengulang kebuntuan melingkar."""
    s = baca_status(tmp_path / "tidak_ada.csv", require_present=False)
    assert not s.ada and not s.blocked and s.boleh_kirim_order


# ── Gagal-aman: berkas ada tetapi tidak bisa ditafsirkan ─────────────────────

def test_berkas_kosong_diperlakukan_seperti_hilang(tmp_path):
    p = tmp_path / "riskguard_status.csv"
    p.write_text("", encoding="latin-1")
    assert baca_status(p, require_present=True).blocked


def test_hanya_header_tanpa_baris_data(tmp_path):
    p = tmp_path / "riskguard_status.csv"
    p.write_text("timestamp,state,blocked,equity,peak_equity,detail\n",
                 encoding="latin-1")
    assert baca_status(p, require_present=True).blocked


@pytest.mark.parametrize("nilai", ["", "   ", "ya", "NULL", "?", "1.5.2"])
def test_nilai_blocked_tak_terbaca_selalu_memblokir(tmp_path, nilai):
    """INTI GAGAL-AMAN: yang tidak bisa ditafsirkan TIDAK BOLEH dibaca sebagai aman.

    Diuji juga saat require_present=False — ketidakpastian pada berkas yang ADA
    berbeda dari berkas yang tidak ada, dan harus tetap memblokir.
    """
    p = tulis_status(tmp_path, nilai)
    assert baca_status(p, require_present=False).blocked
    assert baca_status(p, require_present=True).blocked


def test_blocked_bernilai_pecahan_tetap_ditafsirkan(tmp_path):
    """EA menulis integer, tetapi '1.0' dari konversi ganda harus tetap terbaca."""
    assert baca_status(tulis_status(tmp_path, "1.0")).blocked
    assert not baca_status(tulis_status(tmp_path, "0.0")).blocked


def test_equity_rusak_tidak_menjatuhkan_pembacaan(tmp_path):
    """Angka rusak jadi None; keputusan blokir tetap ditentukan kolom blocked."""
    s = baca_status(tulis_status(tmp_path, 0, equity="abc", peak=""))
    assert s.ada and not s.blocked
    assert s.equity is None and s.peak_equity is None


# ── Ringkasan untuk log ──────────────────────────────────────────────────────

def test_ringkas_menyebut_alasan_saat_diblokir(tmp_path):
    s = baca_status(tulis_status(tmp_path, 1, state="blocked", detail="LOT > cap"))
    teks = s.ringkas()
    assert "DIBLOKIR" in teks and "LOT > cap" in teks


def test_ringkas_menyebut_drawdown_saat_sehat(tmp_path):
    s = baca_status(tulis_status(tmp_path, 0, equity="9450.00", peak="10500.00"))
    assert "10.00%" in s.ringkas()      # (10500-9450)/10500


def test_ringkas_saat_berkas_tidak_ada(tmp_path):
    s = baca_status(tmp_path / "x.csv", require_present=False)
    assert "tidak ditemukan" in s.ringkas()


# ── Invarian kontrak ─────────────────────────────────────────────────────────

def test_boleh_kirim_order_selalu_kebalikan_blocked():
    for blocked in (True, False):
        s = RiskGuardStatus(ada=True, blocked=blocked)
        assert s.boleh_kirim_order == (not blocked)
