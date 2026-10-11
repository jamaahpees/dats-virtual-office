"""Unduh dan konversi dataset XAUUSD M1 2009-2026 dari HuggingFace.

Dataset: https://huggingface.co/datasets/fokan/xauusd-2009-2026
Format asli: MetaTrader CSV M1 — kolom: date, time, open, high, low, close, volume
(tanpa kolom spread)

Output yang dihasilkan:
  data/bars_xauusd_ext_m1.csv   — M1, untuk preset scalping
  data/bars_xauusd_ext_m15.csv  — M15, format identik dengan bars_m15.csv
  data/bars_xauusd_ext_h4.csv   — H4, format identik dengan bars_h4.csv

CATATAN PENTING:
  - Sumber adalah XAUUSD (bukan XAUUSDm broker kita). Harga dan slippage dapat
    berbeda dari data broker, terutama pada tahun-tahun awal.
  - Tidak ada kolom spread di sumber; kolom 'spread' diisi nilai tetap
    CONFIG.execution.max_spread_points (0,26 dalam points, yaitu 0,260 / 0,001).
    Karena spread aktual berfluktuasi, ini meremehkan biaya di bar termahal —
    batasan yang sama dengan data broker untuk tahun-tahun yang tidak punya
    spread per-bar.
  - Timezone: data MT menggunakan waktu server broker (biasanya UTC+2/UTC+3
    saat non-DST/DST). Dataset ini menggunakan UTC+2 (Eropa/Athena), dikoreksi
    ke UTC di sini. Koreksi ini tidak bisa diverifikasi sempurna.
  - Tujuan UTAMA: menutup batasan rezim tunggal M15 broker (hanya 2024-2026).
    Dataset ini membentang 2009-2026, mencakup bull 2010-2011, bear 2012-2015,
    sideways 2013-2018, bull 2019-2020, sideways 2021-2022, bull 2023-2026.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_xauusd_external.py
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

# Sembunyikan peringatan symlink HuggingFace di Windows (tidak mempengaruhi fungsi)
warnings.filterwarnings("ignore", message=".*symlinks.*")

DATA_DIR = Path("data")

# Spread tetap dalam points simbol (0,001 per point untuk XAUUSD).
# 0,26 dipakai karena itu kalibrasi broker kita dari data nyata.
# Nilai ini konsisten dengan CostModel di backtest.
SPREAD_POINTS = 260  # dalam satuan yang sama dengan kolom 'spread' MT5 (integer 0.001)

# ─── ZONA WAKTU SUMBER ───────────────────────────────────────────────────────
# DIPERBAIKI 2026-09-07 setelah audit independen. Versi lama mengasumsikan sumber
# UTC+2 dan MENGURANGI 2 jam. Itu salah arah dan salah besaran: hasilnya tertinggal
# 6-7 jam dari UTC yang sebenarnya.
#
# BUKTI (dua metode independen):
#
#   1. Jam penutupan pekanan. Bar terakhir sebelum jeda akhir pekan:
#        data ext (versi lama) : Jumat 14:45
#        broker XAUUSDm        : Jumat 20:45
#      Selisihnya persis 6 jam. Sebelum pengurangan 2 jam, sumber mentahnya
#      berakhir Jumat 16:45 — yaitu 17:00 waktu sumber. Pukul 17:00 US Eastern
#      adalah 21:00 UTC saat EDT, persis penutupan emas di broker.
#
#   2. Korelasi return M15 ext vs broker pada irisan periode:
#        geseran 0 (apa adanya) : +0,029
#        geseran +360 menit     : +0,668   <- puncak tajam
#        geseran +420 menit     : +0,429   <- puncak kedua, pola DST
#
# Kesimpulan: sumbernya **US Eastern**, bukan UTC+2. Karena itu konversinya TIDAK
# BOLEH memakai offset tetap — Eastern beralih antara UTC-5 (EST) dan UTC-4 (EDT)
# dua kali setahun. Offset tetap akan menggeser grid H4 sejauh satu jam pada
# separuh tahun, menciptakan dua diskontinuitas per tahun di dalam deret yang sama.
#
# MENGAPA INI PENTING MESKI BUKAN LOOK-AHEAD. M15 dan H4 diresample dari berkas M1
# yang sama, jadi keduanya konsisten satu sama lain dan aturan waktu-tutup di
# engine tetap berlaku. Yang rusak adalah semua yang bergantung pada JAM DINDING:
#   - grid H4 bergeser 2-3 jam terhadap sesi pasar sebenarnya
#   - `flat_before_weekend` (risk.py: Jumat jam >= 19) TIDAK PERNAH menyala pada
#     data lama, karena tidak ada satu pun bar Jumat berjam >= 15. Pada data broker
#     aturan itu aktif. Backtest ext memperdagangkan akhir pekan; backtest broker tidak.
SOURCE_TZ = "US/Eastern"


def validasi_jam_dinding(bars: pd.DataFrame, label: str) -> list[str]:
    """Periksa apakah JAM DINDING data masuk akal untuk emas spot.

    Kelas cacat ini lolos dari seluruh 299 tes yang ada, karena `validasi_dasar`
    hanya memeriksa null, duplikat, dan urutan — semuanya buta terhadap zona waktu.
    Data yang tergeser 6 jam lolos ketiganya dengan sempurna.

    Dua pemeriksaan, keduanya berdasar fakta pasar yang tidak berubah:

      1. Emas tutup Jumat sore dan buka Minggu malam. Bar terakhir sebelum jeda
         akhir pekan harus jatuh sekitar 20:00-22:00 UTC. Bila ia di siang hari,
         zona waktunya salah.
      2. Aturan `flat_before_weekend` di risk.py memicu pada Jumat jam >= 19 UTC.
         Bila tidak ada satu pun bar Jumat berjam >= 19, aturan itu MATI di
         backtest ini sementara ia hidup di data broker — dua backtest yang
         terlihat setara padahal menjalankan aturan risiko yang berbeda.
    """
    masalah: list[str] = []
    idx = bars.index
    gap = pd.Series(idx).diff()
    sebelum_jeda = pd.Series(idx).shift(1)[gap > pd.Timedelta(hours=12)].dropna()

    if len(sebelum_jeda):
        jam_modus = int(sebelum_jeda.dt.hour.mode().iloc[0])
        print(f"  {label}: bar terakhir sebelum jeda akhir pekan — "
              f"jam {jam_modus:02d} UTC (modus dari {len(sebelum_jeda)} jeda)")
        if not 19 <= jam_modus <= 22:
            masalah.append(
                f"penutupan pekanan jam {jam_modus:02d} UTC di luar rentang wajar "
                f"19-22 — zona waktu kemungkinan salah")

    jumat = idx[idx.dayofweek == 4]
    n_larut = int((jumat.hour >= 19).sum())
    print(f"  {label}: bar Jumat jam >= 19 UTC — {n_larut:,} "
          f"dari {len(jumat):,} bar Jumat")
    if n_larut == 0:
        masalah.append(
            "tidak ada bar Jumat jam >= 19 UTC — `flat_before_weekend` akan MATI "
            "pada backtest ini padahal aktif pada data broker")

    return masalah


def download_all_years() -> pd.DataFrame:
    """Unduh semua file CSV dari HuggingFace, kembalikan DataFrame M1 gabungan."""
    try:
        from huggingface_hub import hf_hub_download, list_repo_files
    except ImportError:
        print("GAGAL: huggingface_hub tidak terinstal. Jalankan:")
        print("  .venv\\Scripts\\pip install huggingface_hub")
        sys.exit(1)

    repo_id = "fokan/xauusd-2009-2026"
    files = [f for f in list_repo_files(repo_id, repo_type="dataset")
             if f.endswith(".csv") and "XAUUSD" in f]
    files.sort()
    print(f"Dataset: {repo_id}")
    print(f"Jumlah berkas: {len(files)}")

    dfs: list[pd.DataFrame] = []
    for fname in files:
        print(f"  Mengunduh {fname}...", end=" ", flush=True)
        local = hf_hub_download(repo_id, fname, repo_type="dataset")
        df = pd.read_csv(
            local, header=None,
            names=["date", "time", "open", "high", "low", "close", "volume"],
            dtype={"date": str, "time": str},
        )
        df["datetime"] = pd.to_datetime(
            df["date"] + " " + df["time"], format="%Y.%m.%d %H:%M"
        )
        df = df.drop(columns=["date", "time"])
        dfs.append(df)
        print(f"{len(df):,} bar")

    combined = pd.concat(dfs, ignore_index=True)
    return combined


def to_utc(m1: pd.DataFrame) -> pd.DataFrame:
    """Konversi stempel waktu sumber (US/Eastern) ke UTC, dengan DST ditangani.

    `tz_localize` menangani peralihan EST/EDT otomatis, jadi tidak ada offset
    tetap yang perlu ditebak. Dua kasus tepi ditangani eksplisit:

      ambiguous='infer'   — jam yang terjadi DUA KALI saat mundur ke EST.
                            'infer' memakai urutan monoton data untuk memilih.
      nonexistent='shift_forward'
                          — jam yang TIDAK ADA saat maju ke EDT. Bar semacam itu
                            seharusnya tidak ada di sumber; bila muncul karena
                            data kotor, digeser maju alih-alih melempar exception.
    """
    m1 = m1.copy()
    m1["datetime"] = (
        m1["datetime"]
        .dt.tz_localize(SOURCE_TZ, ambiguous="infer", nonexistent="shift_forward")
        .dt.tz_convert("UTC")
    )
    m1 = m1.set_index("datetime").sort_index()
    # Pastikan OHLCV numerik
    for col in ["open", "high", "low", "close", "volume"]:
        m1[col] = pd.to_numeric(m1[col], errors="coerce")
    m1 = m1.dropna(subset=["open", "high", "low", "close"])
    m1 = m1[~m1.index.duplicated(keep="last")]
    return m1


def resample_ohlcv(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Resample M1 → timeframe yang diminta."""
    ohlcv = m1[["open", "high", "low", "close", "volume"]].resample(rule).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }).dropna(subset=["open"])
    # Tambah kolom spread tetap (integer MT5-style)
    ohlcv["spread"] = SPREAD_POINTS
    # Hapus bar weekend (sabtu & minggu — emas tidak diperdagangkan)
    ohlcv = ohlcv[ohlcv.index.dayofweek < 5]
    # Hapus bar dengan range 0 (tick flat, sering di hari libur)
    ohlcv = ohlcv[ohlcv["high"] > ohlcv["low"]]
    return ohlcv


