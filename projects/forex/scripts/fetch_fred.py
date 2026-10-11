"""Unduh deret makro dari FRED (Federal Reserve St. Louis) — gratis, tanpa kunci API.

TEMUAN PENTING: REAL YIELD AKHIRNYA TERSEDIA
--------------------------------------------
`scripts/fetch_us10y.py` mencatat batasan yang sampai sekarang belum teratasi:

    "Ini yield NOMINAL, bukan real yield. Real yield = 10Y - expected inflation.
     Tanpa data inflasi ekspektasi (TIPS/BREAKEVEN), kita pakai nominal sebagai
     proksi -- ini pendekatan yang umum dipakai dalam literatur trading praktis."

Dan `scripts/verify_nasdaq.py` menemukan DFII10 mengembalikan 403 FORBIDDEN di
tier gratis Nasdaq Data Link.

FRED menyediakannya langsung sebagai CSV publik tanpa kunci: **DFII10** adalah
imbal hasil TIPS 10 tahun, yaitu real yield yang SEBENARNYA — bukan proksi.

Ini penting secara teoritis, bukan sekadar kelengkapan. Teori oportunity cost
emas menyatakan emas bergerak terhadap real yield, bukan nominal: emas tidak
menghasilkan kupon, sehingga yang menentukan biaya memegangnya adalah imbal hasil
SETELAH inflasi. Diagnostik US10Y (trial 42-53) memakai nominal sebagai proksi dan
mendapat 1/12 sel signifikan. Variabel yang benar secara teori belum pernah diuji.

PERINGATAN DISIPLIN — BACA SEBELUM TERGODA
-------------------------------------------
Menguji DFII10 terhadap return emas adalah PEMINDAIAN BARU dan menambah trial.
Proyek ada di 62 trial dengan E[maxSR] ≈ 2,34. Diagnostik US10Y menghabiskan 12
trial dan tidak menghasilkan apa-apa justru karena dijalankan sebagai scan 3x4 sel
lalu sel terbaiknya dilihat setelah fakta.

Bila DFII10 ingin diuji, lakukan sebagai **hipotesis TUNGGAL yang ditetapkan di
muka** di BUKU_PUTIH.md: satu definisi sinyal, satu horizon, arah koefisien yang
diharapkan disebut lebih dulu (beta < 0: real yield naik -> emas turun). Bukan
matriks. Skrip ini hanya mengunduh; ia sengaja TIDAK menjalankan uji apa pun.

CATATAN POINT-IN-TIME
---------------------
FRED merevisi sebagian deret setelah publikasi awal. Untuk DGS10/DFII10 (data
pasar harian) revisi praktis tidak ada. Untuk deret makro terbitan lembaga
statistik (CPI, PDB), nilai yang diunduh hari ini adalah versi TEREVISI, bukan
yang tersedia saat itu -- memakainya sebagai sinyal historis adalah look-ahead.
Aturan arsitektur #5 berlaku: data fundamental dipakai dengan timestamp rilis.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_fred.py
    .venv\\Scripts\\python.exe scripts\\fetch_fred.py --series DFII10,T10YIE
"""

from __future__ import annotations

import argparse
import io
import sys
import time
from pathlib import Path

import pandas as pd
import requests

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

DATA_DIR = Path("data")
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"

# Deret terpilih. Kolom kedua menjelaskan MENGAPA ia relevan bagi proyek ini --
# tanpa alasan yang bisa dinyatakan, sebuah deret hanya menambah godaan memindai.
SERIES = {
    "DFII10": "Imbal hasil TIPS 10th = REAL YIELD sebenarnya. Variabel yang benar "
              "secara teori untuk emas; sebelumnya tidak tersedia (Nasdaq 403).",
    "DGS10":  "Imbal hasil Treasury 10th NOMINAL. Pembanding langsung terhadap "
              "data Alpha Vantage yang sudah ada di data/us10y_daily.csv.",
    "T10YIE": "Breakeven inflasi 10th = ekspektasi inflasi pasar. "
              "DGS10 - T10YIE ≈ DFII10; berguna untuk memeriksa konsistensi.",
    "DTWEXBGS": "Indeks dolar broad (Fed). Cakupannya lebih luas dari DXY yang "
                "gugur sebagai Komponen C (0/25 sel signifikan, v0.7).",
    "VIXCLS": "VIX. Proksi rezim risiko; relevan bagi filter, bukan arah.",
    "DGS2":   "Treasury 2th. Bersama DGS10 membentuk kemiringan kurva imbal hasil.",
}


