"""Konversi arsip kalender Investing.com lokal ke format internal proyek.

SUMBER: `economic calender/investing_economic_calendar_*.csv` (dua file, 1970-1989
dan 1990-2026). Ini arsip yang disediakan pemilik proyek — BUKAN hasil scraping
live dari investing.com (situs itu melarang scraping otomatis).

Mengapa sumber ini lebih baik dari Forex Factory (`data/calendar_ff.csv`):

| | Forex Factory | Investing.com |
|---|---|---|
| `event_id` | MD5 hash dari nama (kami karang) | **kolom asli sumber** |
| Waktu | +03:30 Tehran, dikonversi | **sudah UTC** |
| Nilai | string "167K"/"0.5%", diurai | **sudah float + kolom `unit`** |
| Rentang | 2007-2025 | **1970-2026** |
| Revisi | tidak ada | kolom `revised` |

`event_id` asli itu yang paling penting: `add_surprise_z()` mengelompokkan per
event_id untuk menghitung simpangan baku rolling. Hash dari nama event pecah
begitu sumber mengubah ejaan ("Non-Farm Payrolls" vs "Nonfarm Payrolls"), dan
pecahnya diam-diam — deret terpotong jadi dua, riwayat hilang, z jadi NaN tanpa
satu pun pesan galat.

⚠️ BATASAN YANG TIDAK BISA DIHILANGKAN
--------------------------------------
`occurrence_time` adalah waktu rilis TERJADWAL. Untuk kalender ekonomi keduanya
praktis sama (BLS merilis NFP tepat 13:30 UTC), tetapi tidak identik: rilis
tertunda dan rilis tak terjadwal tidak terwakili. Ini diterima sebagai
`released_at` dengan catatan ini, bukan diasumsikan sempurna.

⚠️ Nilai `actual`/`forecast` adalah nilai FINAL sebagaimana tercatat hari ini,
bukan cetakan pertama. Bila sumber pernah menimpa `actual` dengan angka revisi,
maka `surprise = actual - forecast` memakai angka yang belum ada saat rilis.
Kolom `revised` terpisah menunjukkan sumber ini MEMBEDAKAN keduanya — indikasi
kuat `actual` adalah cetakan pertama — tapi tidak dibuktikan di sini.

TIDAK menambah trial: ini konversi data, bukan pengujian hipotesis.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\convert_investing_calendar.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "economic calender"
OUT = ROOT / "data" / "calendar_investing.csv"

SRC_FILES = (
    "investing_economic_calendar_1970_1989.csv",
    "investing_economic_calendar_1990_2026.csv",
)

# Kolom sumber -> kolom internal (CALENDAR_COLUMNS di bot/news/calendar_feed.py).
# `long_name` sengaja TIDAK dipakai sebagai event_name: ia memuat nama negara
# ("U.S. Capacity Utilization Rate"), sedangkan currency sudah kolom sendiri.
RENAME = {
    "occurrence_time": "released_at",
    "event_id": "event_id",
    "event_name": "event_name",
    "currency": "currency",
    "importance": "impact",
    "actual": "actual",
    "forecast": "forecast",
    "previous": "previous",
}

# `load_calendar()` menyaring pada {high, moderate, low}; sumber ini memakai
# "medium". Dipetakan, bukan disaring habis.
IMPACT_MAP = {"high": "high", "medium": "moderate", "low": "low"}


def baca_satu(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, low_memory=False)

    kurang = [c for c in RENAME if c not in df.columns]
    if kurang:
        raise ValueError(f"{path.name} kekurangan kolom {kurang}")

    out = df[list(RENAME)].rename(columns=RENAME).copy()

    out["released_at"] = pd.to_datetime(
        out["released_at"], utc=True, errors="coerce", format="ISO8601"
    )
    for col in ("actual", "forecast", "previous"):
        out[col] = pd.to_numeric(out[col], errors="coerce")

    out["impact"] = (
        out["impact"].astype(str).str.strip().str.lower().map(IMPACT_MAP)
    )
    out["currency"] = out["currency"].astype(str).str.strip().str.upper()
    out["event_name"] = out["event_name"].astype(str).str.strip()

    return out


def main() -> int:
    if not SRC_DIR.exists():
        print(f"GAGAL: {SRC_DIR} tidak ada")
        return 1

    frames = []
    for name in SRC_FILES:
        path = SRC_DIR / name
        if not path.exists():
            print(f"  LEWAT: {name} tidak ada")
            continue
        df = baca_satu(path)
        print(f"  {name}: {len(df):,} baris mentah")
        frames.append(df)

    if not frames:
        print("GAGAL: tidak ada file sumber yang terbaca")
        return 1

    cal = pd.concat(frames, ignore_index=True)
    n_mentah = len(cal)

    # Buang baris yang tidak bisa dipakai. Dilaporkan per sebab, bukan sebagai
    # satu angka "dibuang N" — kalau suatu saat salah satu sebab meledak, itu
    # harus terlihat, bukan tersembunyi di dalam total.
    n_no_time = cal["released_at"].isna().sum()
    n_no_impact = cal["impact"].isna().sum()
    cal = cal[cal["released_at"].notna() & cal["impact"].notna()]

    # `load_calendar()` sendiri yang menyaring actual/forecast NaN dan mata uang.
    # Di sini tidak disaring supaya file konversi tetap superset — penyaringan
    # dilakukan sekali, di satu tempat.
    n_no_actual = cal["actual"].isna().sum()
    n_no_forecast = cal["forecast"].isna().sum()

    cal = (
        cal.sort_values("released_at")
        .drop_duplicates(subset=["event_id", "released_at"])
        .reset_index(drop=True)
    )

    cal["released_at"] = cal["released_at"].dt.strftime("%Y-%m-%d %H:%M:%S")

    OUT.parent.mkdir(exist_ok=True)
    # latin-1: `load_calendar()` membaca dengan encoding itu (warisan MQL5
    # FILE_ANSI). Nama event bisa memuat karakter di luar latin-1 (mis. tanda
    # kutip melengkung); `errors="replace"` di sini akan MENGUBAH nama event
    # secara diam-diam, jadi dipakai transliterasi eksplisit lebih dulu.
    cal["event_name"] = (
        cal["event_name"]
        .str.replace("’", "'", regex=False)
        .str.replace("‘", "'", regex=False)
        .str.replace("“", '"', regex=False)
        .str.replace("”", '"', regex=False)
        .str.replace("–", "-", regex=False)
        .str.replace("—", "-", regex=False)
    )
    cal.to_csv(OUT, index=False, encoding="latin-1", errors="replace")

    print()
    print("=" * 76)
    print(f"Baris mentah        : {n_mentah:,}")
    print(f"  dibuang tanpa waktu   : {n_no_time:,}")
    print(f"  dibuang impact asing  : {n_no_impact:,}")
    print(f"Baris tersimpan     : {len(cal):,}")
    print(f"  tanpa actual          : {n_no_actual:,} "
          f"(disaring nanti oleh load_calendar)")
    print(f"  tanpa forecast        : {n_no_forecast:,} "
          f"(disaring nanti oleh load_calendar)")
    print()
    print(f"Rentang : {cal['released_at'].iloc[0]} s.d. "
          f"{cal['released_at'].iloc[-1]}")
    print(f"Event unik : {cal['event_id'].nunique():,}")
    print()
    print("Per impact:")
    for k, v in cal["impact"].value_counts().items():
        print(f"  {k:<10} {v:>9,}")
    print()
    print("Mata uang teratas:")
    for k, v in cal["currency"].value_counts().head(8).items():
        print(f"  {k:<10} {v:>9,}")
    print()

    # Cakupan USD high-impact pada rentang data harga proyek (2009-2026) —
    # ini yang benar-benar dipakai Jalur A, jadi ini yang dilaporkan.
    usd_hi = cal[(cal["currency"] == "USD") & (cal["impact"] == "high")]
    usd_hi_mod = cal[(cal["currency"] == "USD")
                     & (cal["impact"].isin(["high", "moderate"]))]
    print(f"USD high            : {len(usd_hi):,}")
    print(f"USD high+moderate   : {len(usd_hi_mod):,}")

    print()
    print(f"Tersimpan: {OUT}  ({OUT.stat().st_size / 1024 / 1024:.1f} MB)")
    print("=" * 76)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
