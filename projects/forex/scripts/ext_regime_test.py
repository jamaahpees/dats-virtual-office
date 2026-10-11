"""Uji ketahanan lintas rezim — data XAUUSD eksternal 2009-2026.

Ini menjawab batasan yang tidak bisa diperbaiki dengan data broker:
  "Seluruh dataset M15 broker hanya mencakup satu fase bull emas (2024-2026)."

Dataset: `data/bars_xauusd_ext_m15.csv` (368.414 bar M15, 2009-2026, dari
         HuggingFace `fokan/xauusd-2009-2026`, diunduh `scripts/fetch_xauusd_external.py`)

PERBEDAAN KRITIS dari h4_regime_test.py:
  - Sinyal M15 dengan filter H4 — **DESAIN YANG SAMA** dengan yang akan dipakai live.
  - Mencakup bull 2010-11, bear 2012-15, sideways 2013-18, dll.
  - Spread tetap 260 points (asumsi konservatif karena data tidak punya per-bar spread).
  - XAUUSD bukan XAUUSDm — komisyon dan spesifikasi simbol identik diasumsikan,
    padahal mungkin berbeda kecil. Ini sumber ketidakpastian yang tidak bisa dihilangkan.

LABEL REZIM: sama seperti h4_regime_test.py — dari return beli-dan-tahan tahun itu sendiri,
hanya untuk memilah LAPORAN, tidak pernah masuk ke decision_fn.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\ext_regime_test.py
"""

from __future__ import annotations

import csv
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG
from bot.quant.indicators import atr as atr_series
from bot.risk import RiskState, calculate_lot
from backtest.engine import lapor_killswitch, run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct
from backtest.oos_data import COST, INITIAL_EQUITY, SPEC
from backtest.runner import make_decision_fn

DATA_DIR = Path("data")
REPORTS_DIR = Path("reports")
# build_technical_view butuh minimal htf_ema=200 bar H4.
# Setiap bar H4 = 16 bar M15, jadi butuh 200 × 16 = 3200 bar M15 warmup.
# Ditambah buffer 100 bar untuk pemanasan indikator M15 (EMA 50 + ADX).
WARMUP_BARS = 3300


def metrics_for_slice(eq: pd.Series, trades: list, harga: pd.Series) -> dict | None:
    closed = [t for t in trades if not t.is_open]
    if not closed:
        return None
    pnls = [t.net_pnl for t in closed]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    gross_win = sum(wins)
    gross_loss = -sum(losses)

    running_max = eq.cummax()
    dd = (running_max - eq) / running_max.replace(0, np.nan)
    max_dd = float(dd.max(skipna=True) * 100.0)

    daily = eq.resample("1D").last().dropna().pct_change().dropna()
    sharpe = (
        float(daily.mean() / daily.std(ddof=1) * np.sqrt(252))
        if len(daily) > 1 and daily.std(ddof=1) > 0
        else float("nan")
    )

    p0, p1 = float(harga.iloc[0]), float(harga.iloc[-1])
    buy_hold = (p1 / p0 - 1.0) * 100.0

    return {
        "n_trades": len(closed),
        "return_pct": round(sum(pnls) / INITIAL_EQUITY * 100.0, 2),
        "max_dd_pct": round(max_dd, 2),
        "win_rate_pct": round(len(wins) / len(closed) * 100.0, 1),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else float("nan"),
        "sharpe": round(sharpe, 2),
        "buy_hold_pct": round(buy_hold, 2),
    }


def sizing_layak_per_tahun(sinyal: pd.DataFrame, ekuitas: pd.Series, cfg) -> dict[int, bool]:
    """Periksa apakah lot minimum bisa dipenuhi pada ATR median tiap tahun."""
    a = atr_series(sinyal, cfg.technical.atr_period)
    hasil: dict[int, bool] = {}
    for tahun, sub in sinyal.groupby(sinyal.index.year):
        atr_median = float(a.loc[sub.index].median())
        eq_tahun = ekuitas[ekuitas.index.year == tahun]
        eq0 = float(eq_tahun.iloc[0]) if len(eq_tahun) else INITIAL_EQUITY
        if not np.isfinite(atr_median) or atr_median <= 0:
            hasil[int(tahun)] = False
            continue
        lot, _ = calculate_lot(eq0, atr_median * cfg.risk.sl_atr_mult, SPEC, cfg.risk)
        hasil[int(tahun)] = lot > 0
    return hasil


