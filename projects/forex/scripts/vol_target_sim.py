"""scripts/vol_target_sim.py — Overlay vol targeting + filter tren harian.

HIPOTESIS INI SUDAH DIPRA-REGISTRASI di BUKU_PUTIH.md (bagian "PRA-REGISTRASI H-1")
SEBELUM skrip ini dijalankan. Seluruh parameter di bawah ditetapkan di muka dari
praktik standar industri (managed futures/CTA, risk parity) -- BUKAN dari pemindaian
pada data ini. Menyetelnya setelah melihat hasil akan mengubah satu hipotesis
pra-registrasi menjadi pencarian, dan itu dilarang oleh pra-registrasinya sendiri.

PERBEDAAN KATEGORI DARI 59 TRIAL SEBELUMNYA
--------------------------------------------
Semua percobaan sebelumnya memburu alpha ARAH intraday: apakah EMA/ADX/DXY/COT/US10Y
bisa memprediksi ke mana emas bergerak dalam hitungan jam. Semuanya gagal.

Skrip ini tidak mengklaim menemukan inefisiensi. Ia menguji klaim yang berbeda:
bahwa PROFIL RISIKO dari drift yang sudah terbukti ada (+9,63%/th selama 2009-2025)
bisa diperbaiki dengan dua alat standar -- menghindari fase bear panjang lewat filter
tren, dan menstabilkan risiko per satuan waktu lewat vol targeting.

Pembandingnya karena itu bukan nol, melainkan beli-dan-tahan itu sendiri.

TIGA VARIAN (memisahkan sumbangan tiap komponen)
-------------------------------------------------
    V1  filter tren saja      -- long bila close > EMA200 D1, flat bila tidak
    V2  vol targeting saja    -- selalu long, ukuran diskalakan oleh vol realisasi
    V3  keduanya

KRITERIA LULUS (dikunci di BUKU_PUTIH.md sebelum dijalankan)
-------------------------------------------------------------
Harus melewati KETIGANYA terhadap beli-dan-tahan; gagal salah satu = gagal:
    1. return/DD > 8,18
    2. Sharpe    > 0,658
    3. max DD    < 45,1%

ATURAN ANTI-LOOK-AHEAD
----------------------
Posisi hari-t ditentukan HANYA dari data sampai penutupan hari t-1 (`.shift(1)`),
sesuai aturan arsitektur #4. Return hari-t dikalikan posisi yang sudah ditetapkan
kemarin, bukan posisi yang dihitung dari harga hari ini.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\vol_target_sim.py
"""

from __future__ import annotations

import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

REPORTS = Path("reports")
TRIAL_LOG = REPORTS / "trial_log.csv"

# Aset yang bisa diuji. BTC adalah VALIDASI SILANG-ASET: parameter identik, nol
# perubahan. Bila desain yang sama bekerja pada aset dengan mikrostruktur berbeda,
# itu bukti mekanismenya nyata dan bukan penyesuaian terhadap emas.
ASSETS = {
    "gold": {
        "file": Path("data/bars_xauusd_ext_m15.csv"),
        "label": "XAUUSD 2009-2025",
        "max_year": 2025,
        # Spread 0,26 USD/oz -- sama dengan seluruh backtest proyek.
        "spread": 0.26,
        "slippage": 0.05,
        "price_col": "close",
        "time_col": "datetime",
    },
    "btc": {
        "file": Path("data/bars_btcusdt_m15.csv"),
        "label": "BTCUSDT 2017-2025",
        "max_year": 2025,
        # Dataset BTC TIDAK punya kolom spread (nol di sumber). CLAUDE.md mewajibkan
        # spread dikonfigurasi eksplisit per simbol sebelum backtest. 0,05% dari harga
        # adalah spread taker khas bursa kripto utama -- dinyatakan sebagai fraksi,
        # dikonversi ke satuan harga saat dipakai.
        "spread_frac": 0.0005,
        "slippage_frac": 0.0002,
        "price_col": "close",
        "time_col": "timestamp",
    },
}

# ── Instrumen harian dari Yahoo (v0.19) — VALIDASI SILANG-ASET DIPERLUAS ─────
# Kegagalan V3 di BTC (v0.17) tidak bisa membedakan dua kemungkinan: desainnya
# spesifik-emas, atau BTC aset yang tidak cocok karena volatilitasnya 4-5x emas
# sehingga target vol 15% memaksa under-exposure. Satu kegagalan tidak cukup
# menjawabnya; delapan aset dengan rezim volatilitas berbeda-beda bisa.
#
# BIAYA: Yahoo tidak menyediakan spread. Dipakai satu angka SERAGAM 0,02% per
# perubahan eksposur untuk semua instrumen. Itu asumsi, dan sengaja konservatif:
# spread emas yang benar-benar terukur di akun broker adalah 0,160 USD/oz pada
# harga ~$2.000, yaitu 0,008% — jadi 0,02% kira-kira 2,5x lebih mahal dari
# kenyataan pada emas. Memilih satu angka seragam yang agak mahal lebih jujur
# daripada mengarang delapan angka berbeda yang tidak pernah diukur.
BIAYA_SERAGAM_FRAC = 0.0002

