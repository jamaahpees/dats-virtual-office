"""Penyiapan data out-of-sample yang dipakai bersama oleh skrip backtest.

Kenapa modul ini ada. `scripts/full_backtest.py` dan `scripts/calibrate_risk_limits.py`
harus melihat data yang PERSIS SAMA: split latih/uji yang sama, beta yang diestimasi
dari potongan latih yang sama, warmup yang sama. Kalau masing-masing menyalin langkah
penyiapannya sendiri, keduanya bisa menyimpang tanpa ketahuan — dan limit risiko akan
dikalibrasi terhadap backtest yang bukan backtest yang dilaporkan. Satu definisi di
sini membuat penyimpangan itu mustahil.

Modul ini murni: membaca CSV dan menghitung, tidak menyentuh API MT5 sama sekali.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from bot.account_profiles import apply_scale, profile
from bot.config import CONFIG, Config
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.event_study import EventBeta, estimate_betas, forward_returns
from bot.news.intermarket import (
    estimate_intermarket_coefficient,
    intermarket_bias_series,
    load_intermarket_bars,
    regime_score,
)
from bot.news.sentiment_feed import add_cot_index, load_cot
from bot.risk import SymbolSpec
from backtest.engine import CostModel

__all__ = [
    "WARMUP_BARS",
    "INITIAL_EQUITY",
    "TRAIN_RATIO",
    "SPEC",
    "COST",
    "OosInputs",
    "prepare_oos_inputs",
]

# Harus >= max(ema_slow=50, adx_period*3=42, atr_period*3=42)
WARMUP_BARS = 60
# $1000 terlalu kecil: volume_min=0.01 lot tidak terpenuhi saat ATR M15 > 5
INITIAL_EQUITY = 10_000.0
TRAIN_RATIO = 0.70  # proporsi bar M15 yang dipakai estimasi beta

# Spesifikasi XAUUSDm, diverifikasi verify_fase0.py (2026-09-05).
# Broker/simbol lain WAJIB dikalibrasi ulang -- angka ini tidak boleh diwarisi.
SPEC = SymbolSpec(
    name="XAUUSDm", digits=3, point=0.001, volume_min=0.01, volume_step=0.01,
    volume_max=200.0, trade_tick_value=0.1, trade_tick_size=0.001,
    trade_stops_level=0,
)
COST = CostModel(
    spread_points=0.26, commission_per_lot=0.0, slippage_points=0.05,
    swap_long_per_lot_day=0.0, swap_short_per_lot_day=0.0,
    bar_spread_point_size=0.001,
)


@dataclass
class OosInputs:
    """Semua yang dibutuhkan `run_all_scenarios`, plus konteks untuk pelaporan."""

    m15_full: pd.DataFrame
    m15_train: pd.DataFrame
    m15_test: pd.DataFrame
    m15_oos: pd.DataFrame  # potongan uji TANPA warmup -- untuk pembanding beli-tahan
    h4: pd.DataFrame
    calendar: pd.DataFrame
    cot: pd.DataFrame
    betas: dict[str, EventBeta]
    cot_coefficient: float | None
    intermarket_bias: pd.Series | None
    split_ts: pd.Timestamp
    notes: list[str] = field(default_factory=list)

    @property
    def years_oos(self) -> float:
        return (self.m15_oos.index[-1] - self.m15_oos.index[0]).days / 365.25


def estimate_cot_coefficient(
    cot: pd.DataFrame, m15_train: pd.DataFrame, min_abs_tstat: float = 1.5
) -> tuple[float | None, str]:
    """OLS sederhana: return emas 5 hari ke depan ~ cot_centered, data LATIH saja.

    Mengembalikan (koefisien, penjelasan). Koefisien None bila data kurang dari 8
    observasi atau |t| di bawah ambang -- gerbang signifikansi yang sama seperti
    komponen Jalur A lainnya.
    """
    if cot.empty or "cot_centered" not in cot.columns:
        return None, "COT kosong"

    prices = m15_train["close"].copy()
    prices.index = pd.to_datetime(prices.index, utc=True)
    window_min = 5 * 24 * 60  # 5 hari; pasar tutup malam, ffill menangani gap

    work = cot[
        (cot["released_at"] >= prices.index[0]) & (cot["released_at"] <= prices.index[-1])
    ].copy()
    if len(work) < 8:
        return None, f"hanya {len(work)} laporan COT di periode latih (<8)"

    fwd = forward_returns(work["released_at"], prices, window_min)
    mask = work["cot_centered"].notna() & fwd.notna()
    x = work.loc[mask, "cot_centered"].to_numpy(dtype=float)
    y = fwd[mask].to_numpy(dtype=float)
    if len(x) < 8:
        return None, f"hanya {len(x)} observasi terpakai (<8)"

    x_mean, y_mean = x.mean(), y.mean()
    sxx = ((x - x_mean) ** 2).sum()
    if sxx <= 0:
        return None, "varians cot_centered nol"

    beta = ((x - x_mean) * (y - y_mean)).sum() / sxx
    resid = y - (y_mean - beta * x_mean + beta * x)
    dof = len(x) - 2
    if dof <= 0:
        return None, "derajat bebas nol"
    sse = float((resid ** 2).sum())
    se_beta = np.sqrt((sse / dof) / sxx) if sse > 0 else 0.0
    tstat = beta / se_beta if se_beta > 0 else float("nan")

    catatan = f"COT OLS: beta={beta:.6f}, t-stat={tstat:.2f}, n={len(x)}"
    if not np.isfinite(tstat) or abs(tstat) < min_abs_tstat:
        return None, catatan + f" -> tidak signifikan (|t| < {min_abs_tstat}), dinonaktifkan"
    return float(beta), catatan


def prepare_oos_inputs(
    data_dir: Path | str = "data", cfg: Config = CONFIG
) -> OosInputs:
    """Muat data, pisahkan latih/uji, estimasi seluruh koefisien Jalur A dari LATIH.

    Koefisien yang diestimasi dari data latih TIDAK DISENTUH lagi saat backtest
    data uji -- inilah yang mencegah look-ahead bias di sisi parameter.
    """
    data_dir = Path(data_dir)
    notes: list[str] = []

    m15_full = pd.read_csv(data_dir / "bars_m15.csv", index_col=0, parse_dates=True)
    h4 = pd.read_csv(data_dir / "bars_h4.csv", index_col=0, parse_dates=True)

    n_train = int(len(m15_full) * TRAIN_RATIO)
    m15_train = m15_full.iloc[:n_train]
    m15_test = m15_full.iloc[n_train - WARMUP_BARS:]  # +warmup agar indikator stabil
    m15_oos = m15_full.iloc[n_train:]
    split_ts = m15_train.index[-1]

    fcfg = cfg.fundamental
    cal = add_surprise_z(load_calendar(data_dir / "calendar.csv", fcfg), fcfg)

    cot = pd.DataFrame()
    cot_path = data_dir / "cot.csv"
    if cot_path.exists():
        cot = add_cot_index(load_cot(cot_path), fcfg)
    else:
        notes.append(f"{cot_path} tidak ada - komponen COT nonaktif")

    # ── Beta event-study, dari kalender yang rilis <= akhir periode latih ──────
    prices_train = m15_train["close"].copy()
    prices_train.index = pd.to_datetime(prices_train.index, utc=True)
    split_utc = pd.Timestamp(split_ts)
    split_utc = split_utc.tz_localize("UTC") if split_utc.tzinfo is None else split_utc.tz_convert("UTC")
    betas = estimate_betas(cal[cal["released_at"] <= split_utc], prices_train, fcfg)

    cot_coefficient: float | None = None
    if not cot.empty:
        cot_coefficient, catatan = estimate_cot_coefficient(cot, m15_train)
        notes.append(catatan)

    # ── Komponen C: rezim intermarket (DXY) ───────────────────────────────────
    intermarket_bias: pd.Series | None = None
    dxy_path = data_dir / "bars_dxy_m15.csv"
    if dxy_path.exists():
        dxy = load_intermarket_bars(dxy_path)
        regime = regime_score(dxy["close"], fcfg)
        coef = estimate_intermarket_coefficient(regime, m15_train["close"], fcfg)
        if coef is None:
            notes.append("DXY: data tidak cukup untuk estimasi - Komponen C nonaktif")
        else:
            notes.append(
                f"DXY OLS (LATIH): beta={coef.beta:.6f}, t-stat={coef.tstat:.2f}, "
                f"n={coef.n}, R2={coef.r_squared:.4f}"
                + ("" if coef.significant else f" -> tidak signifikan, Komponen C nonaktif")
            )
        series = intermarket_bias_series(regime, coef)
        intermarket_bias = series if series.notna().any() else None
    else:
        notes.append(f"{dxy_path} tidak ada - jalankan scripts/fetch_dxy.py. Komponen C nonaktif.")

    return OosInputs(
        m15_full=m15_full, m15_train=m15_train, m15_test=m15_test, m15_oos=m15_oos,
        h4=h4, calendar=cal, cot=cot, betas=betas, cot_coefficient=cot_coefficient,
        intermarket_bias=intermarket_bias, split_ts=split_ts, notes=notes,
    )


def build_spec_cost(
    account_type: str = "standard",
    symbol: str = "XAUUSDm",
    base_spec: SymbolSpec = SPEC,
    base_cost: CostModel = COST,
) -> SymbolSpec | tuple[SymbolSpec, CostModel]:
    """Kembalikan SPEC/COST yang sesuai AKUN untuk **backtest default (rantai oos)**.

    Bila profil aktif tidak menyetel `spec_source`/`cost_source` ke `"override"`
    (default `standard`), hasilnya IDENTIK dengan literal proyek — hash CSV
    backtest tidak berubah. Bila pengguna **eksplisit** meng-override spek/biaya
    di ``reports/account_profile.json``, hasilnya diskalakan ke mata uang akun
    (skala cent: swap/slippage/komisi ÷ 100; contract/tick TIDAK diskalakan).

    Satu-satunya cara backtest berubah setelah fiti ini: pengguna meng-edit file
    profil. Tanpa itu, `SPEC`/`COST` literal proyek tetap berkuasa penuh.

    Override spek/biaya diambil dari profil aktif VIA ``profile()`` (satu sumber
    kebenaran yang sama dengan estimator/gate live) — bukan dari potongan blob
    mentah, supaya tidak ada dua bentuk profil yang bisa menyimpang.
    """
    p = profile(_normalize_profile_name(account_type))

    spec = base_spec
    if p.spec_override:
        spec = SymbolSpec(**{**base_spec.__dict__, **p.spec_override})

    cost = base_cost
    if p.cost_override:
        cost = CostModel(**{**base_cost.__dict__, **p.cost_override})

    # Skala mata uang akun diterapkan pada komponen yang mengikutinya saja.
    scale = apply_scale(account_type)
    if scale != 1.0:
        cost = replace(
            cost,
            commission_per_lot=cost.commission_per_lot * scale,
            slippage_points=cost.slippage_points * scale,
            swap_long_per_lot_day=cost.swap_long_per_lot_day * scale,
            swap_short_per_lot_day=cost.swap_short_per_lot_day * scale,
        )

    return spec, cost


def _normalize_profile_name(account_type: str) -> str:
    return (account_type or "standard").strip().lower()
