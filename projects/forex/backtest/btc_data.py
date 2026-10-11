"""Pemuatan data BTC/USDT dan spesifikasi/cost khusus simbol.

Data `data/bars_btcusdt_*.csv` beda skema dari data emas:
  - kolom indeks bernama ``timestamp`` (emas: ``datetime``)
  - tidak ada kolom `tick_volume`
  - kolom `spread` berisi NOL SEMUA — nilai PALSU dari sumber, bukan pengukuran.

Jebakan kolom spread nol (detail di `backtest/spread_model.py`):
`SpreadModel.apply_to` menolak menimpa kolom spread yang berisi nilai BUKAN-nol;
kolom all-zero lolos cek itu tapi membuat engine memperdagangkan bar tanpa biaya
sama sekali. Karena itu `load_bars_btc` MENGGUGURKAN kolom `spread` lebih dulu,
baru model spread bisa diisi lewat `apply_to`. Urutan wajib:
    df = load_bars_btc(path)
    df = model.apply_to(df)        # isi kolom spread (satuan POINT)
    run_backtest(..., cost_model=BTC_COST)
`engine.py` me-raise bila `bar_spread_point_size` diisi tanpa kolom `spread`.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from bot.risk import SymbolSpec
from backtest.engine import CostModel

__all__ = ["load_bars_btc", "resample_d1_btc", "BTC_SPEC", "BTC_COST"]


def load_bars_btc(path: Path | str, max_year: int | None = None) -> pd.DataFrame:
    """Baca CSV bar BTC/USDT M15/H4, index DatetimeIndex UTC, urut naik.

    Kolom `spread` nol-palsu DIGUGURKAN — membiarkannya menghasilkan biaya nol
    di `backtest/engine.py` (lihat docstring modul). Potong sampai `max_year`
    bila diberi (inklusif).
    """
    df = pd.read_csv(path, parse_dates=["timestamp"], index_col="timestamp")
    if "spread" in df.columns:
        df = df.drop(columns=["spread"])
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df = df.sort_index()
    if max_year is not None:
        df = df[df.index.year <= max_year]
    return df


def resample_d1_btc(h4: pd.DataFrame) -> pd.DataFrame:
    """Resample bar H4 BTC menjadi bar D1 untuk filter preset swing.

    Sumber keluaran `fetch_btcusdt_external.py` tidak menyediakan bar D1 (emas
    punya `bars_xauusd_ext_d1.csv`; BTC tidak). Bar H4 2017-2025 sudah berindeks
    UTC sehingga aman digabung per hari kalender.
    """
    if len(h4) == 0:
        return h4
    daily = h4.resample("1D").agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    )
    return daily.dropna()


# Spesifikasi broker BTC (Exness `BTCUSDm`): 1 lot = 1 BTC, tick 0,01 USD.
# money_per_price_unit = tick_value / tick_size = 0,01 / 0,01 = 1,0.
# Preseden: `scripts/strength_filter_btc.py` (SPEC yang sama).
BTC_SPEC = SymbolSpec(
    name="BTCUSDm",
    digits=2,
    point=0.01,
    volume_min=0.01,
    volume_step=0.01,
    volume_max=1000.0,
    trade_tick_value=0.01,
    trade_tick_size=0.01,
    trade_stops_level=0,
)

# Biaya BTC. Kolom `spread` (diisi model) dalam satuan POINT; pengali
# `bar_spread_point_size` 0,01 mengubahnya jadi harga (USD), karena
# engine membangun bid/ask dari spread/2 dalam satuan harga.
#
# `spread_points` (dipakai solid-order-block buffer di engine L454, dan
# half_spread bila tanpa bar_spread) dalam satuan Harga juga. Nilai 4,7
# adalah median spread BTC live per desil (≈470 point x 0,01).
# [BELUM DIVERIFIKASI] — diganti data aktual oleh scripts/calibrate_spread_model_btc.py.
BTC_COST = CostModel(
    spread_points=4.7,
    commission_per_lot=0.0,
    slippage_points=0.0,
    swap_long_per_lot_day=0.0,
    swap_short_per_lot_day=0.0,
    bar_spread_point_size=0.01,
)