INSTRUMEN_HARIAN = {
    "gcf": ("GC=F emas berjangka", "data/bars_gcf_d1.csv"),
    "sif": ("SI=F perak berjangka", "data/bars_sif_d1.csv"),
    "hgf": ("HG=F tembaga berjangka", "data/bars_hgf_d1.csv"),
    "clf": ("CL=F minyak WTI", "data/bars_clf_d1.csv"),
    "gspc": ("^GSPC S&P 500", "data/bars_idx_gspc_d1.csv"),
    "eurusd": ("EUR/USD", "data/bars_eurusdx_d1.csv"),
    "usdjpy": ("USD/JPY", "data/bars_usdjpyx_d1.csv"),
    "gbpusd": ("GBP/USD", "data/bars_gbpusdx_d1.csv"),
}

for _k, (_label, _path) in INSTRUMEN_HARIAN.items():
    ASSETS[_k] = {
        "file": Path(_path),
        "label": f"{_label} 2005-2026",
        "max_year": 2026,
        "spread_frac": BIAYA_SERAGAM_FRAC,
        "slippage_frac": BIAYA_SERAGAM_FRAC / 2.0,
        "price_col": "close",
        "time_col": "datetime",
        "sudah_harian": True,
    }

# ─── Parameter PRA-REGISTRASI — jangan disetel setelah melihat hasil ──────────
EMA_TREND_DAYS = 200        # filter rezim bull/bear jangka panjang
VOL_WINDOW_DAYS = 20        # jendela volatilitas realisasi (~1 bulan bursa)
TARGET_VOL_ANNUAL = 0.15    # 15% tahunan, mendekati vol jangka panjang emas
MAX_EXPOSURE = 1.5          # batas atas eksposur; cegah leverage absurd saat vol rendah
REBALANCE_DAYS = 5          # rebalans mingguan; memotong turnover ~5x vs harian
TRADING_DAYS = 252

# ─── Biaya ───────────────────────────────────────────────────────────────────
# Spread 0,26 USD/oz (sama dengan seluruh backtest proyek). Dinyatakan sebagai
# fraksi harga supaya bisa dikalikan perubahan eksposur.
SPREAD_USD_PER_OZ = 0.26
SLIPPAGE_USD_PER_OZ = 0.05

# ─── Kriteria lulus (dikunci di BUKU_PUTIH.md) ───────────────────────────────
AMBANG_RETURN_DD = 8.18
AMBANG_SHARPE = 0.658
AMBANG_MAX_DD = 45.1


def load_daily(cfg: dict) -> pd.Series:
    """Harga penutupan harian dari data M15, dibatasi <= max_year."""
    tc = cfg["time_col"]
    raw = pd.read_csv(cfg["file"], parse_dates=[tc], index_col=tc)
    col = raw[cfg["price_col"]]
    # Berkas Yahoo sudah harian; berkas M15 perlu diresample. Meresample data
    # yang sudah harian tidak merusak apa pun, tapi menyisipkan baris kosong
    # untuk akhir pekan -- karena itu dibedakan eksplisit.
    daily = col.dropna() if cfg.get("sudah_harian") else col.resample("1D").last().dropna()
    daily = daily[daily.index.year <= cfg["max_year"]]
    # Harga <= 0 (CL=F pada 2020-04-20, WTI menyentuh -$37) membuat return
    # persentase tidak terdefinisi. Dipotong di titik itu dan disebut, bukan
    # dibuang diam-diam.
    if (daily <= 0).any():
        potong = daily.index[daily <= 0][0]
        print(f"    CATATAN: harga <= 0 pada {potong.date()} — deret dipotong di situ")
        daily = daily[daily.index < potong]
    return daily


def cost_fraction(price: pd.Series, cfg: dict) -> pd.Series:
    """Biaya per satuan perubahan eksposur, sebagai fraksi harga.

    Emas dinyatakan dalam USD/oz absolut; kripto dalam fraksi harga, karena
    spread bursa kripto proporsional terhadap harga sedangkan spread broker
    CFD emas praktis konstan.
    """
    if "spread_frac" in cfg:
        return pd.Series(cfg["spread_frac"] + cfg["slippage_frac"], index=price.index)
    return (cfg["spread"] + cfg["slippage"]) / price


