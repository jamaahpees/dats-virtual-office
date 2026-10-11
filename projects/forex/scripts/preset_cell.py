"""Jalankan SATU sel backtest preset — satu pasangan (preset, mode).

Alasan skrip ini ada: `scripts/preset_backtest.py` menulis ketiga CSV-nya
**hanya setelah ketiga preset selesai**. Pada laju terukur 115 bar/detik itu
berarti scalping M1 ~56 jam, dan satu crash di jam ke-55 menghapus seluruhnya.
Skrip ini memecah pekerjaan yang sama menjadi 12 sel independen (3 preset ×
4 mode), masing-masing menulis checkpoint sendiri begitu selesai.

Sel-selnya benar-benar independen — tidak ada state yang dibagi antar mode
maupun antar preset — jadi urutan eksekusi tidak memengaruhi hasil, dan sel
boleh dijalankan di mesin berbeda. Syaratnya satu: **versi pustaka harus sama**,
karena angka pandas/numpy yang berbeda tidak boleh dibandingkan diam-diam.
Karena itu tiap checkpoint menyimpan versinya dan `preset_merge.py` menolak
menggabungkan sel yang tidak cocok.

Skrip ini **TIDAK mencatat trial** — pencatatan terjadi sekali di
`preset_merge.py`, supaya menjalankan ulang satu sel tidak menggelembungkan
hitungan konfigurasi (yang akan menaikkan E[maxSR] tanpa hipotesis baru).

Jalankan:
    .venv\\Scripts\\python.exe scripts\\preset_cell.py --preset swing --mode weighted
    .venv\\Scripts\\python.exe scripts\\preset_cell.py --preset swing --all-modes
    .venv\\Scripts\\python.exe scripts\\preset_cell.py --list
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import CONFIG, STYLE_PRESETS
from bot.news.calendar_feed import add_surprise_z, load_calendar
from bot.news.event_study import estimate_betas
from bot.risk import RiskState
from bot.synthesis import MODES
from backtest.engine import run_backtest
from backtest.monte_carlo import permutation_test_total_pnl, resample_drawdown_pct
from backtest.runner import make_decision_fn

# Spesifikasi dipakai bersama dengan preset_backtest.py — satu sumber kebenaran.
# Mengimpornya (bukan menyalin) menjamin sel dan monolit menguji hal yang sama.
from scripts.preset_backtest import (
    INITIAL_EQUITY,
    MONTE_CARLO_ITER,
    MONTE_CARLO_SEED,
    PRESET_SPECS,
    SPEC,
    build_config_for_preset,
    load_bars,
    news_conditioning,
    weekday_analysis,
)

REPORTS = Path("reports")
CELLS = REPORTS / "cells"


def env_stamp() -> dict:
    """Versi pustaka yang memengaruhi angka hasil.

    Bukan sekadar metadata: pandas/numpy berbeda bisa menghasilkan agregasi
    dan pembulatan yang berbeda. Sel dari lingkungan berbeda tidak boleh
    digabung diam-diam.
    """
    import scipy

    return {
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def cell_path(preset: str, mode: str) -> Path:
    return CELLS / f"{preset}_{mode}.json"


def load_preset_inputs(preset_name: str, quiet: bool = False) -> dict:
    """Muat bar sinyal, bar filter, kalender, dan beta untuk satu preset.

    Dipisah dari eksekusi sel supaya `--all-modes` memuat data SEKALI untuk
    empat mode. Beta diestimasi dari 70% data awal saja (data latih), persis
    seperti `preset_backtest.py` — split-nya di sini tidak boleh berbeda,
    kalau tidak sel dan monolit menguji hal yang berlainan.
    """
    spec = PRESET_SPECS[preset_name]

    def say(msg: str) -> None:
        if not quiet:
            print(msg, flush=True)

    say("Memuat data sinyal...")
    signal = load_bars(spec["signal_path"], spec["signal_col"], spec["max_year"])
    say(f"  Sinyal: {len(signal):,} bar "
        f"({signal.index[0].date()} s.d. {signal.index[-1].date()})")

    say("Memuat data filter...")
    filt = load_bars(spec["filter_path"], spec["filter_col"], spec["max_year"])
    say(f"  Filter: {len(filt):,} bar "
        f"({filt.index[0].date()} s.d. {filt.index[-1].date()})")

    say("Memuat kalender...")
    try:
        cal_raw = load_calendar(spec["calendar_path"], CONFIG.fundamental)
    except Exception as e:
        say(f"  PERINGATAN: gagal memuat kalender: {e}")
        say("  Melanjutkan tanpa data fundamental")
        cal_raw = pd.DataFrame()

    if not cal_raw.empty:
        cal = add_surprise_z(cal_raw, CONFIG.fundamental)
        n_train = int(len(signal) * 0.70)
        split_time = signal.index[n_train]
        cal_train = cal[cal["released_at"] <= split_time]
        prices_train = signal["close"].iloc[:n_train]
        say(f"  Kalender: {len(cal):,} event, latih: {len(cal_train):,}")
        betas = estimate_betas(cal_train, prices_train, CONFIG.fundamental)
        say(f"  Beta signifikan: {len(betas)} event")
    else:
        cal = pd.DataFrame()
        betas = {}

    return {"signal": signal, "filt": filt, "cal": cal, "betas": betas,
            "spec": spec}


def run_cell(preset_name: str, mode: str, inputs: dict) -> dict:
    """Jalankan satu sel dan kembalikan dict siap-serialisasi."""
    spec = inputs["spec"]
    signal, filt = inputs["signal"], inputs["filt"]
    cfg = build_config_for_preset(preset_name, mode)

    t0 = time.time()
    decision_fn = make_decision_fn(calendar=inputs["cal"],
                                   betas=inputs["betas"], cfg=cfg)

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
        dd_dist = resample_drawdown_pct(pnls, INITIAL_EQUITY,
                                        n_iter=MONTE_CARLO_ITER,
                                        seed=MONTE_CARLO_SEED)
        dd_p95 = float(np.percentile(dd_dist, 95))
        p_value = permutation_test_total_pnl(
            pnls, n_iter=MONTE_CARLO_ITER, seed=MONTE_CARLO_SEED).p_value
    else:
        dd_p95, p_value = 0.0, 1.0

    summary = result.summary()
    wd = weekday_analysis(closed)
    nc = news_conditioning(closed, inputs["cal"])

    elapsed = time.time() - t0
    return {
        "preset": preset_name,
        "mode": mode,
        "timeframes": STYLE_PRESETS[preset_name].timeframes,
        "w_tech": STYLE_PRESETS[preset_name].w_tech,
        "w_fund": STYLE_PRESETS[preset_name].w_fund,
        "gate_theta": STYLE_PRESETS[preset_name].gate_theta,
        "initial_equity": INITIAL_EQUITY,
        "total_pnl": float(pnls.sum()) if len(pnls) else 0.0,
        "summary": {k: (None if isinstance(v, float) and not np.isfinite(v)
                        else v)
                    for k, v in summary.items()},
        "dd_p95": dd_p95,
        "p_value": p_value,
        "weekday": wd.to_dict("records") if not wd.empty else [],
        "news_cond": nc.to_dict("records") if not nc.empty else [],
        "n_signal_bars": int(len(signal)),
        "n_filter_bars": int(len(filt)),
        "warmup_bars": int(spec["warmup_bars"]),
        "monte_carlo_iter": MONTE_CARLO_ITER,
        "monte_carlo_seed": MONTE_CARLO_SEED,
        "elapsed_sec": round(elapsed, 1),
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": platform.node(),
        "env": env_stamp(),
    }


def simpan_cell(data: dict) -> Path:
    """Tulis checkpoint secara atomik.

    Tulis ke berkas sementara lalu ganti nama: kalau proses mati di tengah
    penulisan, yang tertinggal adalah checkpoint LAMA yang utuh, bukan JSON
    terpotong yang akan dianggap "sudah selesai" oleh --resume.
    """
    CELLS.mkdir(parents=True, exist_ok=True)
    dst = cell_path(data["preset"], data["mode"])
    tmp = dst.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(dst)
    return dst


def ringkas_cell(d: dict) -> str:
    s = d["summary"]
    ret = d["total_pnl"] / d["initial_equity"] * 100
    sharpe = s.get("sharpe")
    pf = s.get("profit_factor")
    return (f"    Trade: {s['n_trades']:,} | Return: {ret:+.1f}% | "
            f"Sharpe: {sharpe if sharpe is None else f'{sharpe:.2f}'} | "
            f"PF: {pf if pf is None else f'{pf:.3f}'} | "
            f"DD: {s.get('max_drawdown_pct', 0):.1f}% | "
            f"p: {d['p_value']:.4f} | {d['elapsed_sec']:.0f}s")


def cmd_list() -> int:
    CELLS.mkdir(parents=True, exist_ok=True)
    print(f"{'Preset':<14} {'Mode':<18} {'Status':<10} {'Trade':>8} "
          f"{'Return':>9} {'Sharpe':>8} {'Detik':>7}")
    print("─" * 80)
    n_done = 0
    for preset in PRESET_SPECS:
        for mode in MODES:
            p = cell_path(preset, mode)
            if not p.exists():
                print(f"{preset:<14} {mode:<18} {'belum':<10}")
                continue
            d = json.loads(p.read_text(encoding="utf-8"))
            n_done += 1
            s = d["summary"]
            ret = d["total_pnl"] / d["initial_equity"] * 100
            sh = s.get("sharpe")
            print(f"{preset:<14} {mode:<18} {'SELESAI':<10} "
                  f"{s['n_trades']:>8,} {ret:>+8.1f}% "
                  f"{('n/a' if sh is None else f'{sh:.2f}'):>8} "
                  f"{d['elapsed_sec']:>7.0f}")
    total = len(PRESET_SPECS) * len(MODES)
    print("─" * 80)
    print(f"{n_done}/{total} sel selesai")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preset", choices=sorted(PRESET_SPECS))
    ap.add_argument("--mode", choices=list(MODES))
    ap.add_argument("--all-modes", action="store_true",
                    help="jalankan keempat mode untuk --preset (data dimuat sekali)")
    ap.add_argument("--force", action="store_true",
                    help="jalankan ulang walau checkpoint sudah ada")
    ap.add_argument("--list", action="store_true",
                    help="tampilkan status seluruh sel lalu keluar")
    args = ap.parse_args()

    if args.list:
        return cmd_list()

    if not args.preset:
        ap.error("--preset wajib (atau pakai --list)")
    if not args.mode and not args.all_modes:
        ap.error("pilih --mode <m> atau --all-modes")

    modes = list(MODES) if args.all_modes else [args.mode]

    # Lewati sel yang sudah ada SEBELUM memuat data — pada scalping M1
    # pemuatan datanya sendiri makan menit dan RAM ratusan MB.
    todo = [m for m in modes
            if args.force or not cell_path(args.preset, m).exists()]
    for m in modes:
        if m not in todo:
            print(f"  Lewati {args.preset}/{m}: checkpoint sudah ada "
                  f"(pakai --force untuk mengulang)")
    if not todo:
        print("Tidak ada sel yang perlu dijalankan.")
        return 0

    spec = PRESET_SPECS[args.preset]
    for key in ("signal_path", "filter_path"):
        if not spec[key].exists():
            print(f"GAGAL: {spec[key]} tidak ada")
            return 1

    preset = STYLE_PRESETS[args.preset]
    print("=" * 84)
    print(f"SEL BACKTEST — {preset.label} ({args.preset})")
    print(f"  Timeframe: {preset.timeframes} | bobot tech={preset.w_tech} "
          f"fund={preset.w_fund} | theta={preset.gate_theta}")
    print(f"  Mode dijalankan: {', '.join(todo)}")
    print("=" * 84)

    inputs = load_preset_inputs(args.preset)

    for mode in todo:
        print(f"\n  Mode: {mode}", flush=True)
        data = run_cell(args.preset, mode, inputs)
        print(ringkas_cell(data), flush=True)
        dst = simpan_cell(data)
        print(f"    checkpoint → {dst}", flush=True)

    print(f"\nSelesai {len(todo)} sel. Gabungkan dengan:")
    print("    .venv\\Scripts\\python.exe scripts\\preset_merge.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
