"""Sentimen pasar terukur: posisi spekulan dari laporan COT CFTC.

Ini yang dipakai sebagai "sentimen pasar" pada proyek ini, menggantikan sentiment
scoring dari teks berita (PDF #2 Bab 20). Alasannya tercatat di BUKU_PUTIH.md
bagian 10: tanpa arsip berita point-in-time, backtest NLP headline pasti bocor
look-ahead bias. COT sebaliknya gratis, mingguan, dan arsipnya panjang.

COT index = persentil posisi bersih non-commercial terhadap jendela beberapa tahun.
Posisi ekstrem secara tradisional dibaca sebagai kontra-indikator, tetapi seperti
komponen makro, ARAH efeknya diukur dari data, tidak diasumsikan.

Catatan frekuensi: COT mingguan sementara strategi berjalan di M15. Komponen ini
karena itu diperlakukan sebagai bias rezim jangka panjang, bukan pemicu entry.

PENCEGAHAN LOOK-AHEAD BIAS
--------------------------
Laporan COT dirilis Jumat untuk posisi per Selasa — ada jeda sekitar tiga hari.
Modul ini memakai kolom `released_at`, bukan tanggal laporan. Memakai tanggal
laporan berarti memakai data tiga hari sebelum tersedia.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from bot.config import FundamentalConfig

__all__ = ["load_cot", "add_cot_index", "COT_COLUMNS"]

COT_COLUMNS = (
    "released_at",       # UTC, waktu laporan dipublikasikan CFTC
    "report_date",       # tanggal posisi (Selasa) — hanya untuk rujukan, TIDAK dipakai logika
    "noncommercial_long",
    "noncommercial_short",
)


def load_cot(path: str | Path) -> pd.DataFrame:
    """Baca arsip COT untuk emas dan hitung posisi bersih spekulan."""
    df = pd.read_csv(path)

    missing = [c for c in COT_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV COT kekurangan kolom {missing}")

    df["released_at"] = pd.to_datetime(df["released_at"], utc=True, errors="coerce")
    for col in ("noncommercial_long", "noncommercial_short"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df[df["released_at"].notna()].copy()
    df["net_position"] = df["noncommercial_long"] - df["noncommercial_short"]

    return (
        df[df["net_position"].notna()]
        .sort_values("released_at")
        .drop_duplicates(subset=["released_at"], keep="last")
        .reset_index(drop=True)
    )


def add_cot_index(df: pd.DataFrame, cfg: FundamentalConfig) -> pd.DataFrame:
    """Tambahkan kolom `cot_index` (0..1) dan `cot_centered` (-1..+1).

    cot_index adalah persentil posisi bersih saat ini terhadap jendela
    `cot_percentile_window_years` tahun ke belakang. Nilai 1,0 berarti posisi long
    spekulan paling ekstrem dalam jendela itu.

    cot_centered = 2 * cot_index - 1, sehingga sebanding dengan skala bias lain
    (-1..+1). Tanda akhir pengaruhnya terhadap harga tetap ditentukan oleh koefisien
    yang diestimasi dari data, bukan oleh modul ini.
    """
    if df.empty:
        return df.assign(
            cot_index=pd.Series(dtype=float),
            cot_centered=pd.Series(dtype=float),
        )

    out = df.copy()
    if "net_position" not in out.columns:
        # Pemanggil yang membangun DataFrame sendiri (mis. untuk pengujian atau
        # data sintetis) mudah lupa net_position dihitung load_cot(), bukan di
        # sini -- dihitung otomatis kalau kolom mentahnya tersedia, daripada
        # gagal dengan KeyError yang tidak jelas asalnya.
        required = {"noncommercial_long", "noncommercial_short"}
        if not required.issubset(out.columns):
            raise ValueError(
                "add_cot_index butuh kolom 'net_position', atau keduanya "
                f"{sorted(required)} untuk menghitungnya sendiri."
            )
        out["net_position"] = out["noncommercial_long"] - out["noncommercial_short"]

    # ~52 laporan per tahun.
    window = max(26, int(cfg.cot_percentile_window_years * 52))
    min_periods = max(26, window // 4)

    # Persentil dihitung terhadap jendela yang MENYERTAKAN nilai saat ini — ini benar,
    # karena begitu laporan dirilis, nilainya memang sudah tersedia. Yang dijaga adalah
    # tidak ada nilai MASA DEPAN yang masuk, dan rolling ke belakang menjamin itu.
    out["cot_index"] = (
        out["net_position"]
        .rolling(window=window, min_periods=min_periods)
        .rank(pct=True)
    )
    out["cot_centered"] = 2.0 * out["cot_index"] - 1.0

    return out