def metrics(equity: pd.Series, label: str) -> dict:
    """Metrik standar dari kurva ekuitas harian."""
    ret = equity.pct_change().dropna()
    total_ret = (equity.iloc[-1] / equity.iloc[0] - 1.0) * 100.0
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    cagr = ((equity.iloc[-1] / equity.iloc[0]) ** (1.0 / years) - 1.0) * 100.0
    sharpe = (float(ret.mean() / ret.std(ddof=1) * np.sqrt(TRADING_DAYS))
              if len(ret) > 1 and ret.std(ddof=1) > 0 else float("nan"))
    dd_series = (equity.cummax() - equity) / equity.cummax() * 100.0
    max_dd = float(dd_series.max())
    ret_dd = total_ret / max_dd if max_dd > 0 else float("nan")
    downside = ret[ret < 0]
    sortino = (float(ret.mean() / downside.std(ddof=1) * np.sqrt(TRADING_DAYS))
               if len(downside) > 1 and downside.std(ddof=1) > 0 else float("nan"))
    return {
        "varian": label,
        "return_pct": round(total_ret, 2),
        "cagr_pct": round(cagr, 2),
        "sharpe": round(sharpe, 3),
        "sortino": round(sortino, 3),
        "max_dd_pct": round(max_dd, 2),
        "return_dd": round(ret_dd, 2),
        "years": round(years, 2),
    }


def build_exposure(
    price: pd.Series, use_trend: bool, use_voltarget: bool
) -> pd.Series:
    """Eksposur target per hari, HANYA dari informasi sampai penutupan hari sebelumnya.

    Mengembalikan Series eksposur (0..MAX_EXPOSURE) yang sudah di-shift(1),
    yaitu siap dikalikan dengan return hari ini.
    """
    ret = price.pct_change()

    # ── Komponen 1: filter tren ───────────────────────────────────────────────
    if use_trend:
        ema = price.ewm(span=EMA_TREND_DAYS, adjust=False).mean()
        trend_on = (price > ema).astype(float)
    else:
        trend_on = pd.Series(1.0, index=price.index)

    # ── Komponen 2: vol targeting ─────────────────────────────────────────────
    if use_voltarget:
        realized_vol = ret.rolling(VOL_WINDOW_DAYS).std(ddof=1) * np.sqrt(TRADING_DAYS)
        scale = TARGET_VOL_ANNUAL / realized_vol.replace(0.0, np.nan)
        scale = scale.clip(upper=MAX_EXPOSURE)
    else:
        scale = pd.Series(1.0, index=price.index)

    raw = (trend_on * scale).clip(lower=0.0, upper=MAX_EXPOSURE)

    # ── Rebalans mingguan: tahan eksposur di antara tanggal rebalans ──────────
    rebal = pd.Series(np.nan, index=price.index)
    rebal.iloc[::REBALANCE_DAYS] = raw.iloc[::REBALANCE_DAYS]
    exposure = rebal.ffill()

    # Aturan arsitektur #4: keputusan dari bar TERTUTUP.
    return exposure.shift(1).fillna(0.0)


def simulate(price: pd.Series, exposure: pd.Series, label: str,
             cfg: dict) -> tuple[pd.Series, dict, float]:
    """Jalankan overlay dan kembalikan (kurva ekuitas, metrik, total turnover)."""
    asset_ret = price.pct_change().fillna(0.0)

    # Biaya: dibayar atas PERUBAHAN eksposur.
    cost_frac = cost_fraction(price, cfg)
    delta_exposure = exposure.diff().abs().fillna(exposure.iloc[0])
    cost = delta_exposure * cost_frac

    strat_ret = exposure * asset_ret - cost
    equity = (1.0 + strat_ret).cumprod()
    equity.iloc[0] = 1.0

    m = metrics(equity, label)
    m["turnover_per_year"] = round(
        float(delta_exposure.sum() / ((price.index[-1] - price.index[0]).days / 365.25)), 1)
    m["exposure_mean"] = round(float(exposure.mean()), 3)
    return equity, m, float(delta_exposure.sum())


