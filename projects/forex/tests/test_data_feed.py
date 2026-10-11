"""Uji bot.quant.data_feed.

rates_to_dataframe adalah fungsi murni, diuji tanpa koneksi MT5 sama sekali.
fetch_rates butuh koneksi -- hanya jalur kegagalan bersihnya yang diuji di sini
(dibuktikan manual: tanpa initialize(), copy_rates_from_pos() mengembalikan None
dengan last_error() "No IPC connection", bukan crash)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bot.mt5_client import Mt5ConnectionError
from bot.quant.data_feed import fetch_rates, rates_to_dataframe

RATES_DTYPE = [
    ("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"),
    ("tick_volume", "i8"), ("spread", "i4"), ("real_volume", "i8"),
]


def synthetic_rates(n: int = 10, start_epoch: int = 1_700_000_000, step_sec: int = 900) -> np.ndarray:
    arr = np.zeros(n, dtype=RATES_DTYPE)
    for i in range(n):
        t = start_epoch + i * step_sec
        price = 2000.0 + i
        arr[i] = (t, price, price + 1.0, price - 1.0, price + 0.5, 100, 20, 0)
    return arr


def test_rates_to_dataframe_produces_utc_datetimeindex():
    df = rates_to_dataframe(synthetic_rates(5))
    assert isinstance(df.index, pd.DatetimeIndex)
    assert df.index.tz is not None
    assert str(df.index.tz) == "UTC"


def test_rates_to_dataframe_is_sorted_ascending():
    df = rates_to_dataframe(synthetic_rates(5))
    assert df.index.is_monotonic_increasing


def test_rates_to_dataframe_sorts_even_if_input_reversed():
    reversed_rates = synthetic_rates(5)[::-1].copy()
    df = rates_to_dataframe(reversed_rates)
    assert df.index.is_monotonic_increasing
    assert df["close"].iloc[0] < df["close"].iloc[-1]  # urutan harga ikut benar, bukan cuma indeks


def test_rates_to_dataframe_deduplicates_keeping_last():
    rates = synthetic_rates(5)
    rates[1]["time"] = rates[0]["time"]  # duplikasi timestamp
    rates[1]["close"] = 9999.0
    df = rates_to_dataframe(rates)
    assert len(df) == 4  # satu duplikat terbuang
    assert df["close"].iloc[0] == 9999.0  # yang disimpan adalah kemunculan terakhir


def test_rates_to_dataframe_keeps_expected_columns():
    df = rates_to_dataframe(synthetic_rates(3))
    for col in ("open", "high", "low", "close", "tick_volume", "spread", "real_volume"):
        assert col in df.columns
    assert "time" not in df.columns  # sudah jadi index, bukan kolom


def test_rates_to_dataframe_rejects_empty_array():
    with pytest.raises(ValueError, match="kosong"):
        rates_to_dataframe(np.array([], dtype=RATES_DTYPE))


def test_rates_to_dataframe_rejects_none():
    with pytest.raises(ValueError, match="kosong"):
        rates_to_dataframe(None)


def test_rates_to_dataframe_rejects_missing_columns():
    bad = np.zeros(3, dtype=[("time", "i8"), ("close", "f8")])
    with pytest.raises(ValueError, match="kekurangan kolom"):
        rates_to_dataframe(bad)


# ── fetch_rates: jalur kegagalan bersih tanpa koneksi ────────────────────────

def test_fetch_rates_rejects_unknown_timeframe_before_touching_mt5():
    with pytest.raises(ValueError, match="timeframe"):
        fetch_rates("XAUUSD", "M999_TIDAK_ADA", 10)


def test_fetch_rates_raises_clean_error_without_active_connection():
    """Tanpa mt5.initialize(), panggilan ini harus gagal sebagai
    Mt5ConnectionError yang jelas -- bukan None yang lolos ke pemanggil, dan
    bukan exception mentah dari paket MetaTrader5.

    Kegagalan bisa datang dari symbol_select() ATAU copy_rates_from_pos()
    tergantung yang mana lebih dulu menyentuh IPC -- keduanya sah, yang wajib
    adalah error-nya Mt5ConnectionError, bukan traceback mentah."""
    with pytest.raises(Mt5ConnectionError):
        fetch_rates("XAUUSD", "M15", 10)