def fetch_series(session: requests.Session, series_id: str,
                 retries: int = 3) -> pd.DataFrame:
    """Ambil satu deret FRED sebagai CSV. Galat dilempar, tidak dipetakan ke kosong."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = session.get(FRED_CSV, params={"id": series_id}, timeout=40)
            r.raise_for_status()
            teks = r.text
            if "," not in teks[:120] or len(teks) < 50:
                raise RuntimeError(
                    f"respons bukan CSV (mungkin id salah): {teks[:80]!r}")

            df = pd.read_csv(io.StringIO(teks))
            kol_tanggal = df.columns[0]
            df[kol_tanggal] = pd.to_datetime(df[kol_tanggal], utc=True)
            df = df.set_index(kol_tanggal)
            df.index.name = "date"

            # FRED memakai "." untuk hari tanpa observasi (libur pasar).
            kol = df.columns[0]
            df[kol] = pd.to_numeric(df[kol].replace(".", pd.NA), errors="coerce")
            return df.rename(columns={kol: "value"}).dropna()
        except Exception as e:                      # noqa: BLE001
            last_err = e
            if attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"gagal mengambil {series_id}: {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Unduh deret makro FRED")
    ap.add_argument("--series", default=None, help="dipisah koma; default: daftar terpilih")
    args = ap.parse_args()

    ids = ([s.strip().upper() for s in args.series.split(",") if s.strip()]
           if args.series else list(SERIES))

    print("=" * 84)
    print("UNDUH DERET MAKRO — FRED (gratis, tanpa kunci API)")
    print("=" * 84)
    print(f"Deret: {len(ids)}\n")

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (research; bot-trading)"})
    DATA_DIR.mkdir(exist_ok=True)

    berhasil, gagal = [], []
    for sid in ids:
        try:
            df = fetch_series(session, sid)
        except Exception as e:                      # noqa: BLE001
            print(f"  GAGAL {sid:<10} {e}")
            gagal.append(sid)
            continue

        path = DATA_DIR / f"fred_{sid.lower()}.csv"
        df.to_csv(path)
        tahun = (df.index[-1] - df.index[0]).days / 365.25
        print(f"  OK    {sid:<10} {len(df):>7,} obs  "
              f"{df.index[0].date()} s.d. {df.index[-1].date()}  ({tahun:.1f} th)")
        print(f"        min={df['value'].min():.2f}  max={df['value'].max():.2f}  "
              f"terkini={df['value'].iloc[-1]:.2f}")
        if sid in SERIES:
            print(f"        {SERIES[sid]}")
        print(f"        -> {path}")
        berhasil.append(sid)
        time.sleep(0.4)

    print("\n" + "=" * 84)
    print(f"Selesai: {len(berhasil)} berhasil, {len(gagal)} gagal")
    if gagal:
        print(f"  Gagal: {', '.join(gagal)}")

    # Pemeriksaan konsistensi yang gratis dan informatif: DGS10 - T10YIE ~= DFII10
    p_nom = DATA_DIR / "fred_dgs10.csv"
    p_be = DATA_DIR / "fred_t10yie.csv"
    p_real = DATA_DIR / "fred_dfii10.csv"
    if all(p.exists() for p in (p_nom, p_be, p_real)):
        nom = pd.read_csv(p_nom, index_col=0, parse_dates=True)["value"]
        be = pd.read_csv(p_be, index_col=0, parse_dates=True)["value"]
        real = pd.read_csv(p_real, index_col=0, parse_dates=True)["value"]
        gab = pd.DataFrame({"nom": nom, "be": be, "real": real}).dropna()
        if len(gab):
            selisih = (gab["nom"] - gab["be"] - gab["real"]).abs()
            print(f"\n  Pemeriksaan identitas Fisher (nominal − breakeven ≈ real):")
            print(f"    n={len(gab):,}  selisih rata-rata={selisih.mean():.4f}  "
                  f"maks={selisih.max():.4f}")
            print(f"    -> ketiganya konsisten satu sama lain."
                  if selisih.mean() < 0.05 else
                  f"    -> PERIKSA: selisihnya lebih besar dari yang diharapkan.")

    print("\n" + "!" * 84)
    print("DISIPLIN — INI YANG MENENTUKAN APAKAH DATA INI BERGUNA")
    print("!" * 84)
    print("  DFII10 adalah real yield SEBENARNYA, variabel yang benar secara teori")
    print("  untuk emas dan yang belum pernah diuji (US10Y trial 42-53 memakai")
    print("  nominal sebagai proksi).")
    print()
    print("  Mengujinya MENAMBAH TRIAL. Proyek di 62 trial, E[maxSR] ≈ 2,34.")
    print("  Diagnostik US10Y menghabiskan 12 trial tanpa hasil justru karena")
    print("  dijalankan sebagai matriks 3x4 lalu sel terbaiknya dilihat belakangan.")
    print()
    print("  Bila DFII10 diuji, lakukan sebagai HIPOTESIS TUNGGAL di BUKU_PUTIH.md:")
    print("    - satu definisi sinyal, satu horizon")
    print("    - arah yang diharapkan disebut LEBIH DULU (beta < 0)")
    print("    - ambang kelulusan dikunci sebelum data disentuh")
    print("  Bukan matriks. Skrip ini sengaja tidak menjalankan uji apa pun.")
    print("!" * 84)
    return 0 if berhasil else 1


if __name__ == "__main__":
    raise SystemExit(main())