def main() -> int:
    print("=" * 78)
    print("UJI KETAHANAN LINTAS REZIM — DATA XAUUSD EKSTERNAL 2009-2026 (DESAIN M15)")
    print("MENUTUP BATASAN REZIM TUNGGAL YANG TIDAK BISA DIPERBAIKI DENGAN DATA BROKER")
    print("=" * 78)

    m15_path = DATA_DIR / "bars_xauusd_ext_m15.csv"
    h4_path = DATA_DIR / "bars_xauusd_ext_h4.csv"
    if not m15_path.exists() or not h4_path.exists():
        print("GAGAL: berkas tidak ditemukan. Jalankan dulu:")
        print("  .venv\\Scripts\\python.exe scripts\\fetch_xauusd_external.py")
        return 1

    m15 = pd.read_csv(m15_path, index_col=0, parse_dates=True)
    h4 = pd.read_csv(h4_path, index_col=0, parse_dates=True)
    print(f"M15 eksternal: {len(m15):,} bar ({m15.index[0]} s.d. {m15.index[-1]})")
    print(f"H4  eksternal: {len(h4):,} bar ({h4.index[0]} s.d. {h4.index[-1]})")

    cfg = replace(CONFIG, decision=replace(CONFIG.decision, mode="veto_only"))
    kill_pct = cfg.risk.max_dd_killswitch_pct
    cfg = replace(cfg, risk=replace(
        cfg.risk, daily_loss_limit_pct=100.0, max_dd_killswitch_pct=100.0))

    kalender_kosong = pd.DataFrame(columns=["released_at", "event_id", "event_name", "z"])
    decision_fn = make_decision_fn(calendar=kalender_kosong, betas={}, cfg=cfg)

    hari0 = m15.index[WARMUP_BARS].strftime("%Y-%m-%d")
    state = RiskState(day=hari0, equity_at_day_start=INITIAL_EQUITY, peak_equity=INITIAL_EQUITY)

    print("\nMenjalankan backtest M15 (satu jalan, veto_only, tanpa optimasi parameter)...")
    print("Limit risiko DIMATIKAN saat mengukur — overlay operasional dilaporkan terpisah.")
    hasil = run_backtest(
        m15=m15, h4=h4, decision_fn=decision_fn, risk_state=state,
        symbol_spec=SPEC, cost_model=COST, warmup_bars=WARMUP_BARS,
        initial_equity=INITIAL_EQUITY, from_risk_cfg=cfg.risk,
    )

    ringkas = hasil.summary()
    print("\nSeluruh periode:")
    for k, v in ringkas.items():
        print(f"  {k:20s}: {v}")

    ekuitas = hasil.equity_curve
    print("\nOverlay operasional:")
    lapor_killswitch(ekuitas, kill_pct)

    tertutup = hasil.closed_trades
    harga = m15["close"].loc[ekuitas.index[0]:]

    layak = sizing_layak_per_tahun(m15, ekuitas, cfg)

    baris: list[dict] = []
    for tahun, eq_tahun in ekuitas.groupby(ekuitas.index.year):
        trades_tahun = [t for t in tertutup if t.exit_time.year == tahun]
        harga_tahun = harga[harga.index.year == tahun]
        m = metrics_for_slice(eq_tahun, trades_tahun, harga_tahun)
        if m is None:
            m = {"n_trades": 0, "return_pct": 0.0, "max_dd_pct": 0.0,
                 "win_rate_pct": float("nan"), "profit_factor": float("nan"),
                 "sharpe": float("nan"),
                 "buy_hold_pct": round((float(harga_tahun.iloc[-1]) / float(harga_tahun.iloc[0]) - 1) * 100.0, 2)
                 if len(harga_tahun) > 0 else float("nan")}
        bh = float(m["buy_hold_pct"]) if np.isfinite(m["buy_hold_pct"]) else 0.0
        rezim = "naik" if bh > 5 else ("turun" if bh < -5 else "menyamping")
        baris.append({"periode": int(tahun), **m, "rezim": rezim,
                       "sizing_layak": layak.get(int(tahun), True)})

    df = pd.DataFrame(baris)
    print("\n" + "-" * 78)
    print("PER TAHUN KALENDER")
    print(df.to_string(index=False))

    # Tahun dengan sizing tidak layak
    tidak_layak = df[~df["sizing_layak"]]["periode"].tolist()
    if tidak_layak:
        print(f"\n  Tahun dengan sizing_layak=False DIKELUARKAN dari agregat rezim:")
        for t in tidak_layak:
            print(f"    {t}: lot mentah < volume_min=0.01 pada ATR tipikal tahun itu")

    dinilai = df[df["sizing_layak"]]
    print("\n" + "-" * 78)
    print("AGREGAT PER REZIM (label dari return beli-dan-tahan tahun itu sendiri)")
    for rezim in ["naik", "menyamping", "turun"]:
        sub = dinilai[dinilai["rezim"] == rezim]
        if sub.empty:
            print(f"  {rezim:12s}: tidak ada tahun berlabel ini")
            continue
        ret_rata = sub["return_pct"].mean()
        bh_rata = sub["buy_hold_pct"].mean()
        dd_max = sub["max_dd_pct"].max()
        sh_rata = sub["sharpe"].mean()
        print(f"  {rezim:12s}: {len(sub)} tahun, return rata-rata {ret_rata:+.2f}%/th "
              f"(beli-tahan {bh_rata:+.2f}%/th), maxDD terburuk {dd_max:.2f}%, "
              f"Sharpe rata-rata {sh_rata:.2f}")

    print("\n" + "-" * 78)
    pnls = [t.net_pnl for t in tertutup]
    if pnls:
        dd_dist = resample_drawdown_pct(pnls, INITIAL_EQUITY, n_iter=10_000, seed=1)
        perm = permutation_test_total_pnl(pnls, n_iter=10_000, seed=1)
        print("Monte Carlo (10.000 iterasi, seluruh periode):")
        print(f"  max drawdown p95    : {np.percentile(dd_dist, 95):.2f}%")
        print(f"  permutation p-value : {perm.p_value:.4f} "
              f"({'SIGNIFIKAN' if perm.significant else 'TIDAK signifikan'})")

    REPORTS_DIR.mkdir(exist_ok=True)
    out_csv = REPORTS_DIR / "ext_regime_test.csv"
    df.to_csv(out_csv, index=False)
    print(f"\nDetail disimpan ke {out_csv}")

    catat_trial()

    print("\n" + "=" * 78)
    print("CATATAN INTERPRETASI:")
    print("  - Data eksternal = XAUUSD, bukan XAUUSDm broker. Spread diasumsikan tetap 0,26.")
    print("  - Timezone diasumsikan UTC+2. Cek silang dengan data broker di 2024.")
    print("  - Jalur A tidak aktif (kalender dimulai 2020, tapi data ini 2009-2026).")
    print("  - Satu jalan, tanpa walk-forward. Parameter tidak dioptimasi → tidak ada")
    print("    overfitting dari proses ini, tapi juga tidak ada bukti stabilitas parameter.")
    print("=" * 78)
    return 0


def catat_trial() -> None:
    path = REPORTS_DIR / "trial_log.csv"
    lama = pd.read_csv(path) if path.exists() else pd.DataFrame()
    sudah_pernah = len(lama) > 0 and (lama["script"] == "scripts/ext_regime_test.py").any()
    n_configs = 0 if sudah_pernah else 1
    kumulatif = int(lama["cumulative"].max()) + n_configs if len(lama) else 1
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        if not len(lama):
            writer.writerow(["date", "script", "description", "n_configs", "cumulative", "notes"])
        writer.writerow([
            date.today().isoformat(),
            "scripts/ext_regime_test.py",
            "Uji lintas rezim desain M15 pada data XAUUSD eksternal 2009-2026 (veto_only, tanpa optimasi)",
            n_configs,
            kumulatif,
            "Satu konfigurasi, tidak ada pencarian parameter. Menutup batasan rezim tunggal M15 broker.",
        ])
    print(f"Trial dicatat ke {path} "
          f"(n_configs={n_configs}, kumulatif {kumulatif}).")


if __name__ == "__main__":
    raise SystemExit(main())
