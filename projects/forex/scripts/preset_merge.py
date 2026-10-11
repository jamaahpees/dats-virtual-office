"""Gabungkan checkpoint sel (`reports/cells/*.json`) menjadi tiga CSV laporan.

Menghasilkan berkas yang bentuknya IDENTIK dengan keluaran
`scripts/preset_backtest.py`, sehingga dashboard dan pembaca lain tidak perlu
tahu apakah hasilnya datang dari satu proses panjang atau dari 12 sel terpisah:

    reports/preset_backtest.csv
    reports/preset_weekday.csv
    reports/preset_news_conditioning.csv

Tiga aturan yang ditegakkan di sini, masing-masing menutup satu cara hasil bisa
tercemar tanpa pesan galat:

1. **Versi pustaka wajib cocok.** Sel dari pandas/numpy berbeda menghasilkan
   angka yang tidak sebanding. Ketidakcocokan = tolak, bukan peringatan.
2. **Trial dicatat SEKALI**, dan hanya untuk preset yang keempat modenya sudah
   lengkap. Menjalankan ulang satu sel tidak boleh menambah hitungan
   konfigurasi — hitungan itu menaikkan E[maxSR] untuk seluruh proyek.
3. **Preset setengah jadi ikut digabung tapi ditandai**, karena hasil sebagian
   tetap berguna untuk dibaca; yang tidak boleh adalah menganggapnya lengkap.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\preset_merge.py
    .venv\\Scripts\\python.exe scripts\\preset_merge.py --no-trial
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

from bot.config import STYLE_PRESETS
from bot.synthesis import MODES
from scripts.preset_backtest import PRESET_SPECS

REPORTS = Path("reports")
CELLS = REPORTS / "cells"
TRIAL_LOG = REPORTS / "trial_log.csv"
MERGE_MARKER = REPORTS / "preset_merge_trials.json"


def muat_sel() -> list[dict]:
    if not CELLS.exists():
        return []
    out = []
    for p in sorted(CELLS.glob("*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            # Jangan diam-diam melewati: checkpoint rusak berarti sel itu
            # harus dijalankan ulang, dan pengguna wajib tahu.
            print(f"GAGAL membaca {p.name}: {e}")
            print("  Hapus berkas itu lalu jalankan ulang selnya.")
            raise SystemExit(1)
    return out


def periksa_env(cells: list[dict]) -> None:
    """Tolak gabungan bila versi pustaka antar sel berbeda."""
    envs: dict[str, list[str]] = {}
    for c in cells:
        key = json.dumps(c.get("env", {}), sort_keys=True)
        envs.setdefault(key, []).append(f"{c['preset']}/{c['mode']}")
    if len(envs) <= 1:
        return
    print("GAGAL: sel berasal dari lingkungan pustaka yang BERBEDA.")
    print("Angka dari versi pandas/numpy berlainan tidak sebanding —")
    print("gabungannya akan terlihat sah padahal tidak.\n")
    for key, who in envs.items():
        print(f"  {key}")
        print(f"    ← {', '.join(who)}\n")
    print("Samakan versi pustaka, hapus sel yang menyimpang, jalankan ulang.")
    raise SystemExit(1)


def gabung(cells: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows, wd_rows, nc_rows = [], [], []
    for c in cells:
        s = c["summary"]
        rows.append({
            "preset": c["preset"],
            "mode": c["mode"],
            "timeframes": c["timeframes"],
            "w_tech": c["w_tech"],
            "w_fund": c["w_fund"],
            "n_trades": s["n_trades"],
            "return_pct": round(c["total_pnl"] / c["initial_equity"] * 100, 2),
            "max_dd_pct": round(s.get("max_drawdown_pct") or 0, 2),
            "dd_p95_mc": round(c["dd_p95"], 2),
            "win_rate_pct": round(s.get("win_rate") or 0, 1),
            "profit_factor": round(s.get("profit_factor") or 0, 3),
            "sharpe": None if s.get("sharpe") is None else round(s["sharpe"], 3),
            "permutation_p": round(c["p_value"], 4),
            "significant": c["p_value"] < 0.05,
        })
        for r in c["weekday"]:
            wd_rows.append({"preset": c["preset"], "mode": c["mode"], **r})
        for r in c["news_cond"]:
            nc_rows.append({"preset": c["preset"], "mode": c["mode"], **r})

    # Urutan preset & mode dipertahankan agar diff CSV antar-jalankan bersih.
    order_p = {p: i for i, p in enumerate(["scalping", "day_trading", "swing"])}
    order_m = {m: i for i, m in enumerate(MODES)}

    def sortir(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        return (df.assign(_p=df["preset"].map(order_p),
                          _m=df["mode"].map(order_m))
                  .sort_values(["_p", "_m"], kind="stable")
                  .drop(columns=["_p", "_m"])
                  .reset_index(drop=True))

    return (sortir(pd.DataFrame(rows)),
            sortir(pd.DataFrame(wd_rows)),
            sortir(pd.DataFrame(nc_rows)))


def catat_trial(cells: list[dict]) -> None:
    """Catat trial untuk preset yang LENGKAP dan belum pernah dicatat.

    Penanda disimpan di berkas terpisah, bukan disimpulkan dari trial_log —
    menyimpulkannya dari teks deskripsi akan pecah begitu redaksinya berubah.
    """
    selesai = {p for p in PRESET_SPECS
               if all(any(c["preset"] == p and c["mode"] == m for c in cells)
                      for m in MODES)}
    sudah = set()
    if MERGE_MARKER.exists():
        sudah = set(json.loads(MERGE_MARKER.read_text(encoding="utf-8")))

    baru = sorted(selesai - sudah)
    if not baru:
        if selesai:
            print(f"\nTrial: {len(selesai)} preset lengkap, semuanya sudah "
                  f"tercatat sebelumnya — tidak ada penambahan.")
        else:
            print("\nTrial: belum ada preset yang lengkap 4 mode — "
                  "tidak dicatat.")
        return

    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    kum = int(existing[-1]["cumulative"]) if existing else 0

    for preset_name in baru:
        n_new = PRESET_SPECS[preset_name]["trial_new"]
        kum += n_new
        dm = STYLE_PRESETS[preset_name].mode
        c = next(x for x in cells
                 if x["preset"] == preset_name and x["mode"] == dm)
        ret = c["total_pnl"] / c["initial_equity"] * 100
        sh = c["summary"].get("sharpe")

        with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=[
                "date", "script", "description",
                "n_configs", "cumulative", "notes"])
            w.writerow({
                "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "script": "scripts/preset_cell.py",
                "description": (
                    f"Preset {preset_name} "
                    f"({STYLE_PRESETS[preset_name].timeframes})"
                    f" — 4 mode sintesis, XAUUSD ext 2009-2025 (runner sel)"
                ),
                "n_configs": n_new,
                "cumulative": kum,
                "notes": (
                    f"Default mode {dm}: ret={ret:+.1f}%, "
                    f"Sharpe={'n/a' if sh is None else f'{sh:.2f}'}, "
                    f"p={c['p_value']:.4f}, "
                    f"n={c['summary']['n_trades']} trade. "
                    f"Analisis weekday + news conditioning."
                ),
            })

    MERGE_MARKER.write_text(json.dumps(sorted(sudah | set(baru)), indent=2),
                            encoding="utf-8")
    print(f"\nTrial dicatat: preset {', '.join(baru)} "
          f"({sum(PRESET_SPECS[p]['trial_new'] for p in baru)} konfigurasi), "
          f"kumulatif {kum}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-trial", action="store_true",
                    help="jangan menulis ke trial_log.csv")
    args = ap.parse_args()

    cells = muat_sel()
    if not cells:
        print(f"Tidak ada checkpoint di {CELLS}/ — jalankan preset_cell.py dulu.")
        return 1

    periksa_env(cells)
    main_df, wd_df, nc_df = gabung(cells)

    REPORTS.mkdir(exist_ok=True)
    main_df.to_csv(REPORTS / "preset_backtest.csv", index=False)
    wd_df.to_csv(REPORTS / "preset_weekday.csv", index=False)
    nc_df.to_csv(REPORTS / "preset_news_conditioning.csv", index=False)

    print("=" * 84)
    print(f"GABUNG {len(cells)} SEL")
    print("=" * 84)
    print(f"{'Preset':<14} {'Mode':<18} {'Trade':>8} {'Return':>9} "
          f"{'Sharpe':>8} {'PF':>7} {'DD%':>7} {'p':>8} {'Sig':>4}")
    print("─" * 84)
    for _, r in main_df.iterrows():
        sh = "n/a" if pd.isna(r["sharpe"]) else f"{r['sharpe']:.2f}"
        print(f"{r['preset']:<14} {r['mode']:<18} {r['n_trades']:>8,} "
              f"{r['return_pct']:>+8.1f}% {sh:>8} {r['profit_factor']:>7.3f} "
              f"{r['max_dd_pct']:>6.1f}% {r['permutation_p']:>8.4f} "
              f"{'✓' if r['significant'] else '✗':>4}")

    kurang = {p: [m for m in MODES
                  if not any(c["preset"] == p and c["mode"] == m
                             for c in cells)]
              for p in PRESET_SPECS}
    kurang = {p: m for p, m in kurang.items() if m}
    if kurang:
        print("\n⚠️  Preset BELUM lengkap (hasil di atas parsial):")
        for p, m in kurang.items():
            print(f"  {p}: belum ada {', '.join(m)}")

    print(f"\nDisimpan:")
    for f in ("preset_backtest.csv", "preset_weekday.csv",
              "preset_news_conditioning.csv"):
        print(f"  {REPORTS / f}")

    if not args.no_trial:
        catat_trial(cells)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
