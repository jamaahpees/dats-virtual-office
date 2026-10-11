"""Unduh dan konversi dataset BTC/USDT dari HuggingFace.

Dataset: https://huggingface.co/datasets/WinkingFace/CryptoLM-Bitcoin-BTC-USDT
Format asli: Parquet per bulan, data menit, kolom OHLCV + indikator pre-computed.
Hanya kolom raw (timestamp, open, high, low, close, volume) yang dipakai — indikator
dibuang dan akan dihitung ulang oleh pipeline bot.

Output yang dihasilkan:
  data/bars_btcusdt_m15.csv  — M15 (diresample dari M1)
  data/bars_btcusdt_h4.csv   — H4 (diresample dari M1)

CATATAN PENTING:
  - Ini aset BERBEDA dari XAUUSD. Semua parameter risiko, spesifikasi simbol,
    dan kalibrasi spread wajib dikalibrasi ulang untuk BTC sebelum dipakai live.
  - `contract_size`, `tick_value`, `volume_min` BTC berbeda dari emas.
  - BTC diperdagangkan 24/7 termasuk akhir pekan — filter weekend M15/H4 tidak
    diterapkan di sini (berbeda dari emas).
  - Spread tidak tersedia di dataset ini; kolom 'spread' diisi 0. Backtest
    dengan data ini memerlukan CostModel yang eksplisit dikonfigurasi per simbol.
  - Tujuan: uji multi-instrumen (RENCANA.md §1.3), BUKAN validasi strategi BTC.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_btcusdt_external.py
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

warnings.filterwarnings("ignore", message=".*symlinks.*")

DATA_DIR = Path("data")


def download_all_months() -> pd.DataFrame:
    """Unduh semua parquet dari HuggingFace, kembalikan DataFrame M1 gabungan."""
    try:
        from huggingface_hub import hf_hub_download, list_repo_files
    except ImportError:
        print("GAGAL: huggingface_hub tidak terinstal. Jalankan:")
        print("  .venv\\Scripts\\pip install huggingface_hub")
        sys.exit(1)

    repo_id = "WinkingFace/CryptoLM-Bitcoin-BTC-USDT"
    files = [f for f in list_repo_files(repo_id, repo_type="dataset")
             if f.startswith("data/") and f.endswith(".parquet")]
    files.sort()
    print(f"Dataset: {repo_id}")
    print(f"Jumlah berkas: {len(files)} bulan")

    dfs: list[pd.DataFrame] = []
    for fname in files:
        print(f"  Mengunduh {fname}...", end=" ", flush=True)
        local = hf_hub_download(repo_id, fname, repo_type="dataset")
        df = pd.read_parquet(local, columns=["timestamp", "open", "high", "low", "close", "volume"])
        # Konversi tipe
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        dfs.append(df)
        print(f"{len(df):,} menit")

    combined = pd.concat(dfs, ignore_index=True)
    return combined


def to_utc_indexed(m1_raw: pd.DataFrame) -> pd.DataFrame:
    """Set index ke UTC timestamp, deduplicate, sort."""
    m1 = m1_raw.copy()
    m1["timestamp"] = pd.to_datetime(m1["timestamp"], utc=True)
    m1 = m1.set_index("timestamp").sort_index()
    m1 = m1.dropna(subset=["open", "high", "low", "close"])
    m1 = m1[~m1.index.duplicated(keep="last")]
    return m1


def resample_ohlcv(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Resample M1 → timeframe yang diminta."""
    ohlcv = m1[["open", "high", "low", "close", "volume"]].resample(rule).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }).dropna(subset=["open"])
    # Spread 0 — tidak tersedia di sumber; wajib dikonfigurasi di CostModel
    ohlcv["spread"] = 0
    # Hapus bar flat (range nol)
    ohlcv = ohlcv[ohlcv["high"] > ohlcv["low"]]
    return ohlcv


def validasi_dasar(df: pd.DataFrame, label: str) -> None:
    n_null = df[["open", "high", "low", "close"]].isnull().sum().sum()
    n_dup = df.index.duplicated().sum()
    sorted_ok = df.index.is_monotonic_increasing
    print(f"  {label}: {len(df):,} bar | null={n_null} | duplikat={n_dup} | terurut={sorted_ok}")


def main() -> int:
    print("=" * 70)
    print("FETCH BTC/USDT EKSTERNAL — HuggingFace WinkingFace/CryptoLM-Bitcoin-BTC-USDT")
    print("=" * 70)

    m1_raw = download_all_months()
    print(f"\nTotal M1 raw: {len(m1_raw):,} menit")

    print("Menyusun index UTC...")
    m1 = to_utc_indexed(m1_raw)
    print(f"Rentang: {m1.index[0]} s.d. {m1.index[-1]}")

    print("\nResample ke M15...")
    m15 = resample_ohlcv(m1, "15min")
    validasi_dasar(m15, "M15")

    print("\nResample ke H4...")
    h4 = resample_ohlcv(m1, "4h")
    validasi_dasar(h4, "H4")

    DATA_DIR.mkdir(exist_ok=True)
    out_m15 = DATA_DIR / "bars_btcusdt_m15.csv"
    out_h4 = DATA_DIR / "bars_btcusdt_h4.csv"
    m15.to_csv(out_m15)
    h4.to_csv(out_h4)

    print(f"\nDisimpan:")
    print(f"  {out_m15}  ({out_m15.stat().st_size / 1e6:.1f} MB)")
    print(f"  {out_h4}  ({out_h4.stat().st_size / 1e6:.1f} MB)")

    print("\n" + "=" * 70)
    print("CATATAN:")
    print("  - Spread diisi 0 — tidak tersedia di sumber.")
    print("  - BTC diperdagangkan 24/7 — tidak ada filter weekend.")
    print("  - Spesifikasi simbol BTC wajib dikalibrasi sebelum backtest live.")
    print("  - Data ini untuk R&D multi-instrumen, BUKAN validasi strategi.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
