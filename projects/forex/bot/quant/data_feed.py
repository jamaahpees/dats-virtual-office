"""Adaptor data historis MT5 -> DataFrame OHLC yang dipakai bot.quant.view.

Paket ini TIDAK BOLEH mengimpor apa pun dari bot.news (aturan arsitektur #1).

Fungsi konversi (`rates_to_dataframe`) murni dan diuji tanpa koneksi MT5 sama
sekali. Fungsi pengambilan (`fetch_rates`) butuh terminal yang sudah connect()
lewat bot.mt5_client — tanpa itu, ia gagal bersih dengan Mt5ConnectionError,
bukan crash mentah (dibuktikan: tanpa initialize(), copy_rates_from_pos()
mengembalikan None dengan last_error() "No IPC connection").
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from bot.mt5_client import Mt5ConnectionError

__all__ = [
    "rates_to_dataframe",
    "fetch_rates",
    "save_m1_cache",
    "TIMEFRAME_CONSTANTS",
]

# Nama timeframe di bot.config -> nama konstanta MT5 yang sesuai. Dipetakan lewat
# getattr() lazy di dalam fetch_rates(), bukan di level modul, supaya file ini
# tetap bisa diimpor untuk pengujian murni tanpa bergantung ke detail internal
# paket MetaTrader5.
TIMEFRAME_CONSTANTS = {
    "M1": "TIMEFRAME_M1", "M5": "TIMEFRAME_M5", "M15": "TIMEFRAME_M15",
    "M30": "TIMEFRAME_M30", "H1": "TIMEFRAME_H1", "H4": "TIMEFRAME_H4", "D1": "TIMEFRAME_D1",
}

_RATE_COLUMNS = ("open", "high", "low", "close", "tick_volume", "spread", "real_volume")


def rates_to_dataframe(rates: np.ndarray) -> pd.DataFrame:
    """Ubah keluaran mentah mt5.copy_rates_from_pos() menjadi DataFrame OHLC.

    `time` dari MT5 adalah epoch UTC dalam detik -- dikonversi ke DatetimeIndex
    UTC dan diurutkan menaik, sesuai kebutuhan build_technical_view (aturan
    arsitektur #4: hanya bar tertutup terurut yang boleh dipakai).
    """
    if rates is None or len(rates) == 0:
        raise ValueError("rates kosong -- tidak ada yang bisa dikonversi")

    df = pd.DataFrame(rates)
    missing = [c for c in ("time", "open", "high", "low", "close") if c not in df.columns]
    if missing:
        raise ValueError(f"rates kekurangan kolom {missing}")

    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.set_index("time").sort_index()
    df = df[~df.index.duplicated(keep="last")]

    keep = [c for c in _RATE_COLUMNS if c in df.columns]
    return df[keep]


def fetch_rates(symbol: str, timeframe_name: str, count: int) -> pd.DataFrame:
    """Tarik `count` bar terakhir dari terminal yang SUDAH connect() (lihat
    bot.mt5_client.connect). timeframe_name salah satu kunci TIMEFRAME_CONSTANTS.
    """
    import MetaTrader5 as mt5

    const_name = TIMEFRAME_CONSTANTS.get(timeframe_name)
    if const_name is None:
        raise ValueError(
            f"timeframe tidak dikenal: {timeframe_name!r}. Pilihan: {sorted(TIMEFRAME_CONSTANTS)}"
        )
    timeframe = getattr(mt5, const_name)

    # Simbol yang belum tampil di Market Watch membuat copy_rates_from_pos gagal
    # (terverifikasi: -2 "Invalid params" tanpa ini). symbol_select aman dipanggil
    # berulang -- tidak berefek samping bila simbol sudah terpilih.
    if not mt5.symbol_select(symbol, True):
        code, desc = mt5.last_error()
        raise Mt5ConnectionError(f"symbol_select({symbol!r}) gagal (kode {code}: {desc})")

    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        code, desc = mt5.last_error()
        raise Mt5ConnectionError(
            f"copy_rates_from_pos({symbol!r}, {timeframe_name}, count={count}) gagal "
            f"(kode {code}: {desc}). Pastikan sudah connect() dan simbol terpilih "
            f"(mt5.symbol_select)."
        )
    return rates_to_dataframe(rates)


def save_m1_cache(
    df: pd.DataFrame,
    path: str | Path,
    max_rows: int = 100_000,
) -> None:
    """Simpan bar M1 sebagai cache live untuk panel heatmap MTF.

    Murni — tanpa koneksi MT5, teruji. Baris terbaru berada di paling bawah
    (kronologis), kolom temporal bernama `time` (string UTC), memakai bentuk
    yang sama dengan file deposit. Menulis atomic (temp + rename) supaya
    pembaca (dashboard/status_app, bot.quant.confluence) tidak pernah melihat
    file setengah tertulis. Hanya bar TERTUTUP yang boleh ada di sini — pemanggil
    harus membuang bar berjalan sebelum memanggil fungsi ini.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    cols = [c for c in ("open", "high", "low", "close", "tick_volume") if c in df.columns]
    out = df[cols].copy()
    if out.empty:
        # Tolak menulis file kosong: heatmap mengartikan ketiadaan file sebagai
        # "belum ada data", sehingga kosong-live tidak boleh menyamar sebagai
        # file yang sudah berisi (pola galat-dipetakan-ke-kosong).
        return
    if len(out) > max_rows:
        out = out.iloc[-max_rows:]

    out = out.reset_index()
    tcol = next((c for c in ("time", "datetime", "index") if c in out.columns), None)
    if tcol is not None and tcol != "time":
        out = out.rename(columns={tcol: "time"})
    out["time"] = pd.to_datetime(out["time"], utc=True).dt.strftime("%Y-%m-%d %H:%M:%S%z")

    fd, tmp = tempfile.mkstemp(
        dir=str(path.parent), prefix=path.stem + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            out.to_csv(fh, index=False)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
