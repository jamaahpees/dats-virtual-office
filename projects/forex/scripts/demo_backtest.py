"""Demonstrasi pipeline PENUH dengan DATA SINTETIS.

PERINGATAN KERAS -- baca sebelum menafsirkan angka apa pun di bawah:
Seluruh harga, kejutan kalender, dan posisi COT di sini adalah BUATAN (random
walk + efek yang SENGAJA DITANAM secara sintetis, meniru pola test_news_view.py).
Angka yang keluar dari skrip ini BUKAN klaim strategi profitable dan TIDAK BOLEH
dipakai sebagai dasar keputusan trading apa pun.

Tujuannya satu: membuktikan seluruh pipa --

    data -> Jalur A (news) -> Jalur B (quant) -> synthesis -> risk
         -> backtest.engine -> backtest.monte_carlo

-- berjalan tanpa error dari ujung ke ujung, SEBELUM data nyata tersedia
(BUKU_PUTIH.md Fase 0 belum lolos: terminal MT5 belum terpasang di mesin ini,
lihat CLAUDE.md bagian Status Saat Ini).

Disiplin walk-forward tetap dihormati dalam demo ini: beta event-study
diestimasi HANYA dari periode latih (70% awal), lalu dipakai apa adanya pada
periode uji (30% akhir) tempat backtest sesungguhnya berjalan -- persis pola
yang akan dipakai saat data nyata tiba.

Jalankan:
    .venv/Scripts/python.exe scripts/demo_backtest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from dataclasses import replace

from bot.config import Config
from bot.news.calendar_feed import add_surprise_z
from bot.news.event_study import estimate_betas, betas_to_frame
from bot.news.sentiment_feed import add_cot_index
from bot.risk import SymbolSpec
from backtest.engine import CostModel
from backtest.runner import comparison_table, run_all_scenarios

REPORT_DIR = Path("reports")
SEED = 20260905
N_DAYS = 180
TRAIN_FRACTION = 0.70


def generate_synthetic_m15(n_days: int, seed: int) -> tuple[pd.DataFrame, list[dict]]:
    """Random walk M15 dengan efek kejutan kalender yang DITANAM secara sintetis
    (pola sama seperti tests/test_news_view.py::test_estimate_betas_finds_planted_relationship),
    supaya event-study py demo punya sesuatu yang bisa ditemukan -- bukan bukti
    ada edge nyata di pasar sungguhan."""
    rng = np.random.default_rng(seed)
    n_bars = n_days * 24 * 4
    idx = pd.date_range("2026-01-01", periods=n_bars, freq="15min", tz="UTC")

    # Regime bergantian trending/ranging setiap ~3-5 hari, supaya ADX bervariasi.
    regime_len = 4 * 24 * 4  # ~4 hari per rezim
    n_regimes = n_bars // regime_len + 1
    drift_per_bar = np.repeat(
        rng.choice([0.015, -0.015, 0.0], size=n_regimes, p=[0.35, 0.35, 0.30]),
        regime_len,
    )[:n_bars]
    noise = rng.normal(0, 0.35, size=n_bars)
    price = 2000.0 + np.cumsum(drift_per_bar + noise)

    # Event kalender sintetis: 1 tiap ~3 hari, dengan efek yang DITANAM ke harga.
    events: list[dict] = []
    release_step = 3 * 24 * 4  # tiap ~3 hari dalam satuan bar
    event_names = ["US CPI y/y (sintetis)", "US NFP (sintetis)", "Fed Funds Rate (sintetis)"]
    for k, bar_pos in enumerate(range(release_step, n_bars - release_step, release_step)):
        forecast = 3.0
        actual = forecast + rng.normal(0, 0.4)
        surprise_sign = np.sign(actual - forecast)
        magnitude = rng.uniform(2.0, 5.0)
        # Pergeseran level PERMANEN mulai SATU BAR SETELAH rilis -- efek ditanam
        # sengaja, bukan properti pasar nyata. Harus mulai SETELAH bar_pos, bukan
        # termasuk bar_pos: forward_returns() mengukur dari harga PADA rilis ke
        # harga sesudahnya, jadi bar_pos sendiri harus tetap pra-lonjakan supaya
        # lonjakannya tertangkap sebagai forward return, bukan sudah "dimakan"
        # sebagai baseline sebelum diukur.
        price[bar_pos + 1:] += surprise_sign * magnitude
        events.append(
            {
                "released_at": idx[bar_pos],
                "event_id": event_names[k % len(event_names)].split(" (")[0].replace(" ", "_"),
                "event_name": event_names[k % len(event_names)],
                "currency": "USD",
                "impact": "high",
                "actual": actual,
                "forecast": forecast,
                "previous": forecast,
            }
        )

    high = price + rng.uniform(0.3, 1.2, size=n_bars)
    low = price - rng.uniform(0.3, 1.2, size=n_bars)
    open_ = np.roll(price, 1)
    open_[0] = price[0]

    m15 = pd.DataFrame({"open": open_, "high": high, "low": low, "close": price}, index=idx)
    return m15, events


def generate_synthetic_cot(n_days: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 1)
    n_weeks = max(60, n_days // 7 + 30)  # riwayat panjang untuk persentil yang berarti
    released = pd.date_range("2024-06-01", periods=n_weeks, freq="7D", tz="UTC")
    net = np.cumsum(rng.normal(0, 4000, size=n_weeks)) + 20000
    long_ = np.maximum(net, 0) + 50000
    short_ = np.maximum(-net, 0) + 50000
    df = pd.DataFrame(
        {
            "released_at": released, "report_date": released,
            "noncommercial_long": long_, "noncommercial_short": short_,
        }
    )
    # add_cot_index() mengharapkan net_position sudah ada -- normalnya dihitung
    # load_cot(), dibuat manual di sini karena generator ini melewati load_cot().
    df["net_position"] = df["noncommercial_long"] - df["noncommercial_short"]
    return df


def main() -> int:
    print("=" * 70)
    print("DEMO BACKTEST -- DATA SINTETIS -- BUKAN HASIL TRADING NYATA")
    print("=" * 70)

    cfg = Config()
    # z_window default (20) butuh >=10 rilis SEBELUMNYA per jenis event sebelum
    # z aktif -- wajar untuk data nyata (bertahun-tahun histori), tapi 3 jenis
    # event sintetis di demo ini tak sebanyak itu. Diperkecil KHUSUS UNTUK DEMO
    # INI saja -- config produksi di bot/config.py TIDAK diubah.
    cfg = replace(cfg, fundamental=replace(cfg.fundamental, z_window=6))
    spec = SymbolSpec(
        name="XAUUSD", digits=2, point=0.01, volume_min=0.01, volume_step=0.01,
        volume_max=50.0, trade_tick_value=1.0, trade_tick_size=0.01, trade_stops_level=50,
    )
    # Biaya sintetis wajar untuk XAUUSD -- BELUM_DIVERIFIKASI dari data broker
    # nyata (lihat BUKU_PUTIH.md bagian 7.2 & CLAUDE.md).
    cost = CostModel(spread_points=0.30, commission_per_lot=3.5, slippage_points=0.05,
                      swap_long_per_lot_day=-0.5, swap_short_per_lot_day=0.2)

    print(f"\n[1/5] Membangkitkan {N_DAYS} hari data M15 sintetis (seed={SEED})...")
    m15, event_rows = generate_synthetic_m15(N_DAYS, SEED)
    h4 = m15.resample("4h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    calendar = pd.DataFrame(event_rows)
    calendar = add_surprise_z(calendar, cfg.fundamental)
    cot = add_cot_index(generate_synthetic_cot(N_DAYS, SEED), cfg.fundamental)
    print(f"      M15: {len(m15)} bar | H4: {len(h4)} bar | event kalender: {len(calendar)} | laporan COT: {len(cot)}")

    split_idx = int(len(m15) * TRAIN_FRACTION)
    split_time = m15.index[split_idx]
    print(f"\n[2/5] Split walk-forward -- latih: s.d. {split_time} ({TRAIN_FRACTION:.0%}), "
          f"uji: sesudahnya")

    train_calendar = calendar[calendar["released_at"] <= split_time]
    train_prices = m15.loc[: split_time, "close"]
    betas = estimate_betas(train_calendar, train_prices, cfg.fundamental, min_observations=5)

    print(f"\n[3/5] Event-study pada periode LATIH SAJA -- {len(betas)} dari "
          f"{train_calendar['event_id'].nunique()} jenis event lolos ambang |t| >= "
          f"{cfg.fundamental.min_beta_tstat}")
    beta_table = betas_to_frame(betas)
    if not beta_table.empty:
        print(beta_table.to_string(index=False))
    else:
        print("      (tidak ada event yang signifikan pada periode latih ini)")

    print(f"\n[4/5] Menjalankan 4 skenario pada periode UJI (data yang SAMA persis)...")
    results = run_all_scenarios(
        m15=m15, h4=h4, calendar=calendar, betas=betas, symbol_spec=spec,
        cost_model=cost, base_cfg=cfg, warmup_bars=split_idx, initial_equity=1000.0,
        cot=cot, cot_coefficient=None,  # koefisien COT belum diestimasi -- lihat gap di bawah
        monte_carlo_iter=5000, monte_carlo_seed=SEED,
    )

    table = comparison_table(results)
    print("\n[5/5] Tabel perbandingan (BUKU_PUTIH.md bagian 8.4):")
    print(table.to_string())

    REPORT_DIR.mkdir(exist_ok=True)
    out_path = REPORT_DIR / "demo_backtest_comparison.csv"
    table.to_csv(out_path)

    print("\n" + "=" * 70)
    print(f"Tabel tersimpan di {out_path}")
    print("INGAT: seluruh angka di atas dari DATA SINTETIS dengan efek yang")
    print("SENGAJA DITANAM. Ini membuktikan pipa berjalan, BUKAN bukti edge nyata.")
    print("Langkah nyata berikutnya: pasang terminal MT5, jalankan scripts/verify_fase0.py,")
    print("baru ulangi proses ini dengan data historis & kalender sungguhan.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
