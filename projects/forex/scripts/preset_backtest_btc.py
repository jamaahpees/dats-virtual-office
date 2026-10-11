"""Uji ketahanan ketiga style preset pada data BTC/USDT M15 (Jalur B + calendar).

BTC/USD menjadi simbol kedua proyek (RENCANA v3). Berlaku persis seperti
`preset_backtest.py` untuk emas, dengan tiga perbedaan data:

  - Sinyal M15 semua preset: `data/bars_btcusdt_m15.csv` (2017-2025, 152.442 bar)
    — sumber `fetch_btcusdt_external.py` TIDAK punya M1, jadi scalping memakai
    M15 (bukan M1 seperti emas).
  - Filter: M15 untuk scalping, H4 untuk day_trading, D1 di-resample dari H4
    untuk swing (emas punya `bars_xauusd_ext_d1.csv`; BTC tidak).
  - Biaya: kolom `spread` sumber berisi NOL PALSU. `load_bars_btc` menggugurkannya,
    lalu model spread terkalibrasi (Bagian D) mengisi distribusi per-desil.
    `BTC_COST.bar_spread_point_size = 0,01` mengubah poin jadi harga.

VALIDASI OOS, BUKAN TRIAL BARU. Desain (preset, parameter, 4 mode sintesis)
IDENTIK dengan emas; yang berbeda HANYA data. Preseden H-1 v0.20 (hipotesis &
parameter identik, data beda). Trial tetap 83, E[maxSR] tetap 2,46434 -- skrip
ini TIDAK memanggil `catat_trial()`.

Model spread BTC WAJIB sudah dikalibrasi lebih dulu (Bagian D):
    .venv\\Scripts\\python.exe scripts\\fetch_btcusdt_spread_live.py    # butuh MT5
    .venv\\Scripts\\python.exe scripts\\calibrate_spread_model_btc.py   # menulis model
Tanpa itu skrip menolak berjalan: BTC tanpa biaya nyata = hasil fiksi
(CLAUDE.md: biaya transaksi selalu dimodelkan).

Jalankan:
    .venv\\Scripts\\python.exe scripts\\preset_backtest_btc.py
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG, STYLE_PRESETS
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.event_study import estimate_betas
from backtest.btc_data import BTC_COST, BTC_SPEC, load_bars_btc, resample_d1_btc
from backtest.spread_model import SpreadModel
from backtest.runner import comparison_table, run_all_scenarios

DATA = Path("data")
REPORTS = Path("reports")
SPREAD_MODEL_PATH = REPORTS / "spread_model_btc.npz"   # objek lengkap dari Bagian D

INITIAL_EQUITY = 10_000.0
MONTE_CARLO_ITER = 10_000
MONTE_CARLO_SEED = 20260908
MAX_YEAR = 2025

# Spesifikasi per preset. signal_path/filter_path data BTC; warmup = 200 bar
# filter x rasio bar + buffer (paritas emas).
PRESET_SPECS = {
    "scalping": {
        "signal_path": DATA / "bars_btcusdt_m15.csv",
        "filter_path": DATA / "bars_btcusdt_m15.csv",
        "warmup_bars": 3300,     # 200 bar filter x 16 bar M15/M15 + buffer
    },
    "day_trading": {
        "signal_path": DATA / "bars_btcusdt_m15.csv",
        "filter_path": DATA / "bars_btcusdt_h4.csv",
        "warmup_bars": 3300,     # 200 bar H4 x 16 bar M15/H4 + buffer
    },
    "swing": {
        "signal_path": DATA / "bars_btcusdt_h4.csv",
        "filter_path": None,     # diisi hasil resample_d1_btc
        "resample_filter_from": DATA / "bars_btcusdt_h4.csv",
        "warmup_bars": 1250,     # 200 bar D1 x ~6 bar H4/hari + buffer
    },
}


def load_spread_model() -> SpreadModel | None:
    """Muat objek SpreadModel BTC yang ditulis Bagian D; None + pesan bila belum."""
    if not SPREAD_MODEL_PATH.exists():
        print("=" * 84)
        print("MODEL SPREAD BTC BELUM ADA -- hasil backtest akan fiksi biaya.")
        print("Jalankan di terminal dengan MT5 aktif:")
        print("  .venv\\Scripts\\python.exe scripts\\fetch_btcusdt_spread_live.py")
        print("  .venv\\Scripts\\python.exe scripts\\calibrate_spread_model_btc.py")
        print("=" * 84)
        return None
    arr = np.load(SPREAD_MODEL_PATH, allow_pickle=False)
    n_pools = int(arr["n_pools"])
    pools = [arr[f"pool_{i}"] for i in range(n_pools)]
    return SpreadModel(
        edges=arr["edges"], pools=pools,
        source=str(arr["source"]), n_calibration=int(arr["n_calibration"]),
        point_size=float(arr["point_size"]),
    )


def build_config(mode: str):
    preset = STYLE_PRESETS["day_trading"]
    return replace(CONFIG,
                   decision=replace(CONFIG.decision, mode=mode,
                                    w_tech=preset.w_tech, w_fund=preset.w_fund,
                                    gate_theta=preset.gate_theta,
                                    style="day_trading"),
                   # Limit dimatikan saat mengukur (BUKU_PUTIH 7.2.2)
                   risk=replace(CONFIG.risk, daily_loss_limit_pct=100.0,
                                max_dd_killswitch_pct=100.0))


def run_one_preset(preset_name: str, spread_model: SpreadModel) -> dict:
    """Jalankan 4 mode sintesis untuk satu preset BTC, pakai model spread."""
    spec = PRESET_SPECS[preset_name]
    preset = STYLE_PRESETS[preset_name]

    print(f"\n{'=' * 84}")
    print(f"PRESET BTC: {preset.label} ({preset_name})")
    print(f"  Timeframe: {preset.timeframes}")
    print(f"  Mode default: {preset.mode}")
    print(f"{'=' * 84}")

    signal = load_bars_btc(spec["signal_path"], MAX_YEAR)
    print(f"  Sinyal: {len(signal):,} bar BTC "
          f"({signal.index[0].date()} s.d. {signal.index[-1].date()})")

    if spec["filter_path"] is not None:
        filt = load_bars_btc(spec["filter_path"], MAX_YEAR)
    else:
        filt = resample_d1_btc(load_bars_btc(spec["resample_filter_from"], MAX_YEAR))
    print(f"  Filter: {len(filt):,} bar "
          f"({filt.index[0].date()} s.d. {filt.index[-1].date()})")

    # Biaya: isi kolom `spread` (satuan POINT) dari model; engine mengalikan
    # bar_spread_point_size 0,01 -> harga. `apply_to` menolak kolom berisi,
    # dan load_bars_btc sudah menggugurkan kolom nol-palsu.
    signal = spread_model.apply_to(signal, seed=MONTE_CARLO_SEED)
    filt = spread_model.apply_to(filt, seed=MONTE_CARLO_SEED)

    # Kalender netral-simbol (path_a.calendar=True untuk BTC). Beta diestimasi
    # dari data latih saja (aturan #5 anti look-ahead).
    print("Memuat kalender...", flush=True)
    try:
        cal_raw = load_calendar(DATA / "calendar_investing.csv", CONFIG.fundamental)
    except Exception as e:
        print(f"  PERINGATAN: gagal memuat kalender: {e}")
        cal_raw = pd.DataFrame()
    if not cal_raw.empty:
        cal = add_surprise_z(cal_raw, CONFIG.fundamental)
        n_train = int(len(signal) * 0.70)
        split_time = signal.index[n_train]
        cal_train = cal[cal["released_at"] <= split_time]
        betas = estimate_betas(cal_train, signal["close"].iloc[:n_train],
                               CONFIG.fundamental)
        print(f"  Kalender: {len(cal):,} event, latih: {len(cal_train):,}, "
              f"beta sig: {len(betas)}")
    else:
        cal, betas = pd.DataFrame(), {}

    return run_all_scenarios(
        m15=signal, h4=filt,
        calendar=cal, betas=betas, symbol_spec=BTC_SPEC, cost_model=BTC_COST,
        base_cfg=build_config("veto_only"), warmup_bars=spec["warmup_bars"],
        initial_equity=INITIAL_EQUITY, modes=("veto_only", "gate", "weighted"),
        monte_carlo_iter=MONTE_CARLO_ITER, monte_carlo_seed=MONTE_CARLO_SEED,
    )


def print_comparison(preset_name: str, results: dict) -> None:
    print(f"\n{'─' * 84}")
    print(f"PERBANDINGAN BTC — {preset_name.upper()}")
    print(f"{'Mode':<18} {'Trade':>7} {'Return':>9} {'Sharpe':>8} "
          f"{'PF':>7} {'DD%':>7} {'p':>8} {'Sig':>5}")
    print("─" * 84)
    for mode, sr in results.items():
        s = sr.summary
        sig = "✓" if sr.permutation_p_value < 0.05 else "✗"
        ret = s["total_pnl"] / INITIAL_EQUITY * 100.0
        sharpe = s.get("sharpe", float("nan"))
        pf = s.get("profit_factor", float("nan"))
        dd = s.get("max_drawdown_pct", 0)
        print(f"{mode:<18} {s['n_trades']:>7,} {ret:>+8.1f}% "
              f"{sharpe:>8.2f} {pf:>7.3f} {dd:>6.1f}% "
              f"{sr.permutation_p_value:>8.4f} {sig:>5}")


def save_results(all_results: dict) -> None:
    REPORTS.mkdir(exist_ok=True)
    rows = []
    for preset_name, results in all_results.items():
        for mode, sr in results.items():
            d = comparison_table({mode: sr}).iloc[0].to_dict()
            rows.append({"preset": preset_name, "mode": mode, **d})
    pd.DataFrame(rows).to_csv(REPORTS / "preset_btc.csv", index=False)
    print(f"\nHasil disimpan ke {REPORTS / 'preset_btc.csv'}")


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 84)
    print("BACKTEST PRESET BTC -- VALIDASI OOS (bukan trial baru)")
    print("Data BTC/USDT M15 2017-2025 | trial tetap 83, E[maxSR] tak bergerak")
    print("=" * 84)

    for name, spec in PRESET_SPECS.items():
        if not spec["signal_path"].exists():
            print(f"GAGAL: {spec['signal_path']} tidak ada")
            return 1

    model = load_spread_model()
    if model is None:
        return 1
    print(f"  Model spread: {model.source} ({model.n_calibration:,} bar, "
          f"{model.point_size} point/size)", flush=True)

    all_results = {}
    for pn in ["scalping", "day_trading", "swing"]:
        all_results[pn] = run_one_preset(pn, model)
        print_comparison(pn, all_results[pn])

    save_results(all_results)
    print("\n" + "=" * 84)
    print("CATATAN (wajib dibaca):")
    print("  - Biaya BTC = distribusi spread terkalibrasi Bagian D; distribusi")
    print("    2026 diterapkan mundur ke 2017-2025 = asumsi spread konstan,")
    print("    hampir pasti OPTIMIS (spread kripto menyempit drastis).")
    print("  - Ini validasi OOS (H-1 precedent), BUKAN konfigurasi baru --")
    print("    trial_log.csv TIDAK disentuh, trial tetap 83.")
    print("=" * 84)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())