def lulus(m: dict) -> tuple[bool, list[str]]:
    """Uji ketiga kriteria yang dikunci di BUKU_PUTIH.md."""
    gagal = []
    if not (m["return_dd"] > AMBANG_RETURN_DD):
        gagal.append(f"return/DD {m['return_dd']} <= {AMBANG_RETURN_DD}")
    if not (m["sharpe"] > AMBANG_SHARPE):
        gagal.append(f"Sharpe {m['sharpe']} <= {AMBANG_SHARPE}")
    if not (m["max_dd_pct"] < AMBANG_MAX_DD):
        gagal.append(f"max DD {m['max_dd_pct']}% >= {AMBANG_MAX_DD}%")
    return len(gagal) == 0, gagal


def run_asset(key: str) -> tuple[list[dict], dict, bool]:
    """Jalankan ketiga varian pada satu aset. Kembalikan (hasil, kurva, ada_lulus)."""
    cfg = ASSETS[key]
    price = load_daily(cfg)

    print("\n" + "=" * 94)
    print(f"ASET: {cfg['label']}")
    print("=" * 94)
    print(f"Data  : {len(price):,} hari, {price.index[0].date()} s.d. {price.index[-1].date()}")
    print(f"Harga : {price.iloc[0]:,.1f} -> {price.iloc[-1]:,.1f}")
    if "spread_frac" in cfg:
        print(f"Biaya : {cfg['spread_frac']:.4%} spread + {cfg['slippage_frac']:.4%} "
              f"slippage (fraksi harga)")
    else:
        print(f"Biaya : {cfg['spread']} spread + {cfg['slippage']} slippage USD/oz")

    bh_equity = price / price.iloc[0]
    bh = metrics(bh_equity, "beli-dan-tahan")
    bh["turnover_per_year"] = 0.0
    bh["exposure_mean"] = 1.0
    bh["aset"] = key

    varian = [
        ("V1 filter tren", True, False),
        ("V2 vol target", False, True),
        ("V3 keduanya", True, True),
    ]

    hasil = [bh]
    kurva = {"beli-dan-tahan": bh_equity}
    for label, use_trend, use_vt in varian:
        exposure = build_exposure(price, use_trend, use_vt)
        eq, m, _ = simulate(price, exposure, label, cfg)
        m["aset"] = key
        hasil.append(m)
        kurva[label] = eq

    print(f"\n{'Varian':<18} {'Return':>11} {'CAGR':>8} {'Sharpe':>8} {'Sortino':>8} "
          f"{'MaxDD':>8} {'Ret/DD':>8} {'Expo':>6} {'Turn/th':>8}")
    print("-" * 94)
    for m in hasil:
        print(f"{m['varian']:<18} {m['return_pct']:>+10.1f}% {m['cagr_pct']:>+7.2f}% "
              f"{m['sharpe']:>8.3f} {m['sortino']:>8.3f} {m['max_dd_pct']:>7.2f}% "
              f"{m['return_dd']:>8.2f} {m['exposure_mean']:>6.2f} {m['turnover_per_year']:>8.1f}")

    # Ambang emas dikunci di BUKU_PUTIH.md. Untuk aset lain, pembandingnya adalah
    # beli-dan-tahan aset ITU SENDIRI -- membandingkan BTC terhadap ambang emas
    # tidak berarti apa-apa.
    if key == "gold":
        amb_rdd, amb_sh, amb_dd = AMBANG_RETURN_DD, AMBANG_SHARPE, AMBANG_MAX_DD
        sumber = "dikunci di BUKU_PUTIH.md sebelum dijalankan"
    else:
        amb_rdd, amb_sh, amb_dd = bh["return_dd"], bh["sharpe"], bh["max_dd_pct"]
        sumber = "beli-dan-tahan aset ini sendiri"

    print(f"\n  Kriteria ({sumber}):")
    print(f"    return/DD > {amb_rdd}  DAN  Sharpe > {amb_sh}  DAN  max DD < {amb_dd}%")

    ada_lulus = False
    for m in hasil[1:]:
        gagal = []
        if not m["return_dd"] > amb_rdd:
            gagal.append(f"return/DD {m['return_dd']} <= {amb_rdd}")
        if not m["sharpe"] > amb_sh:
            gagal.append(f"Sharpe {m['sharpe']} <= {amb_sh}")
        if not m["max_dd_pct"] < amb_dd:
            gagal.append(f"max DD {m['max_dd_pct']}% >= {amb_dd}%")
        ok = not gagal
        ada_lulus = ada_lulus or ok
        print(f"    {m['varian']:<18} {'*** LULUS ***' if ok else 'GAGAL'}")
        for g in gagal:
            print(f"        - {g}")

    return hasil, kurva, ada_lulus


