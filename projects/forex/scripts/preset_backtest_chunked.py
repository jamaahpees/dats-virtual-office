"""Chunked & resumable backtest sel preset — pecah scalping M1 (~5,8M bar).

Latar. `scripts/preset_backtest.py` memecah per preset tapi menjalankan SATU
(preset, mode) M1 atas ~5,8 juta bar dalam satu proses; `scripts/preset_cell.py`
memecah per (preset, mode) tapi satu mode M1 masih sekali-jalan. Laju terukur
membuat sel scalping berjalan BERJAM-JAM dan satu crash membuang seluruhnya —
membaik hanya bahwa checkpoint sel ditulis di akhir.

Skrip ini memecah SATU (preset, mode) menjadi K segmen WAKTU yang TERSAMBUNG.
Kunci bit-identiknya adalah `max_lookback_bars` engine (1500): decision_fn hanya
perlu OVERLAP 1500 bar prefix tiap batas segmen untuk melihat riwayat yang
SAMA seperti satu run penuh. State antar segmen DIlanjutkan, bukan direset:

    segmen 0 : slice bars[0 : d1+1],            warmup = warmup spec
    segmen k : slice bars[d_k-1500 : d_{k+1}+1], warmup = 1500
    segmen K-1 (FINAL): slice bars[d_K-1500 : end], warmup = 1500, posisi ditutup

dengan d_k = batas bar keputusan (decision) global [d_k, d_{k+1}).

State yang disilangkan (lewat berkas carry):
  - `equity_points`  : kurva ekuitas kumulatif (untuk segmen FINAL saja;
                        non-final cukup satu poin terakhir untuk basis sizing).
  - `trades`         : daftar Trade lengkap (untuk conto summary di segmen
                        FINAL dan rekonsiliasi).
  - `open_trade`     : posisi yang masih terbuka di batas segmen.
  - `risk_state`     : RiskState ter-roll (day/equity_at_day_start/peak_equity/
                        open_positions/killed). TANPA ini kill switch dan limit
                        harian dibaca ulang tiap segmen — bug v0.11 terulang
                        (mengukur strategi TANPA limit).

RESUME & SKIP. Checkpoint tiap segmen di `reports/chunks/{preset}_{mode}_segNNN
.json` + berkas carry `..._carry{NNN}.json` + kurva `..._curve.json` (kumulatif,
ditulis atomik per segmen). Segmen yang sudah ada dilewati; menghentikan run di
tengah lalu menjalankan lagi LANJUT dari segmen berikutnya.

PARALEL. Segmen SATU (preset, mode) wajib serial (carry chain). Paralelisme
datang dari MODE: `--workers N` membuka hingga N proses, tiap proses menangani
SATU mode. Jadi untuk scalping (4 mode), maksimum paralel 4 proses pada 8 core.
Tiap worker memuat data sendiri (RAM!): M1 ~600MB + H4 + kalender ~ per worker;
pastikan RAM cukup (≳16GB untuk 4 worker).

CONSISTENCY. Tiap checkpoint menyimpan env stamp (python/pandas/numpy/scipy).
Bila versi pustaka antar segmen berbeda, finalisasi ditolak (angka tidak
sebanding) — aturan sama dengan `scripts/preset_merge.py`.

TRIAL. Skrip ini TIDAK mencatat trial sendiri. Pencatatan sekali per preset
lengkap (4 mode) dilakukan `scripts/preset_merge.py` (dipanggil --finalize).

Alur:
    # (1) jalankan (paralel internal, resumable)
    .venv\\Scripts\\python.exe scripts\\preset_backtest_chunked.py \\
        --preset scalping --all-modes --segments 18 --workers 8
    # (2) bila terpotong, ulangi baris yang sama → segmen selesai dilewati
    # (3) rangkai sel + tulis laporan + catat trial
    .venv\\Scripts\\python.exe scripts\\preset_backtest_chunked.py \\
        --preset scalping --finalize

Format sel keluaran `reports/cells/{preset}_{mode}.json` IDENTIK dengan
`scripts/preset_cell.py`, sehingga `scripts/preset_merge.py` (dan dashboard)
tidak perlu tahu hasilnya datang dari mana.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import platform
import sys
import time
from dataclasses import replace  # noqa: F401  (dipakai build_config_for_preset)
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
CHUNKS = REPORTS / "chunks"

LOOKBACK_OVERLAP = 1500  # max_lookback_bars engine; overlap antar segmen.

DEFAULT_SEGMENTS = 18
DEFAULT_WORKERS = 8


def env_stamp() -> dict:
    import scipy

    return {
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


# ── Serialisasi ─────────────────────────────────────────────────────────────

def _ts_to_str(t):
    if t is None:
        return None
    try:
        return pd.Timestamp(t).isoformat()
    except Exception:
        return str(t)


def _str_to_ts(s):
    if s is None:
        return None
    return pd.Timestamp(s)


def trade_to_dict(t) -> dict:
    return {
        "direction": int(t.direction),
        "entry_time": _ts_to_str(t.entry_time),
        "exit_time": _ts_to_str(t.exit_time),
        "entry_price": float(t.entry_price),
        "exit_price": None if t.exit_price is None else float(t.exit_price),
        "lot": float(t.lot),
        "sl": float(t.sl),
        "tp": float(t.tp),
        "exit_reason": t.exit_reason,
        "swap_paid": float(t.swap_paid),
        "commission_paid": float(t.commission_paid),
        "gross_pnl": None if t.gross_pnl is None else float(t.gross_pnl),
        "rationale": t.rationale,
    }


def dict_to_trade(d: dict):
    from backtest.engine import Trade

    return Trade(
        direction=int(d["direction"]),
        entry_time=_str_to_ts(d["entry_time"]),
        exit_time=_str_to_ts(d["exit_time"]),
        entry_price=float(d["entry_price"]),
        exit_price=None if d.get("exit_price") is None else float(d["exit_price"]),
        lot=float(d["lot"]),
        sl=float(d["sl"]),
        tp=float(d["tp"]),
        exit_reason=d.get("exit_reason"),
        swap_paid=float(d.get("swap_paid", 0.0)),
        commission_paid=float(d.get("commission_paid", 0.0)),
        gross_pnl=None if d.get("gross_pnl") is None else float(d["gross_pnl"]),
        rationale=d.get("rationale") or {},
    )


def equity_to_serial(points) -> list:
    return [[_ts_to_str(ts), float(v)] for ts, v in points]


def equity_from_serial(rows) -> list:
    return [(pd.Timestamp(a), float(b)) for a, b in rows]


def risk_state_to_dict(rs: RiskState) -> dict:
    return {
        "day": rs.day,
        "equity_at_day_start": float(rs.equity_at_day_start),
        "peak_equity": float(rs.peak_equity),
        "realized_pnl_today": float(rs.realized_pnl_today),
        "open_positions": int(rs.open_positions),
        "killed": bool(rs.killed),
    }


def dict_to_risk_state(d: dict) -> RiskState:
    return RiskState(
        day=d["day"],
        equity_at_day_start=float(d["equity_at_day_start"]),
        peak_equity=float(d["peak_equity"]),
        realized_pnl_today=float(d.get("realized_pnl_today", 0.0)),
        open_positions=int(d.get("open_positions", 0)),
        killed=bool(d.get("killed", False)),
    )


def chunk_path(preset: str, mode: str, seg: int) -> Path:
    return CHUNKS / f"{preset}_{mode}_seg{seg:03d}.json"


def carry_path(preset: str, mode: str, seg: int) -> Path:
    return CHUNKS / f"{preset}_{mode}_carry{seg:03d}.json"


def curve_path(preset: str, mode: str) -> Path:
    return CHUNKS / f"{preset}_{mode}_curve.json"


def _dd_of(summary: dict) -> float | None:
    """Max drawdown dari satu summary backtest.

    `BacktestResult.summary()` menamainya `max_drawdown_pct`; beberapa skrip
    diagnostik lain memakai `max_dd_pct`. Dibaca keduanya supaya chunk lama
    maupun baru terbaca, tetapi TIDAK memakai `or`/`get(..., 0.0)`: DD yang
    benar-benar nol dan DD yang tidak tercatat harus tetap bisa dibedakan.
    """
    for key in ("max_drawdown_pct", "max_dd_pct"):
        val = summary.get(key)
        if val is not None:
            return float(val)
    return None


def year_chunk_path(preset: str, mode: str, year: int) -> Path:
    return CHUNKS / f"{preset}_{mode}_year{year:04d}.json"


# ── Batas tahun kalender (mode --by-year) ──────────────────────────────────

def load_bars_index(path: Path, col: str, max_year: int) -> pd.DatetimeIndex:
    """Muat HANYA kolom waktu bar sinyal — jauh lebih ringan dari load_bars.

    Untuk M1 (5,7 juta baris) memuat OHLCV utuh mudah OOM. Kolom datetime saja
    cukup untuk menentukan batas tahun. `max_year` memangkas ekor >2025 sama
    seperti load_bars — jadi baris valid identik.
    """
    df = pd.read_csv(path, usecols=[col], parse_dates=[col])
    idx = pd.DatetimeIndex(df[col])
    if idx.tz is None:
        idx = idx.tz_localize("UTC")
    idx = idx.sort_values()
    idx = idx[idx.year <= max_year]
    return idx


def year_boundaries(idx: pd.DatetimeIndex) -> list[tuple[int, int, int]]:
    """(year, start_pos, end_pos_exclusive) untuk tiap tahun kalender di `idx`.

    Posisi global setelah `max_year` filter — konsisten dengan `load_bars_slice`
    (yang membaca CSV per rentang baris fisik; prefix 2026 sudah dipotong sebelumnya).
    """
    years = idx.year.values
    out = []
    for y in sorted(set(years.tolist())):
        positions = np.where(years == y)[0]
        if len(positions) == 0:
            continue
        out.append((int(y), int(positions[0]), int(positions[-1]) + 1))
    return out


# ── Batas segmen ────────────────────────────────────────────────────────────

def segment_bounds(total: int, warmup: int, segments: int) -> list[int]:
    """Batas bar KEPUTUSAN global (exclusive) per segmen: d_k.

    Decision bar global menyentuh rentang [warmup, total-1) (di engine, loop
    `range(warmup, n-1)`). Dipecah menjadi `segments` blok `[d_k, d_{k+1}}`
    dengan d_{k+1} = min(d_k + piece, total-1); blok terakhir berakhir di
    total-1. `segment_meta` menerjemahkan d_k menjadi slice/warmup/stop.
    """
    if segments < 1:
        raise ValueError("segments minimal 1")
    usable = max(0, (total - 1) - warmup)
    if usable <= 0:
        raise ValueError("data terlalu pendek: total-warmup tak cukup")
    piece = max(1, int(np.ceil(usable / segments)))
    ds = [warmup]
    cur = warmup
    for _ in range(segments - 1):
        cur = min(total - 1, cur + piece)
        if cur >= total - 1:
            break
        ds.append(cur)
    if ds[-1] < total - 1:
        ds.append(total - 1)
    return ds


def segment_meta(ds: list[int], total: int, warmup: int, k: int) -> dict:
    """Parameter engine untuk segmen k dari batas decision `ds`.

    `ds` adalah daftar BATAS (inclusive left, exclusive right): blok keputusan
    segmen k menutup [ds[k], ds[k+1]). Jumlah segmen KEPUTUSAN = len(ds)-1
    (elemen terakhir ds hanyalah penutup = total-1, bukan segmen mandiri).

    - segmen 0 : slice [0 : ds[1]+1], warmup = warmup spec.
    - segmen k>0 : slice [ds[k]-1500 : ds[k+1]+1], warmup = 1500. Bar antara
      slice_start..ds[k] adalah overlap kiri yang hanya jadi HISTORY decision_fn
      (tidak diputus ulang), dan decision_fn di bar ds[k] melihat persis
      jendela history yang sama dengan run penuh.
    - segmen FINAL (k == len(ds)-2) : slice sampai akhir, stop_bar_loc = None,
      posisi ditutup paksa di ujung.

    stop_bar_loc biarkan None (FINAL) — menaruhnya membuat engine berhenti
    mengulang bar akhir.
    """
    n_seg = len(ds) - 1
    if not (0 <= k < n_seg):
        raise ValueError(f"segmen {k} di luar [0, {n_seg}) untuk {len(ds)} batas")
    d_start = ds[k]
    d_end = total - 1 if k == n_seg - 1 else ds[k + 1]

    if k == 0:
        slice_start = 0
        warmup_k = warmup
    else:
        slice_start = max(0, d_start - LOOKBACK_OVERLAP)
        warmup_k = LOOKBACK_OVERLAP

    is_final = k == n_seg - 1
    if is_final:
        slice_end = total
        stop_bar_loc = None
    else:
        slice_end = d_end + 1
        # iterasi engine: decision di lokal [warmup_k, stop_bar_loc); global
        # bar terakhir yang diputus = d_end - 1, maka stop lokalnya:
        stop_bar_loc = d_end - slice_start
        stop_bar_loc = max(stop_bar_loc, warmup_k + 1)  # sanitize slice pendek

    return {
        "k": k,
        "is_final": is_final,
        "slice_start": int(slice_start),
        "slice_end": int(slice_end),
        "warmup": int(warmup_k),
        "stop_bar_loc": stop_bar_loc,
        "d_decision_start": int(d_start),
        "d_decision_end": int(d_end),
    }


# ── Load data (dalam worker) ────────────────────────────────────────────────

def load_preset_inputs(preset_name: str, total: int, quiet: bool = True) -> dict:
    spec = PRESET_SPECS[preset_name]

    def say(msg: str) -> None:
        if not quiet:
            print(msg, flush=True)

    say("Memuat data filter...")
    filt = load_bars(spec["filter_path"], spec["filter_col"], spec["max_year"])
    say(f"  Filter: {len(filt):,} bar")

    say("Memuat kalender...")
    try:
        cal_raw = load_calendar(spec["calendar_path"], CONFIG.fundamental)
    except Exception as e:
        say(f"  PERINGATAN: gagal memuat kalender: {e}")
        cal_raw = pd.DataFrame()

    # Beta event-study butuh harga/indeks sinyal hanya sampai 70% (data latih).
    # Muat SEBAGIAN (bukan seluruh M1) — cukup untuk split_time dan prices_train.
    n_train = int(total * 0.70)
    signal_70 = load_bars_slice(spec["signal_path"], spec["signal_col"],
                                0, n_train + 1) if not cal_raw.empty else None
    if not cal_raw.empty and len(signal_70) > 1:
        cal = add_surprise_z(cal_raw, CONFIG.fundamental)
        split_time = signal_70.index[n_train]
        cal_train = cal[cal["released_at"] <= split_time]
        prices_train = signal_70["close"].iloc[:n_train]
        say(f"  Kalender: {len(cal):,} event, latih: {len(cal_train):,}")
        betas = estimate_betas(cal_train, prices_train, CONFIG.fundamental)
        say(f"  Beta signifikan: {len(betas)} event")
    else:
        cal = pd.DataFrame()
        betas = {}
    del signal_70

    return {"filt": filt, "cal": cal, "betas": betas, "spec": spec}


def load_bars_slice(path: Path, col: str, lo: int, hi: int) -> pd.DataFrame:
    """Baca SAHA sebagian bar sinyal `[lo, hi)` (posisi global setelah potong max_year).

    `load_bars` (skrip penuh) membaca seluruh CSV ber-mode objek lalu memfilter
    `year <= max_year`; untuk M1 (5,7 juta bar) itu mudah OOM bila empat worker
    memuatnya serentak. Karena bar yang lolos `max_year` selalu PREFIX bar CSV
    (2026 ada di ekor), posisi global setelah filter sama dengan offset fisik
    file: `[lo, hi)` pada frame utuh = baris fisik `[lo, hi)`. Pemangkasan per
    segmen memakai `skiprows`+`nrows` sehingga tiap worker hanya menahan satu
    rentang, bukan seluruh 364 MB.

    Index/kolom identik dengan `load_bars` (parse datetime, utc, urut) —
    menyuntu semantik yang dijamin bit-identity.
    """
    header = pd.read_csv(path, nrows=0).columns.tolist()
    df = pd.read_csv(
        path,
        skiprows=lo + 1,       # lewati header + lo baris data
        nrows=max(0, hi - lo),
        header=None, names=header,
        parse_dates=[col], index_col=col,
    )
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df = df.sort_index()
    return df


# ── Worker mode: jalankan segmen berurutan untuk SATU (preset, mode) ────────

def run_mode(preset: str, mode: str, ds: list[int], total: int, force: bool,
             log_prefix: str = "") -> dict:
    """Proses SATU mode: jalankan seluruh segmen yang belum ada, berurutan.

    Dipanggil di dalam child process (multiprocessing). Data filter/legenda
    dimuat di dalamnya; bar sinyal dimuat PER SEGMEN lewat `load_bars_slice`
    (hanya rentang + overlap) supaya worker tidak menahan seluruh CSV M1.
    `total` datang dari induk (len(load_bars(...max_year))) — baris valid yang
    sama dengan skrip penuh, jadi ds/segment_meta konsisten antar proses.
    """
    spec = PRESET_SPECS[preset]
    warmup = spec["warmup_bars"]

    inputs = load_preset_inputs(preset, total, quiet=True)
    filt = inputs["filt"]
    cal = inputs["cal"]
    betas = inputs["betas"]
    cfg = build_config_for_preset(preset, mode)

    # ── Muat kurva kumulatif (jika ada resume). ────────────────────────────
    curve: list = []
    cpath = curve_path(preset, mode)
    if cpath.exists():
        curve = equity_from_serial(json.loads(cpath.read_text(encoding="utf-8")))

    done, skipped = 0, 0
    out = {}
    for k in range(len(ds) - 1):
        chk = chunk_path(preset, mode, k)
        if chk.exists() and not force:
            skipped += 1
            out[k] = {"seg": k, "skipped": True}
            continue

        meta = segment_meta(ds, total, warmup, k)
        t0 = time.time()

        # ── Muat bar sinyal SEGMEN ini saja (rentang + overlap). ─────────────
        # Bukan seluruh file: untuk M1 5,7 juta bar, memuat utuh di 4 worker
        # serentak = OOM. `load_bars_slice` (skiprows/nrows) memberi DataFrame
        # posisi-global [slice_start:slice_end) dengan kondisi identik dengan
        # `load_bars` skrip penuh.
        signal = load_bars_slice(spec["signal_path"], spec["signal_col"],
                                 meta["slice_start"], meta["slice_end"])

        # ── Initial state segmen ───────────────────────────────────────────
        if k == 0:
            day0 = signal.index[meta["warmup"]].strftime("%Y-%m-%d")
            risk_state = RiskState(day=day0,
                                   equity_at_day_start=INITIAL_EQUITY,
                                   peak_equity=INITIAL_EQUITY)
            trades: list = []
            open_trade = None
            # seg 0 selalu mulai dari nol: --force seg0 harus menolak kurva
            # lama yang dibangun dari segmen lain, supaya tidak menempel nilai
            # basi di timestamp yang sama (dedupe keep="last" akan menyimpan
            # nilai yang SALAH).
            curve = []
            init_points = None
        else:
            cp = carry_path(preset, mode, k - 1)
            if not cp.exists():
                raise FileNotFoundError(
                    f"carry segmen {k-1} tidak ada ({cp}). Jalankan segmen "
                    f"{k-1} dulu — segmen satu mode berjalan berurutan.")
            c = json.loads(cp.read_text(encoding="utf-8"))
            risk_state = dict_to_risk_state(c["risk_state"])
            trades = [dict_to_trade(t) for t in c["trades"]]
            open_trade = dict_to_trade(c["open_trade"]) if c.get("open_trade") else None

            # ALIAS-MATCHING: engine memutasi `open_trade` IN PLACE (swap,
            # SL/TP, exit) — objek carry yang di-deserialisasi ulang ini harus
            # menjadi objek yang sama dengan entri paling akhir di `trades`,
            # kalau tidak mutasi itu hilang dari daftar, trade seakan tak pernah
            # ditutup, dan segmen berikutnya menulis ulang versi basinya.
            # Kerjakan DI SETIAP sambungan (final maupun tidak): `force_close_at_end`
            # di segmen FINAL menutup `open_trade` in place — kalau objeknya tak
            # disinkronkan ke daftar, entry terakhir tetap ber-exit None dan
            # summary kehilangan satu trade.
            if open_trade is not None:
                for i in range(len(trades) - 1, -1, -1):
                    if (trades[i].entry_time == open_trade.entry_time
                            and abs((trades[i].entry_price or 0.0)
                                    - (open_trade.entry_price or 0.0)) < 1e-9):
                        trades[i] = open_trade
                        break
            # Non-final: cukup poin terakhir (basis sizing). FINAL: kurva penuh
            # supaya result.summary() benar (curva keseluruhan).
            if meta["is_final"]:
                init_points = curve if curve else None
            else:
                init_points = [(curve[-1][0], curve[-1][1])] if curve else None

        decision_fn = make_decision_fn(calendar=cal, betas=betas, cfg=cfg)

        result = run_backtest(
            m15=signal,  # sudah persis [slice_start:slice_end) global
            h4=filt,
            bar_duration=spec.get("bar_duration"),
            htf_bar_duration=spec.get("htf_bar_duration"),
            decision_fn=decision_fn,
            risk_state=risk_state,
            symbol_spec=SPEC,
            cost_model=spec["cost"],
            warmup_bars=meta["warmup"],
            initial_equity=INITIAL_EQUITY,
            from_risk_cfg=cfg.risk,
            max_lookback_bars=LOOKBACK_OVERLAP,
            initial_open_trade=open_trade,
            initial_trades=trades,
            initial_equity_points=init_points,
            stop_bar_loc=meta["stop_bar_loc"],
            force_close_at_end=meta["is_final"],
        )

        # ── Perbarui kurva kumulatif. ──────────────────────────────────────
        # Engine mengembalikan curva = [init_points atau titik seed sendirinya]
        # + poin segmen baru. Timestamp tumpang-tindih (<= titik terakhir yang
        # sudah tercatat) TIDAK boleh keluar lagi; non-final menambah tepat satu
        # poin basi, FINAL menambah seluruh kurva lama. Penyaringan timestamp
        # lebih aman daripada membuang elemen pertama (yang bisa saja padat).
        if init_points is None:
            new_pts = list(result.equity_curve.items())
        else:
            last_ts = init_points[-1][0]
            new_pts = [(ts, v) for ts, v in result.equity_curve.items()
                       if ts > last_ts]
        curve.extend(new_pts)

        # ── Persist: kurva, carry, checkpoint. ─────────────────────────────
        write_atomic(cpath, json.dumps(equity_to_serial(curve), indent=1))
        if meta["is_final"]:
            # carry terakhir berisi trades penuh + summary untuk finalize.
            write_atomic(carry_path(preset, mode, k), json.dumps({
                "preset": preset, "mode": mode, "seg": k,
                "trades": [trade_to_dict(t) for t in result.trades],
                "open_trade": None,
                "risk_state": risk_state_to_dict(result.risk_state),
                "final_equity": float(result.final_equity),
                "summary": {kk: (None if isinstance(vv, float)
                                  and not np.isfinite(vv) else vv)
                            for kk, vv in result.summary().items()},
                "is_final": True,
                "env": env_stamp(),
            }, indent=2))
        else:
            write_atomic(carry_path(preset, mode, k), json.dumps({
                "preset": preset, "mode": mode, "seg": k,
                "trades": [trade_to_dict(t) for t in result.trades],
                "open_trade": (trade_to_dict(result.open_trade)
                               if getattr(result, "open_trade", None) is not None
                               else None),
                "risk_state": risk_state_to_dict(result.risk_state),
                "final_equity": float(result.final_equity),
                "is_final": False,
                "env": env_stamp(),
            }, indent=2))

        write_atomic(chunk_path(preset, mode, k), json.dumps({
            "preset": preset, "mode": mode, "seg": k,
            **meta, "final_equity": float(result.final_equity),
            "n_bars": int(meta["slice_end"] - meta["slice_start"]),
            "n_trades_now": len(result.trades),
            "elapsed_sec": round(time.time() - t0, 1),
            "env": env_stamp(),
        }, indent=2))

        done += 1
        out[k] = {"seg": k, "skipped": False,
                  "final_equity": float(result.final_equity),
                  "dt": round(time.time() - t0, 1),
                  "n_trades_now": len(result.trades)}
        print(f"  [{mode}] seg{k:02d} OK — equity "
              f"{result.final_equity:,.2f} ({out[k]['dt']}s)",
              flush=True)

    return {"preset": preset, "mode": mode,
            "segments_done": done, "segments_skipped": skipped, "out": out}


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _mode_worker(args) -> dict:
    preset, mode, ds, total, force = args
    return run_mode(preset, mode, ds, total, force)


def _year_worker(args) -> dict:
    preset, mode, year, lo, hi, total, force = args
    return run_year(preset, mode, year, lo, hi, total, force)


# ── Worker tahun: satu (preset, mode, tahun) — INDEPENDEN ──────────────────

def run_year(preset: str, mode: str, year: int, lo: int, hi: int, total: int,
             force: bool) -> dict:
    """Jalankan SATU tahun sebagai backtest mandiri, dibuka secara paralel.

    Berbeda dengan skema segmen (carry chain antar bagian, wajib serial), tiap
    tahun memulai `INITIAL_EQUITY`+warmup dari EKOR kalender tahun SEBELUMNYA
    (tanpa kena subtotal). Tahun adalah unit analisisnya — di finalize, tiap
    tahun berdiri sendiri (summary + pnl) dan laporan memakai RATA-RATA tahunan,
    bukan agregat satu kurva puluhan tahun.

    Warmup 1500 bar (max_lookback_bars): momentum sinyal tiris sejalan run
    penuh, tapi gerbang event-study/filter HARIAN tetap memakai bobot kalender
    penuh yang terglobalisasi — diterima: setiap bagian diukur pada basis yang
    sama, dan laporan jujur bahwa tiap bagian dimulai dingin.
    """
    spec = PRESET_SPECS[preset]
    signal = load_bars_slice(spec["signal_path"], spec["signal_col"], lo, hi)

    inputs = load_preset_inputs(preset, total, quiet=True)
    filt = inputs["filt"]
    cal = inputs["cal"]
    betas = inputs["betas"]
    cfg = build_config_for_preset(preset, mode)
    decision_fn = make_decision_fn(calendar=cal, betas=betas, cfg=cfg)

    # Per-tahun memakai warmup spec preset — bukan LOOKBACK_OVERLAP — supaya
    # decision_fn mendapat cukup bar HTF (misal day_trading butuh 3300 M15 bar
    # agar ada ≥200 H4 bar untuk htf_ema; LOOKBACK_OVERLAP 1500 hanya memberi
    # ~94 H4 bar yang menyebabkan ValueError "hanya ada N bar H4").
    warmup = spec["warmup_bars"]
    assert len(signal) > warmup, f"tahun {year} {preset}/{mode}: bar {len(signal)} <= warmup {warmup}"

    day0 = signal.index[warmup].strftime("%Y-%m-%d")
    risk_state = RiskState(day=day0, equity_at_day_start=INITIAL_EQUITY,
                           peak_equity=INITIAL_EQUITY)
    result = run_backtest(
        m15=signal,
        h4=filt,
        bar_duration=spec.get("bar_duration"),
        htf_bar_duration=spec.get("htf_bar_duration"),
        decision_fn=decision_fn,
        risk_state=risk_state,
        symbol_spec=SPEC,
        cost_model=spec["cost"],
        warmup_bars=warmup,
        initial_equity=INITIAL_EQUITY,
        from_risk_cfg=cfg.risk,
        max_lookback_bars=LOOKBACK_OVERLAP,
        initial_open_trade=None,
        initial_trades=[],
        initial_equity_points=None,
        stop_bar_loc=None,
        force_close_at_end=True,
    )

    summary = {kk: (None if isinstance(vv, float) and not np.isfinite(vv) else vv)
               for kk, vv in result.summary().items()}

    write_atomic(year_chunk_path(preset, mode, year), json.dumps({
        "preset": preset, "mode": mode, "year": year,
        "total_pnl": float(summary.get("total_pnl", 0.0) or 0.0),
        "final_equity": float(result.final_equity),
        "summary": summary,
        "trade_count": summary.get("n_trades", 0),
        "slice": [int(lo), int(hi)],
        "n_bars": int(hi - lo),
        "warmup": int(warmup),
        "env": env_stamp(),
    }, indent=2))

    print(f"[{mode}] {year} OK — equity {result.final_equity:,.2f} "
          f"({summary.get('n_trades', 0)} trade)", flush=True)
    return {"preset": preset, "mode": mode, "year": year,
            "final_equity": float(result.final_equity),
            "n_trades": int(summary.get("n_trades", 0))}


def cmd_run_year(args) -> int:
    preset = args.preset
    spec = PRESET_SPECS[preset]

    print("Memuat indeks bar sinyal (tanpa OHLCV)...", flush=True)
    idx = load_bars_index(spec["signal_path"], spec["signal_col"], spec["max_year"])
    total = len(idx)
    if total <= spec["warmup_bars"]:
        print(f"GAGAL: total bar ({total}) <= warmup ({spec['warmup_bars']})")
        return 1

    years_all = year_boundaries(idx)
    del idx
    # Prefix tiap tahun = spec["warmup_bars"], BUKAN LOOKBACK_OVERLAP.
    # Alasan: LOOKBACK_OVERLAP=1500 bar sinyal tidak cukup untuk memastikan
    # ≥200 bar HTF yang dibutuhkan htf_ema. Contoh: 1500 M15 bar = ~94 H4 bar
    # (< 200) → ValueError. spec["warmup_bars"] sudah dirancang menjamin ini.
    year_warmup = spec["warmup_bars"]
    years = [(y, max(0, lo - year_warmup), hi) for (y, lo, hi) in years_all]
    # Tahun parsial (ujung-ujung jendela) bisa terlalu pendek untuk warmup.
    # Tahun seperti ini tidak bisa dijalankan: dilewati, bukan dibiarkan crash.
    years_short = [(y, hi - lo) for (y, lo, hi) in years if hi - lo <= year_warmup]
    years = [(y, lo, hi) for (y, lo, hi) in years if hi - lo > year_warmup]
    if years_short:
        print(f"Tahun dilewati (slice <= warmup {year_warmup} bar): "
              + ", ".join(f"{y} ({n:,} bar)" for y, n in years_short))
    if len(years) < 2:
        print(f"GAGAL: perlu ≥2 tahun, ada {len(years)}")
        return 1

    modes = list(MODES) if args.all_modes else [args.mode]
    if not modes or modes == [None]:
        print("GAGAL: pilih --mode <m> atau --all-modes")
        return 1
    tasks = [(preset, m, y, lo, hi, total, args.force)
             for m in modes for (y, lo, hi) in years]

    print(f"\n{len(years)} tahun × {len(modes)} mode = {len(tasks)} tugas "
          f"(INDEPENDEN — reset $10k tiap tahun, warmup {year_warmup} bar prefix)")
    for (y, lo, hi) in years:
        prefix = min(year_warmup, lo)
        print(f"  {y}: slice [{lo}, {hi})  ({hi-lo:,} bar; "
              f"{prefix} warmup + {hi-lo-prefix:,} trading)")
    print(f"Paralel {args.workers} proses (tanpa carry chain — semua bebas)")

    CHUNKS.mkdir(parents=True, exist_ok=True)
    # Filter tugas yang sudah ada (dilewati oleh child, tapi biar cepat kita
    # buang dulu supaya angka progres jujur).
    if not args.force:
        pre_done = [(preset, m, y, lo, hi) for (preset, m, y, lo, hi, _, _)
                    in tasks if year_chunk_path(preset, m, y).exists()]
        if pre_done:
            print(f"  {len(pre_done)} tugas sudah punya checkpoint — dilewati.")
        tasks = [t for t in tasks
                 if not year_chunk_path(t[0], t[1], t[2]).exists()]

    if not tasks:
        print("Tidak ada tugas baru — semua tahun-mode sudah lengkap.")
        return 0

    ctx = mp.get_context("spawn")
    done, fail = 0, 0
    with ctx.Pool(processes=args.workers) as pool:
        for r in pool.imap_unordered(_year_worker, tasks):
            if r is None:
                fail += 1
            else:
                done += 1
            print(f"  progres {done+fail}/{len(tasks)}", flush=True)

    print(f"\nSelesai. {done} berhasil, {fail} gagal.")
    print(f"Finalisasi dengan:")
    print(f"  .venv\\Scripts\\python.exe scripts\\preset_backtest_chunked.py "
          f"--preset {preset} --by-year --finalize")
    return 0 if fail == 0 else 1


def cmd_finalize_year(args) -> int:
    import csv

    preset = args.preset
    spec = PRESET_SPECS[preset]
    print("Memuat indeks bar sinyal untuk batas tahun...", flush=True)
    idx = load_bars_index(spec["signal_path"], spec["signal_col"], spec["max_year"])
    years_all = year_boundaries(idx)
    del idx
    year_warmup = spec["warmup_bars"]
    years = [(y, max(0, lo - year_warmup), hi) for (y, lo, hi) in years_all]
    # Sama dengan cmd_run_year — tahun dengan slice <= warmup mustahil dijalankan.
    years = [(y, lo, hi) for (y, lo, hi) in years if hi - lo > year_warmup]

    any_written = False
    log_path = REPORTS / f"{preset}_year_summary.csv"
    with log_path.open("w", newline="", encoding="utf-8-sig") as fobj:
        writer = csv.writer(fobj)
        writer.writerow(["preset", "mode", "year", "final_equity", "total_pnl",
                         "return_pct", "n_trades", "sharpe", "profit_factor",
                         "max_dd_pct", "positif"])
        for m in MODES:
            missing, rows = [], []
            for (y, lo, hi) in years:
                p = year_chunk_path(preset, m, y)
                if not p.exists():
                    missing.append(y)
                    continue
                r = json.loads(p.read_text(encoding="utf-8"))
                rows.append((y, r))
            if missing:
                print(f"  Lewati {preset}/{m}: tahun belum lengkap "
                      f"({', '.join(str(x) for x in missing)})")
                continue
            print(f"Finalisasi {preset}/{m}...", flush=True)
            _ = finalize_year_cell(preset, m, rows)
            any_written = True
            pos = 0
            for (y, r) in rows:
                s = r["summary"]
                tp = float(r.get("total_pnl") or 0.0)
                if tp > 0:
                    pos += 1
                writer.writerow([preset, m, y, r.get("final_equity"),
                                 round(tp, 2),
                                 round(100.0 * tp / INITIAL_EQUITY, 2),
                                 s.get("n_trades"), s.get("sharpe"),
                                 s.get("profit_factor"), _dd_of(s),
                                 "1" if tp > 0 else "0"])
            print(f"    sel → {preset}/{m}: {len(rows)} tahun, "
                  f"{pos}/{len(rows)} positif")

    if not any_written:
        print("Tidak ada sel yang bisa difinalisasi.")
        return 1
    print(f"\nRingkasan CSV: {log_path}")
    return 0


def finalize_year_cell(preset: str, mode: str,
                       rows: list[tuple[int, dict]]) -> dict:
    """Rangkai sel per-tahun + rata-rata (BUKAN kurva berkelanjutan).

    Skema ini mengganti agregat kurva puluhan tahun (yang membutuhkan carry
    chain) dengan tabel per-tahun independen + rata-rata. Format ini
    disandingkan dengan sel bar-chunked lewat kunci `by_year=True`.
    """
    pnls = [float(r.get("total_pnl") or 0.0) for (_, r) in rows]
    return_pcts = [100.0 * p / INITIAL_EQUITY for p in pnls]
    sharpe_vals = [r["summary"].get("sharpe") for (_, r) in rows
                   if r["summary"].get("sharpe") is not None]
    pf_vals = [r["summary"].get("profit_factor") for (_, r) in rows
               if r["summary"].get("profit_factor") is not None]
    # BacktestResult.summary() memakai kunci "max_drawdown_pct". Sebelum
    # 2026-09-10 baris ini membaca "max_dd_pct" — kunci yang tidak pernah ada —
    # sehingga dd_vals selalu kosong dan SETIAP sel melaporkan max DD 0,00%.
    # Nol itu bukan hasil, melainkan ketiadaan data yang menyamar jadi nilai
    # sah: pola yang sama dengan galat-dipetakan-ke-nol di v0.19. Fallback ke
    # nama lama dipertahankan supaya chunk lama tetap terbaca.
    dd_vals = [_dd_of(r["summary"]) for (_, r) in rows
               if _dd_of(r["summary"]) is not None]
    trade_counts = [int(r["summary"].get("n_trades") or 0) for (_, r) in rows]

    def _mean(v):
        return float(np.mean(v)) if v else 0.0

    def _std(v):
        return float(np.std(v, ddof=1)) if len(v) > 1 else 0.0

    per_year = [{
        "year": y,
        "final_equity": float(r.get("final_equity", INITIAL_EQUITY)),
        "total_pnl": float(r.get("total_pnl") or 0.0),
        "return_pct": 100.0 * float(r.get("total_pnl") or 0.0) / INITIAL_EQUITY,
        "n_trades": int(r["summary"].get("n_trades") or 0),
        "sharpe": r["summary"].get("sharpe"),
        "profit_factor": r["summary"].get("profit_factor"),
        "max_dd_pct": _dd_of(r["summary"]),
        "win_rate": r["summary"].get("win_rate"),
    } for (y, r) in rows]

    data = {
        "preset": preset,
        "mode": mode,
        "timeframes": STYLE_PRESETS[preset].timeframes,
        "w_tech": STYLE_PRESETS[preset].w_tech,
        "w_fund": STYLE_PRESETS[preset].w_fund,
        "gate_theta": STYLE_PRESETS[preset].gate_theta,
        "initial_equity": INITIAL_EQUITY,
        "by_year": True,
        "n_years": len(rows),
        "years": [y for (y, _) in rows],
        "per_year": per_year,
        # Rata-rata: pusatnya laporan per-tahun.
        "avg_return_pct": _mean(return_pcts),
        "std_return_pct": _std(return_pcts),
        "avg_sharpe": _mean(sharpe_vals),
        "std_sharpe": _std(sharpe_vals),
        "avg_profit_factor": _mean(pf_vals),
        "avg_max_dd_pct": _mean(dd_vals),
        "worst_max_dd_pct": (max(dd_vals) if dd_vals else 0.0),
        "years_positive": sum(1 for p in pnls if p > 0),
        "years_negative": sum(1 for p in pnls if p < 0),
        "total_trades": sum(trade_counts),
        # Kunci umum yang dibaca dashboard/preset_merge (fallback aman).
        "summary": {
            "n_trades": sum(trade_counts),
            "sharpe": _mean(sharpe_vals),
            "profit_factor": _mean(pf_vals) if pf_vals else None,
            "max_dd_pct": _mean(dd_vals),
            "win_rate": _mean([r["summary"].get("win_rate")
                               for (_, r) in rows
                               if r["summary"].get("win_rate") is not None]),
            "avg_return_pct": _mean(return_pcts),
        },
        "total_pnl": float(sum(pnls)),
        "monte_carlo_iter": MONTE_CARLO_ITER,
        "monte_carlo_seed": MONTE_CARLO_SEED,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": platform.node(),
        "env": env_stamp(),
        "chunked": True,
    }
    CELLS.mkdir(parents=True, exist_ok=True)
    write_atomic(CELLS / f"{preset}_{mode}.json", json.dumps(data, indent=2))
    return data


# ── Finalize ────────────────────────────────────────────────────────────────

def finalize_cell(preset: str, mode: str, ds: list[int]) -> dict:
    """Rangkai sel dari checkpoint, tulis `reports/cells/{preset}_{mode}.json`."""
    n_seg = len(ds) - 1
    # Wajib semua segmen ada.
    missing = [k for k in range(n_seg)
               if not chunk_path(preset, mode, k).exists()]
    if missing:
        raise FileNotFoundError(
            f"{preset}/{mode}: segmen belum lengkap: "
            f"{', '.join(str(x) for x in missing)}  (jalankan --all-modes dulu)")

    last_carry = json.loads(
        carry_path(preset, mode, n_seg - 1).read_text(encoding="utf-8"))
    trades = [dict_to_trade(t) for t in last_carry["trades"]]
    summary = last_carry["summary"]

    # Analisis turunan (dari daftar trade tertutup penuh).
    closed = [t for t in trades if not t.is_open]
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

    spec = PRESET_SPECS[preset]
    filt = load_bars(spec["filter_path"], spec["filter_col"], spec["max_year"])
    try:
        cal = load_calendar(spec["calendar_path"], CONFIG.fundamental)
    except Exception:
        cal = pd.DataFrame()

    wd = weekday_analysis(closed)
    nc = news_conditioning(closed, cal)

    signal_total = ds[-1] + 1  # n_signal_bars = baris sinyal valid (index global)

    data = {
        "preset": preset,
        "mode": mode,
        "timeframes": STYLE_PRESETS[preset].timeframes,
        "w_tech": STYLE_PRESETS[preset].w_tech,
        "w_fund": STYLE_PRESETS[preset].w_fund,
        "gate_theta": STYLE_PRESETS[preset].gate_theta,
        "initial_equity": INITIAL_EQUITY,
        "total_pnl": float(pnls.sum()) if len(pnls) else 0.0,
        "summary": {k: (None if isinstance(v, float) and not np.isfinite(v) else v)
                    for k, v in summary.items()},
        "dd_p95": dd_p95,
        "p_value": p_value,
        "weekday": wd.to_dict("records") if not wd.empty else [],
        "news_cond": nc.to_dict("records") if not nc.empty else [],
        "n_signal_bars": int(signal_total),
        "n_filter_bars": int(len(filt)),
        "warmup_bars": int(spec["warmup_bars"]),
        "monte_carlo_iter": MONTE_CARLO_ITER,
        "monte_carlo_seed": MONTE_CARLO_SEED,
        "elapsed_sec": 0.0,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": platform.node(),
        "env": env_stamp(),
        "chunked": True,
        "n_segments": len(ds) - 1,
    }

    CELLS.mkdir(parents=True, exist_ok=True)
    cell_p = CELLS / f"{preset}_{mode}.json"
    write_atomic(cell_p, json.dumps(data, indent=2))
    return data


def cmd_run(args) -> int:
    preset = args.preset
    spec = PRESET_SPECS[preset]
    modes = list(MODES) if args.all_modes else [args.mode]

    for key in ("signal_path", "filter_path"):
        if not spec[key].exists():
            print(f"GAGAL: {spec[key]} tidak ada")
            return 1

    total = len(load_bars(spec["signal_path"], spec["signal_col"],
                          spec["max_year"]))
    warmup = spec["warmup_bars"]
    if total <= warmup:
        print(f"GAGAL: total bar ({total}) <= warmup ({warmup})")
        return 1
    ds = segment_bounds(total, warmup, args.segments)
    n_seg = len(ds) - 1
    print(f"\nSegmen {preset} ({total:,} bar, warmup {warmup}): "
          f"{n_seg} blok keputusan")
    for k in range(n_seg):
        meta = segment_meta(ds, total, warmup, k)
        tag = "  [FINAL]" if meta["is_final"] else ""
        print(f"  seg{k:02d}: d=[{meta['d_decision_start']}, "
              f"{meta['d_decision_end']}) slice ["
              f"{meta['slice_start']}:{meta['slice_end']}) "
              f"({meta['slice_end']-meta['slice_start']:,} bar){tag}")

    CHUNKS.mkdir(parents=True, exist_ok=True)
    print(f"Mode dijalankan: {', '.join(modes)}  "
          f"(paralel {min(args.workers, len(modes))} proses, "
          f"{args.workers} minta)")

    # Multiprocessing: 1 worker = 1 mode, segmen dalamnya serial.
    ctx = mp.get_context("spawn")
    tasks = [(preset, m, ds, total, args.force) for m in modes]
    results = []
    with ctx.Pool(processes=min(args.workers, len(modes))) as pool:
        for r in pool.imap_unordered(_mode_worker, tasks):
            results.append(r)
            print(f"\n  [mode] {r['mode']} — {r['segments_done']} segmen "
                  f"dijalankan, {r['segments_skipped']} dilewati", flush=True)

    print(f"\nSelesai. Finalisasi dengan:")
    print(f"  .venv\\Scripts\\python.exe scripts\\preset_backtest_chunked.py "
          f"--preset {preset} --finalize")
    return 0


def cmd_finalize(args) -> int:
    preset = args.preset
    spec = PRESET_SPECS[preset]
    total = len(load_bars(spec["signal_path"], spec["signal_col"],
                              spec["max_year"]))
    warmup = spec["warmup_bars"]
    if total <= warmup:
        print(f"GAGAL: total bar ({total}) <= warmup ({warmup})")
        return 1
    ds = segment_bounds(total, warmup, args.segments)

    any_written = False
    n_seg = len(ds) - 1
    for m in MODES:
        missing = [k for k in range(n_seg)
                   if not chunk_path(preset, m, k).exists()]
        if missing:
            print(f"  Lewati {preset}/{m}: segmen belum lengkap "
                  f"({', '.join(str(x) for x in missing)})")
            continue
        print(f"Finalisasi {preset}/{m}...", flush=True)
        d = finalize_cell(preset, m, ds)
        any_written = True
        s = d["summary"]
        sh = s.get("sharpe")
        sh_s = "n/a" if sh is None else f"{sh:.2f}"
        print(f"    sel → {d['preset']}/{d['mode']}: "
              f"trades={s['n_trades']:,} pnl={d['total_pnl']:+,.2f} "
              f"sharpe={sh_s} p={d['p_value']:.4f}")

    if not any_written:
        print("Tidak ada sel yang bisa difinalisasi (tidak ada segmen len3kap).")
        return 1

    # Gabungkan laporan + catat trial (sekali untuk preset lengkap).
    sys.argv = (["preset_merge.py", "--no-trial"] if args.no_trial
                else ["preset_merge.py"])
    from scripts.preset_merge import main as merge_main
    try:
        return int(merge_main() or 0)
    except SystemExit as e:
        return int(e.code or 0)


def cmd_list(args) -> int:
    CHUNKS.mkdir(parents=True, exist_ok=True)
    print(f"{'Preset':<14} {'Mode':<18} {'Segmen':>7} {'Status':<12}")
    print("─" * 60)
    for preset in PRESET_SPECS:
        spec = PRESET_SPECS[preset]
        total = len(load_bars(spec["signal_path"], spec["signal_col"],
                              spec["max_year"]))
        warmup = spec["warmup_bars"]
        if total <= warmup:
            continue
        ds = segment_bounds(total, warmup, DEFAULT_SEGMENTS)
        n_seg = len(ds) - 1
        for m in MODES:
            exist = [k for k in range(n_seg)
                     if chunk_path(preset, m, k).exists()]
            status = (f"{len(exist)}/{len(ds)} selesai" if len(exist) < len(ds)
                      else "LENGKAP")
            print(f"{preset:<14} {m:<18} {len(ds):>7} {status:<12}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--preset", required=True, choices=sorted(PRESET_SPECS))
    ap.add_argument("--mode", choices=list(MODES))
    ap.add_argument("--all-modes", action="store_true")
    ap.add_argument("--segments", type=int, default=DEFAULT_SEGMENTS)
    ap.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    ap.add_argument("--force", action="store_true",
                    help="jalankan ulang walau checkpoint ada")
    ap.add_argument("--finalize", action="store_true",
                    help="rangkai sel + laporan dari segmen yang sudah ada")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-trial", action="store_true",
                    help="teruskan ke preset_merge.py tanpa menulis trial")
    ap.add_argument("--by-year", action="store_true",
                    help="pecah per tahun kalender (INDEPENDEN, bukan carry "
                         "chain) — laporan pakai rata-rata tiap tahun")
    args = ap.parse_args()

    if args.list:
        return cmd_list(args)
    if not args.finalize and not args.mode and not args.all_modes:
        ap.error("pilih --mode <m>, --all-modes, --finalize, atau --list")

    REPORTS.mkdir(exist_ok=True)
    CHUNKS.mkdir(parents=True, exist_ok=True)

    if args.by_year:
        return cmd_finalize_year(args) if args.finalize else cmd_run_year(args)
    if args.finalize:
        return cmd_finalize(args)
    return cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())