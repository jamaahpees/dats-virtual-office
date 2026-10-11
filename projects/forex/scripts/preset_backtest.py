"""Uji ketahanan ketiga style preset pada data yang sesuai timeframe-nya.

SCALPING   (M1 sinyal, M15 filter)  — data ext 2009-2026, calendar Investing
DAY_TRADING (M15 sinyal, H4 filter) — data ext 2009-2026, calendar Investing
SWING      (H4 sinyal, D1 filter)   — data ext 2009-2026, calendar Investing

Kalender: `data/calendar_investing.csv` (arsip lokal pemilik proyek, dikonversi
oleh `scripts/convert_investing_calendar.py`), BUKAN `calendar_ff.csv`. Dua alasan
terukur, bukan preferensi:
  - Cakupan USD high setelah filter proyek: 6.503 vs 4.281 event (+52%).
  - FF berhenti **2025-04-03**; data harga berlanjut sampai 2025-12-31, jadi
    delapan bulan terakhir periode uji akan berjalan tanpa satu pun event —
    Jalur A mati diam-diam persis di ujung sampel.
`event_id` Investing juga asli dari sumber, bukan hash nama yang pecah begitu
ejaan event berubah.

Setiap preset diuji dengan tiga mode sintesis (veto_only/gate/weighted).
Analisis tambahan:
  - Per hari minggu (Senin-Jumat)
  - Conditioning: near-news vs no-news (jendela ±60 menit dari rilis high-impact)

TRIAL: 11 konfigurasi baru (scalping 4 + day_trading 3 + swing 4).
Day_trading veto_only sudah diuji (ext_regime_test), sisanya 3 baru.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\preset_backtest.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG, STYLE_PRESETS
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.event_study import estimate_betas, betas_to_frame
from bot.risk import RiskState, SymbolSpec
from bot.synthesis import MODES
from backtest.engine import CostModel, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct
from backtest.runner import make_decision_fn

DATA = Path("data")
REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

INITIAL_EQUITY = 10_000.0
MONTE_CARLO_ITER = 10_000
MONTE_CARLO_SEED = 20260908

SPEC = SymbolSpec(name="XAUUSD", digits=3, point=0.001, volume_min=0.01,
                  volume_step=0.01, volume_max=200.0, trade_tick_value=0.1,
                  trade_tick_size=0.001, trade_stops_level=0)

# ── Spesifikasi per preset ─────────────────────────────────────────────────

PRESET_SPECS = {
    "scalping": {
        "signal_path": DATA / "bars_xauusd_ext_m1.csv",
        "filter_path": DATA / "bars_xauusd_ext_m15.csv",
        "calendar_path": DATA / "calendar_investing.csv",
        "warmup_bars": 3100,  # 200 bar M15 × 15 + buffer
        "cost": CostModel(spread_points=0.26, commission_per_lot=0.0,
                          slippage_points=0.05,
                          swap_long_per_lot_day=0.0,
                          swap_short_per_lot_day=0.0),
        "signal_col": "datetime",
        "filter_col": "datetime",
        "max_year": 2025,
        "trial_new": 4,  # semua 4 mode baru
    },
    "day_trading": {
        "signal_path": DATA / "bars_xauusd_ext_m15.csv",
        "filter_path": DATA / "bars_xauusd_ext_h4.csv",
        "calendar_path": DATA / "calendar_investing.csv",
        "warmup_bars": 3300,  # 200 bar H4 × 16 + buffer
        "cost": CostModel(spread_points=0.26, commission_per_lot=0.0,
                          slippage_points=0.05,
                          swap_long_per_lot_day=0.0,
                          swap_short_per_lot_day=0.0),
        "signal_col": "datetime",
        "filter_col": "datetime",
        "max_year": 2025,
        "trial_new": 3,  # veto_only sudah diuji, 3 mode baru
    },
    "swing": {
        "signal_path": DATA / "bars_xauusd_ext_h4.csv",
        "filter_path": DATA / "bars_xauusd_ext_d1.csv",
        "calendar_path": DATA / "calendar_investing.csv",
        "warmup_bars": 1250,  # 200 bar D1 × ~6 bar H4/hari + buffer
        "cost": CostModel(spread_points=0.26, commission_per_lot=0.0,
                          slippage_points=0.05,
                          # Swing menahan posisi bermalam/berminggu —
                          # swap HARUS dimodelkan. Akun swap-free dikonfirmasi
                          # untuk Exness Indonesia, jadi pakai 0.
                          swap_long_per_lot_day=0.0,
                          swap_short_per_lot_day=0.0),
        "signal_col": "datetime",
        "filter_col": "datetime",
        "max_year": 2025,
        "trial_new": 4,  # semua 4 mode baru
    },
}


# ── Utilitas ───────────────────────────────────────────────────────────────

def load_bars(path: Path, col: str, max_year: int) -> pd.DataFrame:
    """Baca CSV bar, set index datetime UTC, potong sampai max_year."""
    df = pd.read_csv(path, parse_dates=[col], index_col=col)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df = df[df.index.year <= max_year]
    df = df.sort_index()
    return df


def build_config_for_preset(preset_name: str, mode: str):
    """Bangun Config dari StylePreset dengan mode tertentu."""
    preset = STYLE_PRESETS[preset_name]
    cfg = replace(CONFIG,
                  decision=replace(CONFIG.decision,
                                   mode=mode,
                                   w_tech=preset.w_tech,
                                   w_fund=preset.w_fund,
                                   gate_theta=preset.gate_theta,
                                   style=preset_name),
                  # Limit dimatikan saat mengukur (BUKU_PUTIH 7.2.2)
                  risk=replace(CONFIG.risk,
                               daily_loss_limit_pct=100.0,
                               max_dd_killswitch_pct=100.0))
    return cfg


def weekday_analysis(trades: list) -> pd.DataFrame:
    """P&L per hari minggu (berdasar hari entry)."""
    rows = []
    for day_name, day_num in [("Mon", 0), ("Tue", 1), ("Wed", 2),
                               ("Thu", 3), ("Fri", 4)]:
        day_trades = [t for t in trades
                      if pd.to_datetime(t.entry_time).weekday() == day_num]
        if not day_trades:
            rows.append({"weekday": day_name, "n_trades": 0,
                         "total_pnl": 0.0, "avg_pnl": 0.0,
                         "win_rate_pct": 0.0, "profit_factor": 0.0})
            continue
        pnls = [t.net_pnl for t in day_trades]
        wins = sum(p for p in pnls if p > 0)
        losses = -sum(p for p in pnls if p <= 0)
        rows.append({
            "weekday": day_name,
            "n_trades": len(pnls),
            "total_pnl": round(sum(pnls), 2),
            "avg_pnl": round(np.mean(pnls), 3),
            "win_rate_pct": round(sum(1 for p in pnls if p > 0)
                                  / len(pnls) * 100, 1),
            "profit_factor": round(wins / losses, 3) if losses > 0
                             else float("inf"),
        })
    return pd.DataFrame(rows)


def news_conditioning(trades: list, calendar: pd.DataFrame,
                      threshold_min: int = 60) -> pd.DataFrame:
    """Split trade: near-news (±threshold menit dari high-impact) vs no-news.

    Pakai searchsorted O(n log m), bukan loop O(n×m).
    """
    high = calendar[calendar["impact"] == "high"]
    if high.empty or not trades:
        return pd.DataFrame()

    event_sec = (pd.to_datetime(high["released_at"], utc=True)
                 .sort_values().values.astype("datetime64[s]").astype("int64"))
    threshold_sec = threshold_min * 60

    near, far = [], []
    for t in trades:
        entry_sec = int(pd.to_datetime(t.entry_time, utc=True).timestamp())
        idx = int(np.searchsorted(event_sec, entry_sec))
        distances = [abs(entry_sec - event_sec[j])
                     for j in (idx - 1, idx)
                     if 0 <= j < len(event_sec)]
        is_near = min(distances, default=float("inf")) <= threshold_sec
        (near if is_near else far).append(t)

    rows = []
    for label, subset in [("near_news", near), ("no_news", far)]:
        if not subset:
            rows.append({"context": label, "n_trades": 0,
                         "total_pnl": 0.0, "avg_pnl": 0.0,
                         "win_rate_pct": 0.0})
            continue
        pnls = [t.net_pnl for t in subset]
        rows.append({
            "context": label,
            "n_trades": len(pnls),
            "total_pnl": round(sum(pnls), 2),
            "avg_pnl": round(float(np.mean(pnls)), 3),
            "win_rate_pct": round(sum(1 for p in pnls if p > 0)
                                  / len(pnls) * 100, 1),
        })
    return pd.DataFrame(rows)


def run_one_preset(preset_name: str) -> dict:
    """Jalankan 4 mode sintesis untuk satu preset. Kembalikan dict hasil."""
    spec = PRESET_SPECS[preset_name]
    preset = STYLE_PRESETS[preset_name]

    print(f"\n{'=' * 84}")
    print(f"PRESET: {preset.label} ({preset_name})")
    print(f"  Timeframe: {preset.timeframes}")
    print(f"  Mode default: {preset.mode}")
    print(f"  Bobot: tech={preset.w_tech} fund={preset.w_fund}")
    print(f"  Gate theta: {preset.gate_theta}")
    print(f"{'=' * 84}")

    # Load data
    print("Memuat data sinyal...", flush=True)
    signal = load_bars(spec["signal_path"], spec["signal_col"],
                       spec["max_year"])
    print(f"  Sinyal: {len(signal):,} bar "
          f"({signal.index[0].date()} s.d. {signal.index[-1].date()})")

    print("Memuat data filter...", flush=True)
    filt = load_bars(spec["filter_path"], spec["filter_col"],
                     spec["max_year"])
    print(f"  Filter: {len(filt):,} bar "
          f"({filt.index[0].date()} s.d. {filt.index[-1].date()})")

    # Load & prepare calendar
    print("Memuat kalender...", flush=True)
    try:
        cal_raw = load_calendar(spec["calendar_path"], CONFIG.fundamental)
    except Exception as e:
        print(f"  PERINGATAN: gagal memuat kalender: {e}")
        print("  Melanjutkan tanpa data fundamental")
        cal_raw = pd.DataFrame()

    if not cal_raw.empty:
        cal = add_surprise_z(cal_raw, CONFIG.fundamental)
        # Split 70/30 untuk estimasi beta
        n_train = int(len(signal) * 0.70)
        split_time = signal.index[n_train]
        cal_train = cal[cal["released_at"] <= split_time]
        prices_train = signal["close"].iloc[:n_train]
        print(f"  Kalender: {len(cal):,} event, latih: {len(cal_train):,}")
        betas = estimate_betas(cal_train, prices_train, CONFIG.fundamental)
        print(f"  Beta signifikan: {len(betas)} event")
    else:
        cal = pd.DataFrame()
        betas = {}

    # Run 4 modes
    results = {}
    for mode in MODES:
        cfg = build_config_for_preset(preset_name, mode)
        print(f"\n  Mode: {mode}", flush=True)

        decision_fn = make_decision_fn(
            calendar=cal, betas=betas, cfg=cfg)

        day0 = signal.index[spec["warmup_bars"]].strftime("%Y-%m-%d")
        risk_state = RiskState(day=day0,
                               equity_at_day_start=INITIAL_EQUITY,
                               peak_equity=INITIAL_EQUITY)

        result = run_backtest(
            m15=signal, h4=filt,
            decision_fn=decision_fn,
            risk_state=risk_state,
            symbol_spec=SPEC,
            cost_model=spec["cost"],
            warmup_bars=spec["warmup_bars"],
            initial_equity=INITIAL_EQUITY,
            from_risk_cfg=cfg.risk,
        )

        closed = [t for t in result.closed_trades if not t.is_open]
        pnls = np.array([t.net_pnl for t in closed], dtype=float)

        if len(pnls) > 0:
            dd_dist = resample_drawdown_pct(
                pnls, INITIAL_EQUITY,
                n_iter=MONTE_CARLO_ITER, seed=MONTE_CARLO_SEED)
            dd_p95 = float(np.percentile(dd_dist, 95))
            perm = permutation_test_total_pnl(
                pnls, n_iter=MONTE_CARLO_ITER, seed=MONTE_CARLO_SEED)
            p_value = perm.p_value
        else:
            dd_p95 = 0.0
            p_value = 1.0

        summary = result.summary()
        sharpe = summary.get("sharpe", float("nan"))
        pf = summary.get("profit_factor", float("nan"))

        print(f"    Trade: {len(closed):,} | Return: "
              f"{sum(pnls)/INITIAL_EQUITY*100:+.1f}% | "
              f"Sharpe: {sharpe:.2f} | PF: {pf:.3f} | "
              f"DD: {summary.get('max_drawdown_pct', 0):.1f}% | "
              f"p: {p_value:.4f}")

        # Analisis weekday & news
        wd = weekday_analysis(closed)
        nc = news_conditioning(closed, cal)

        results[mode] = {
            "summary": summary,
            "dd_p95": dd_p95,
            "p_value": p_value,
            "closed_trades": closed,
            "weekday": wd,
            "news_cond": nc,
        }

    return results


def print_comparison(preset_name: str, results: dict):
    """Cetak tabel perbandingan untuk satu preset."""
    print(f"\n{'─' * 84}")
    print(f"PERBANDINGAN — {preset_name.upper()}")
    print(f"{'─' * 84}")
    print(f"{'Mode':<18} {'Trade':>7} {'Return':>9} {'Sharpe':>8} "
          f"{'PF':>7} {'DD%':>7} {'p':>8} {'Sig':>5}")
    print("─" * 84)
    for mode in MODES:
        r = results[mode]
        s = r["summary"]
        sig = "✓" if r["p_value"] < 0.05 else "✗"
        pnls = [t.net_pnl for t in r["closed_trades"]]
        ret = sum(pnls) / INITIAL_EQUITY * 100 if pnls else 0
        sharpe = s.get("sharpe", float("nan"))
        pf = s.get("profit_factor", float("nan"))
        dd = s.get("max_drawdown_pct", 0)
        print(f"{mode:<18} {s['n_trades']:>7,} {ret:>+8.1f}% "
              f"{sharpe:>8.2f} {pf:>7.3f} {dd:>6.1f}% "
              f"{r['p_value']:>8.4f} {sig:>5}")


def print_weekday_analysis(preset_name: str, mode: str, wd: pd.DataFrame):
    """Cetak analisis per hari minggu."""
    if wd.empty:
        return
    print(f"\n  Hari minggu ({preset_name}/{mode}):")
    print(f"  {'Hari':<6} {'Trade':>7} {'Total':>10} {'Rata²':>9} "
          f"{'Win%':>7} {'PF':>7}")
    for _, row in wd.iterrows():
        print(f"  {row['weekday']:<6} {row['n_trades']:>7,} "
              f"{row['total_pnl']:>+10.1f} {row['avg_pnl']:>+9.3f} "
              f"{row['win_rate_pct']:>6.1f}% {row['profit_factor']:>7.3f}")


def print_news_conditioning(preset_name: str, mode: str,
                            nc: pd.DataFrame):
    """Cetak analisis conditioning news."""
    if nc.empty:
        return
    print(f"\n  News conditioning ({preset_name}/{mode}):")
    print(f"  {'Konteks':<12} {'Trade':>7} {'Total':>10} {'Rata²':>9} "
          f"{'Win%':>7}")
    for _, row in nc.iterrows():
        print(f"  {row['context']:<12} {row['n_trades']:>7,} "
              f"{row['total_pnl']:>+10.1f} {row['avg_pnl']:>+9.3f} "
              f"{row['win_rate_pct']:>6.1f}%")


def save_results(all_results: dict):
    """Simpan semua hasil ke CSV."""
    REPORTS.mkdir(exist_ok=True)

    # 1. Tabel utama per (preset, mode)
    rows = []
    for preset_name, results in all_results.items():
        for mode in MODES:
            r = results[mode]
            s = r["summary"]
            pnls = [t.net_pnl for t in r["closed_trades"]]
            rows.append({
                "preset": preset_name,
                "mode": mode,
                "timeframes": STYLE_PRESETS[preset_name].timeframes,
                "w_tech": STYLE_PRESETS[preset_name].w_tech,
                "w_fund": STYLE_PRESETS[preset_name].w_fund,
                "n_trades": s["n_trades"],
                "return_pct": round(sum(pnls) / INITIAL_EQUITY * 100, 2)
                              if pnls else 0,
                "max_dd_pct": round(s.get("max_drawdown_pct", 0), 2),
                "dd_p95_mc": round(r["dd_p95"], 2),
                "win_rate_pct": round(s.get("win_rate", 0), 1),
                "profit_factor": round(s.get("profit_factor", 0), 3),
                "sharpe": round(s.get("sharpe", float("nan")), 3),
                "permutation_p": round(r["p_value"], 4),
                "significant": r["p_value"] < 0.05,
            })
    pd.DataFrame(rows).to_csv(REPORTS / "preset_backtest.csv", index=False)

    # 2. Per (preset, mode, weekday)
    wd_rows = []
    for preset_name, results in all_results.items():
        for mode in MODES:
            wd = results[mode]["weekday"]
            for _, row in wd.iterrows():
                wd_rows.append({"preset": preset_name, "mode": mode,
                                **row.to_dict()})
    pd.DataFrame(wd_rows).to_csv(
        REPORTS / "preset_weekday.csv", index=False)

    # 3. Per (preset, mode, news_context)
    nc_rows = []
    for preset_name, results in all_results.items():
        for mode in MODES:
            nc = results[mode]["news_cond"]
            for _, row in nc.iterrows():
                nc_rows.append({"preset": preset_name, "mode": mode,
                                **row.to_dict()})
    pd.DataFrame(nc_rows).to_csv(
        REPORTS / "preset_news_conditioning.csv", index=False)

    print(f"\nHasil disimpan ke:")
    print(f"  {REPORTS / 'preset_backtest.csv'}")
    print(f"  {REPORTS / 'preset_weekday.csv'}")
    print(f"  {REPORTS / 'preset_news_conditioning.csv'}")


def catat_trial(all_results: dict):
    """Catat trial ke trial_log.csv."""
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))

    kum = int(existing[-1]["cumulative"]) if existing else 0

    for preset_name in PRESET_SPECS:
        spec = PRESET_SPECS[preset_name]
        n_new = spec["trial_new"]
        kum += n_new
        results = all_results[preset_name]

        # Ringkasan mode default preset
        default_mode = STYLE_PRESETS[preset_name].mode
        r = results[default_mode]
        pnls = [t.net_pnl for t in r["closed_trades"]]
        ret = sum(pnls) / INITIAL_EQUITY * 100 if pnls else 0
        sharpe = r["summary"].get("sharpe", float("nan"))

        with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=[
                "date", "script", "description",
                "n_configs", "cumulative", "notes"])
            w.writerow({
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "script": "scripts/preset_backtest.py",
                "description": (
                    f"Preset {preset_name} ({STYLE_PRESETS[preset_name].timeframes})"
                    f" — 4 mode sintesis, XAUUSD ext 2009-2025"
                ),
                "n_configs": n_new,
                "cumulative": kum,
                "notes": (
                    f"Default mode {default_mode}: "
                    f"ret={ret:+.1f}%, Sharpe={sharpe:.2f}, "
                    f"p={r['p_value']:.4f}, "
                    f"n={r['summary']['n_trades']} trade. "
                    f"Analisis weekday + news conditioning."
                ),
            })

    print(f"\nTrial dicatat: {sum(s['trial_new'] for s in PRESET_SPECS.values())} "
          f"konfigurasi baru, kumulatif {kum}")


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    print("=" * 84)
    print("BACKTEST SELURUH STYLE PRESET — XAUUSD 2009-2025")
    print("Pra-registrasi: parameter identik per preset, 4 mode sintesis")
    print("=" * 84)

    # Verifikasi data
    for name, spec in PRESET_SPECS.items():
        if not spec["signal_path"].exists():
            print(f"GAGAL: {spec['signal_path']} tidak ada")
            return 1
        if not spec["filter_path"].exists():
            print(f"GAGAL: {spec['filter_path']} tidak ada")
            return 1

    all_results = {}
    for preset_name in ["day_trading", "swing", "scalping"]:
        # day_trading duluan (paling cepat, validasi pipeline)
        # scalping terakhir (paling lama, ~5M bar)
        all_results[preset_name] = run_one_preset(preset_name)
        print_comparison(preset_name, all_results[preset_name])

        # Cetak detail untuk mode default preset
        default_mode = STYLE_PRESETS[preset_name].mode
        print_weekday_analysis(preset_name, default_mode,
                               all_results[preset_name][default_mode]["weekday"])
        print_news_conditioning(preset_name, default_mode,
                                all_results[preset_name][default_mode]["news_cond"])

    # Ringkasan lintas-preset
    print("\n" + "=" * 84)
    print("RINGKASAN LINTAS-PRESET — mode default masing-masing")
    print("=" * 84)
    print(f"{'Preset':<15} {'TF':<10} {'Mode':<12} {'Trade':>7} "
          f"{'Return':>9} {'Sharpe':>8} {'PF':>7} {'DD%':>7} "
          f"{'p':>8}")
    print("─" * 84)
    for pn in ["scalping", "day_trading", "swing"]:
        preset = STYLE_PRESETS[pn]
        dm = preset.mode
        r = all_results[pn][dm]
        s = r["summary"]
        pnls = [t.net_pnl for t in r["closed_trades"]]
        ret = sum(pnls) / INITIAL_EQUITY * 100 if pnls else 0
        sharpe = s.get("sharpe", float("nan"))
        pf = s.get("profit_factor", float("nan"))
        dd = s.get("max_drawdown_pct", 0)
        print(f"{pn:<15} {preset.timeframes:<10} {dm:<12} "
              f"{s['n_trades']:>7,} {ret:>+8.1f}% {sharpe:>8.2f} "
              f"{pf:>7.3f} {dd:>6.1f}% {r['p_value']:>8.4f}")

    save_results(all_results)
    catat_trial(all_results)

    print("\n" + "=" * 84)
    print("CATATAN PENTING:")
    print("  - Parameter TechnicalConfig (EMA 20/50/200, ADX 14) IDENTIK")
    print("    untuk semua timeframe. EMA 20 pada M1 = 20 menit lookback")
    print("    vs EMA 20 pada H4 = 80 jam lookback. Ini batasan yang diakui.")
    print("  - Spread tetap 260 points untuk semua timeframe (bukan per-bar).")
    print("  - Swap = 0 (akun swap-free Exness dikonfirmasi).")
    print("  - Kalender: Investing.com 1970-2026 (arsip lokal), bukan MQL5 broker.")
    print("=" * 84)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
