"""Pembacaan kalender ekonomi dan perhitungan kejutan makro (surprise).

Sumber data: CSV hasil ekspor mql5/ExportCalendar.mq5, karena paket Python
MetaTrader5 tidak mengekspos economic calendar — fungsi kalender hanya ada di
bahasa MQL5.

Paket ini TIDAK BOLEH mengimpor apa pun dari bot.quant (aturan arsitektur #1).

PENCEGAHAN LOOK-AHEAD BIAS
--------------------------
Dua hal yang mudah salah dan keduanya dijaga di modul ini:

1. Event dipakai berdasarkan `released_at` (waktu rilis), BUKAN waktu periode
   datanya. Data CPI bulan Januari baru boleh dipakai pada tanggal rilisnya di
   Februari. Ini aturan arsitektur #5.

2. Normalisasi kejutan memakai simpangan baku dari rilis-rilis SEBELUMNYA saja
   (rolling + shift(1)). Memakai jendela yang menyertakan rilis saat ini berarti
   memakai informasi yang belum tersedia pada saat itu.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from bot.config import FundamentalConfig

__all__ = ["load_calendar", "add_surprise_z", "CALENDAR_COLUMNS"]

CALENDAR_COLUMNS = (
    "released_at",  # UTC, waktu rilis sesungguhnya
    "event_id",     # id stabil dari kalender MT5
    "event_name",
    "currency",
    "impact",       # high | moderate | low
    "actual",
    "forecast",
    "previous",
)


def load_calendar(path: str | Path, cfg: FundamentalConfig) -> pd.DataFrame:
    """Baca CSV kalender, saring ke mata uang & tingkat dampak yang diminta.

    Mengembalikan DataFrame terurut menaik menurut released_at (UTC), hanya berisi
    baris yang punya nilai actual dan forecast — event tanpa forecast tidak bisa
    menghasilkan kejutan yang terukur.
    """
    df = pd.read_csv(path, encoding="latin-1")

    missing = [c for c in CALENDAR_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV kalender kekurangan kolom {missing}")

    df["released_at"] = pd.to_datetime(df["released_at"], utc=True, errors="coerce")
    for col in ("actual", "forecast", "previous"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["impact"] = df["impact"].astype(str).str.strip().str.lower()
    df["currency"] = df["currency"].astype(str).str.strip().str.upper()

    df = df[
        df["released_at"].notna()
        & df["actual"].notna()
        & df["forecast"].notna()
        & df["currency"].isin([c.upper() for c in cfg.currencies])
        & df["impact"].isin([i.lower() for i in cfg.impacts])
    ]

    return (
        df.sort_values("released_at")
        .drop_duplicates(subset=["event_id", "released_at"])
        .reset_index(drop=True)
    )


def add_surprise_z(df: pd.DataFrame, cfg: FundamentalConfig) -> pd.DataFrame:
    """Tambahkan kolom `surprise` dan `z`.

    surprise = actual - forecast
    z        = surprise / simpangan baku surprise pada `z_window` rilis SEBELUMNYA
               dari event yang sama

    Normalisasi per jenis event membuat kejutan CPI dan NFP sebanding dalam satu
    satuan. Baris yang belum punya cukup riwayat menghasilkan z = NaN dan diabaikan
    oleh pemanggil — ini disengaja, bukan diisi nol.
    """
    if df.empty:
        return df.assign(surprise=pd.Series(dtype=float), z=pd.Series(dtype=float))

    out = df.copy()
    out["surprise"] = out["actual"] - out["forecast"]

    # min_periods separuh jendela: cukup riwayat untuk simpangan baku yang berarti,
    # tanpa membuang terlalu banyak rilis awal.
    min_periods = max(3, cfg.z_window // 2)

    def _z(group: pd.Series) -> pd.Series:
        # shift(1) — simpangan baku hanya dari rilis sebelumnya, tidak termasuk
        # rilis saat ini. Inilah pencegahan look-ahead bias-nya.
        std = (
            group.shift(1)
            .rolling(window=cfg.z_window, min_periods=min_periods)
            .std(ddof=1)
        )
        return group / std.replace(0.0, np.nan)

    out["z"] = (
        out.groupby("event_id", sort=False)["surprise"]
        .transform(_z)
        .replace([np.inf, -np.inf], np.nan)
    )

    return out