def main() -> int:
    REPORTS.mkdir(exist_ok=True)

    print("=" * 94)
    print("OVERLAY VOL TARGETING + FILTER TREN HARIAN — hipotesis pra-registrasi")
    print("BUKU_PUTIH.md bagian 'PRA-REGISTRASI H-1'")
    print("=" * 94)
    print("Parameter (ditetapkan di muka, IDENTIK untuk semua aset, TIDAK disetel):")
    print(f"  EMA tren {EMA_TREND_DAYS}h | vol {VOL_WINDOW_DAYS}h | "
          f"target {TARGET_VOL_ANNUAL:.0%} | batas {MAX_EXPOSURE}x | "
          f"rebalans {REBALANCE_DAYS}h")

    semua: list[dict] = []
    lulus_map: dict[str, bool] = {}

    for key in ASSETS:
        if not ASSETS[key]["file"].exists():
            print(f"\n[LEWAT] {key}: {ASSETS[key]['file']} tidak ada")
            continue
        hasil, kurva, ok = run_asset(key)
        semua.extend(hasil)
        lulus_map[key] = ok
        pd.DataFrame(kurva).to_csv(REPORTS / f"vol_target_equity_{key}.csv")
        if key == "gold":
            pd.DataFrame(kurva).to_csv(REPORTS / "vol_target_equity.csv")

    # ── Kesimpulan silang-aset ────────────────────────────────────────────────
    print("\n" + "=" * 94)
    print("VALIDASI SILANG-ASET — parameter identik, nol penyesuaian")
    print("=" * 94)
    for key, ok in lulus_map.items():
        print(f"  {ASSETS[key]['label']:<22} "
              f"{'ada varian yang mengungguli beli-dan-tahan' if ok else 'TIDAK ada yang mengungguli'}")
    if len(lulus_map) > 1 and all(lulus_map.values()):
        print("\n  Desain yang sama bekerja pada aset dengan mikrostruktur berbeda.")
        print("  Ini bukti mekanismenya bukan hasil penyesuaian terhadap satu aset.")
        print("  MASIH BELUM cukup untuk disebut edge -- Fase 4 & 5 tetap wajib.")
    elif len(lulus_map) > 1:
        print("\n  Hasil TIDAK konsisten antar aset. Desain harus diperlakukan")
        print("  sebagai spesifik-aset, bukan mekanisme umum.")

    out = REPORTS / "vol_target_results.csv"
    pd.DataFrame(semua).to_csv(out, index=False)
    print(f"\nHasil disimpan ke {out}")

    # ── Catat trial ───────────────────────────────────────────────────────────
    # Emas = 3 konfigurasi baru (pra-registrasi). BTC = 0 konfigurasi baru:
    # hipotesis dan parameternya IDENTIK, hanya datanya yang berbeda. Itulah
    # definisi validasi out-of-sample, bukan pencarian tambahan.
    existing = []
    if TRIAL_LOG.exists():
        with TRIAL_LOG.open("r", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    sudah_gold = any("PRA-REGISTRASI" in r.get("description", "") for r in existing)
    cumulative = int(existing[-1]["cumulative"]) if existing else 0

    baris = []
    if not sudah_gold:
        cumulative += 3
        g = [m for m in semua if m.get("aset") == "gold"]
        baris.append({
            "description": ("Overlay vol targeting + filter tren D1 EMA200 pada emas, "
                            "3 varian -- PRA-REGISTRASI"),
            "n_configs": 3,
            "notes": "; ".join(f"{m['varian']}: Sh {m['sharpe']}, r/DD {m['return_dd']}"
                               for m in g[1:]),
        })
    if "btc" in lulus_map:
        b = [m for m in semua if m.get("aset") == "btc"]
        baris.append({
            "description": ("VALIDASI SILANG-ASET: desain emas identik (nol perubahan "
                            "parameter) diterapkan pada BTCUSDT 2017-2025"),
            "n_configs": 0,
            "notes": (f"0 konfigurasi baru -- hipotesis & parameter identik, hanya data "
                      f"berbeda (validasi OOS). "
                      + "; ".join(f"{m['varian']}: Sh {m['sharpe']}, r/DD {m['return_dd']}"
                                  for m in b[1:])
                      + f". Beli-tahan BTC: Sh {b[0]['sharpe']}, r/DD {b[0]['return_dd']}. "
                      + f"Ada varian unggul: {'YA' if lulus_map['btc'] else 'TIDAK'}."),
        })

    if baris:
        with TRIAL_LOG.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["date", "script", "description",
                                              "n_configs", "cumulative", "notes"])
            for r in baris:
                w.writerow({
                    "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    "script": "scripts/vol_target_sim.py",
                    "cumulative": cumulative,
                    **r,
                })
        print(f"Trial dicatat: {len(baris)} baris, kumulatif {cumulative}")
    print("=" * 94)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