def validasi_dasar(df: pd.DataFrame, label: str) -> None:
    n_null = df[["open", "high", "low", "close"]].isnull().sum().sum()
    n_dup = df.index.duplicated().sum()
    n_inverted = (df["high"] < df["low"]).sum()
    sorted_ok = df.index.is_monotonic_increasing
    print(f"  {label}: {len(df):,} bar | null={n_null} | duplikat={n_dup} | "
          f"inverted_hl={n_inverted} | terurut={sorted_ok}")


def main() -> int:
    print("=" * 70)
    print("FETCH XAUUSD EKSTERNAL — HuggingFace fokan/xauusd-2009-2026")
    print("=" * 70)

    m1_raw = download_all_years()
    print(f"\nTotal M1 raw: {len(m1_raw):,} bar")

    print("Mengkoreksi timezone (asumsi UTC+2 → UTC)...")
    m1 = to_utc(m1_raw)
    print(f"Rentang setelah koreksi: {m1.index[0]} s.d. {m1.index[-1]}")

    print("\nResample ke M15...")
    m15 = resample_ohlcv(m1, "15min")
    validasi_dasar(m15, "M15")

    print("\nResample ke H4...")
    h4 = resample_ohlcv(m1, "4h")
    validasi_dasar(h4, "H4")

    # ── Siapkan M1 bersih untuk output ────────────────────────────────────────
    # M1 disimpan untuk preset scalping. Filter weekend + bar datar sama dengan
    # resample_ohlcv; spread diisi konstan karena sumber tidak punya data spread.
    print("\nMenyiapkan M1 bersih...")
    m1_clean = m1.copy()
    m1_clean["spread"] = SPREAD_POINTS
    m1_clean = m1_clean[m1_clean.index.dayofweek < 5]
    m1_clean = m1_clean[m1_clean["high"] > m1_clean["low"]]
    validasi_dasar(m1_clean, "M1")

    # ── Validasi jam dinding — MENOLAK menulis bila zona waktunya salah ───────
    # Ini gerbang, bukan peringatan. Berkas yang tergeser zona waktu lolos seluruh
    # validasi lama dengan sempurna dan mencemari tujuh trial sebelum ketahuan;
    # menuliskannya lagi dengan hanya sebuah peringatan akan mengulang sejarah itu.
    print("\nValidasi jam dinding (zona waktu):")
    masalah = (validasi_jam_dinding(m1_clean, "M1")
               + validasi_jam_dinding(m15, "M15")
               + validasi_jam_dinding(h4, "H4"))
    if masalah:
        print("\n" + "!" * 70)
        print("GAGAL — berkas TIDAK ditulis. Zona waktu tampaknya masih salah:")
        for m in masalah:
            print(f"  - {m}")
        print()
        print("Sumbernya US/Eastern (lihat catatan di SOURCE_TZ). Bila pemeriksaan")
        print("ini gagal setelah perbaikan, asumsi zona waktunya perlu ditinjau")
        print("ulang — JANGAN melonggarkan pemeriksaan ini agar berkasnya lolos.")
        print("!" * 70)
        return 1
    print("  -> jam dinding wajar; berkas boleh ditulis.")

    DATA_DIR.mkdir(exist_ok=True)
    out_m1 = DATA_DIR / "bars_xauusd_ext_m1.csv"
    out_m15 = DATA_DIR / "bars_xauusd_ext_m15.csv"
    out_h4 = DATA_DIR / "bars_xauusd_ext_h4.csv"
    m1_clean.to_csv(out_m1)
    m15.to_csv(out_m15)
    h4.to_csv(out_h4)

    print(f"\nDisimpan:")
    print(f"  {out_m1}  ({out_m1.stat().st_size / 1e6:.1f} MB)")
    print(f"  {out_m15}  ({out_m15.stat().st_size / 1e6:.1f} MB)")
    print(f"  {out_h4}  ({out_h4.stat().st_size / 1e6:.1f} MB)")

    print("\n" + "=" * 70)
    print("CATATAN:")
    print("  - Spread diisi tetap 260 points (0,26 price units).")
    print("  - Timezone sumber US/Eastern -> UTC, DST ditangani `tz_localize`.")
    print("    Diperbaiki 2026-09-07; versi lama memakai offset tetap UTC+2 yang")
    print("    salah arah dan membuat data tertinggal 6-7 jam. Validasi jam")
    print("    dinding di atas adalah gerbang — berkas tidak ditulis bila gagal.")
    print("  - Gunakan berkas ini untuk uji lintas rezim (backtest/runner.py).")
    print("  - JANGAN pakai untuk kalibrasi spread — nilainya bukan dari broker.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
