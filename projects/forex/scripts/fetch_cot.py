"""Ubah arsip COT CFTC mentah menjadi data/cot.csv yang dipahami
bot/news/sentiment_feed.py.

Sumber: https://www.cftc.gov/files/dea/history/deacot<TAHUN>.zip -- data publik
pemerintah AS, gratis, tanpa login. File ZIP mentah ada di data/cot_raw/.

PENCEGAHAN LOOK-AHEAD BIAS (bagian terpenting modul ini)
--------------------------------------------------------
File CFTC HANYA memuat tanggal "as of" (posisi per hari Selasa). TIDAK ADA kolom
tanggal publikasi. Laporan Selasa itu baru dirilis ke publik **Jumat pukul 15:30
waktu New York** -- jeda ~3 hari.

Memakai tanggal "as of" sebagai waktu ketersediaan data = memakai informasi 3
hari sebelum benar-benar ada. Itu look-ahead bias klasik, dan pada backtest
akan terlihat seperti "edge" yang sesungguhnya mustahil ditangkap live.

Karena itu `released_at` DITURUNKAN: as_of + 3 hari, pukul 20:30 UTC.
20:30 UTC = 15:30 EST (musim dingin). Saat EDT (musim panas) rilis sebenarnya
jatuh 19:30 UTC, jadi asumsi ini membuat data dianggap tersedia 1 jam LEBIH
LAMBAT dari kenyataan -- arah kesalahan yang aman (konservatif).

KETERBATASAN YANG DIAKUI: bila hari libur federal AS menggeser publikasi ke
Senin, rilis sebenarnya LEBIH LAMBAT dari asumsi +3 hari. Pada minggu-minggu itu
ada sisa risiko look-ahead beberapa hari. Ini dicatat sebagai batasan yang
diketahui, bukan diabaikan diam-diam.

Jalankan:
    .venv/Scripts/python.exe scripts/fetch_cot.py
"""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RAW_DIR = Path("data/cot_raw")
OUT_PATH = Path("data/cot.csv")

GOLD_CONTRACT = "GOLD - COMMODITY EXCHANGE INC."
COL_DATE = "As of Date in Form YYYY-MM-DD"
COL_LONG = "Noncommercial Positions-Long (All)"
COL_SHORT = "Noncommercial Positions-Short (All)"

# Jeda publikasi CFTC: posisi Selasa -> rilis Jumat 15:30 ET.
RELEASE_LAG_DAYS = 3
RELEASE_HOUR_UTC = 20
RELEASE_MINUTE_UTC = 30


def main() -> int:
    print("=" * 60)
    print("PARSING ARSIP COT CFTC -> data/cot.csv")
    print("=" * 60)

    zips = sorted(RAW_DIR.glob("deacot*.zip"))
    if not zips:
        print(f"GAGAL: tidak ada file deacot*.zip di {RAW_DIR}")
        return 1

    frames: list[pd.DataFrame] = []
    for zpath in zips:
        with zipfile.ZipFile(zpath) as z:
            name = z.namelist()[0]
            with z.open(name) as f:
                df = pd.read_csv(
                    io.TextIOWrapper(f, encoding="utf-8", errors="replace"), low_memory=False
                )
        contract_col = df.columns[0]
        gold = df[df[contract_col].astype(str).str.strip() == GOLD_CONTRACT]
        print(f"{zpath.name}: {len(df):,} baris total, {len(gold)} baris emas")
        if not gold.empty:
            frames.append(gold)

    if not frames:
        print(f"GAGAL: kontrak {GOLD_CONTRACT!r} tidak ditemukan di arsip mana pun")
        return 1

    gold = pd.concat(frames, ignore_index=True)

    missing = [c for c in (COL_DATE, COL_LONG, COL_SHORT) if c not in gold.columns]
    if missing:
        print(f"GAGAL: kolom yang dibutuhkan tidak ada: {missing}")
        return 1

    out = pd.DataFrame(
        {
            "report_date": pd.to_datetime(gold[COL_DATE], errors="coerce"),
            "noncommercial_long": pd.to_numeric(gold[COL_LONG], errors="coerce"),
            "noncommercial_short": pd.to_numeric(gold[COL_SHORT], errors="coerce"),
        }
    ).dropna()

    out["released_at"] = (
        out["report_date"]
        + pd.Timedelta(days=RELEASE_LAG_DAYS)
        + pd.Timedelta(hours=RELEASE_HOUR_UTC, minutes=RELEASE_MINUTE_UTC)
    ).dt.tz_localize("UTC")

    out["net_position"] = out["noncommercial_long"] - out["noncommercial_short"]
    out = (
        out.sort_values("released_at")
        .drop_duplicates(subset=["report_date"], keep="last")
        .reset_index(drop=True)
    )
    out = out[["released_at", "report_date", "noncommercial_long", "noncommercial_short", "net_position"]]

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_PATH, index=False)

    print(f"\n{len(out)} laporan mingguan -> {OUT_PATH}")
    print(f"Rentang: {out['report_date'].min().date()} s.d. {out['report_date'].max().date()}")
    print(f"Posisi bersih: min {out['net_position'].min():,.0f} | "
          f"maks {out['net_position'].max():,.0f} | terakhir {out['net_position'].iloc[-1]:,.0f}")
    print("\nCatatan: released_at = as_of + 3 hari @ 20:30 UTC (jeda publikasi CFTC).")
    print("Libur federal AS bisa menggeser rilis lebih lambat -- batasan yang diakui.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
