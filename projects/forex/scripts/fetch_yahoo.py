"""Unduh bar HARIAN dari Yahoo Finance — instrumen baru untuk validasi silang-aset.

MENGAPA HARIAN, DAN MENGAPA INI BUKAN LANGKAH MUNDUR
------------------------------------------------------
Proyek ini menemukan hubungan monoton yang tidak pernah dinamai sebelum v0.17:

    M15  (~760 trade/th)  Sharpe -0,35
    H4   (~69 trade/th)   Sharpe +0,248
    D1 / beli-tahan (0)   Sharpe +0,658

Setiap penurunan frekuensi menaikkan Sharpe, tanpa pengecualian — seretan biaya
berskala dengan frekuensi. Dan satu-satunya desain yang pernah lulus ambang
pra-registrasi (overlay vol targeting + filter tren, BUKU_PUTIH.md v0.17) bekerja
pada data HARIAN. Jadi data harian bukan versi murahan dari data intraday; ia
persis resolusi yang dibutuhkan strategi yang terbukti.

MASALAH YANG DISELESAIKAN
-------------------------
Desain v0.17 lulus di emas tetapi GAGAL saat diterapkan ke BTC dengan parameter
identik. Dengan satu kegagalan silang-aset, kita tidak bisa membedakan dua
kemungkinan: desainnya spesifik-emas, atau BTC memang aset yang tidak cocok
(volatilitasnya 4-5x emas sehingga target vol 15% memaksa under-exposure).

Menjawabnya butuh LEBIH BANYAK aset, bukan lebih banyak parameter. Modul ini
menyediakan itu: perak, minyak, tembaga, indeks saham, obligasi, beberapa pasangan
FX — semuanya belum pernah tersentuh proyek ini.

CATATAN BIAYA — WAJIB DIBACA SEBELUM BACKTEST
----------------------------------------------
Yahoo TIDAK menyediakan spread. Kolom `spread` sengaja TIDAK dibuat di sini agar
tidak ada yang mengira nol berarti gratis. Aturan CLAUDE.md berlaku: biaya wajib
dikonfigurasi eksplisit per simbol sebelum backtest apa pun. Untuk instrumen tanpa
data spread, pakai `backtest/spread_model.py` atau tetapkan CostModel manual —
jangan pernah membiarkannya nol.

Harga juga TIDAK disesuaikan dividen/split di endpoint ini. Untuk indeks saham dan
komoditas berjangka itu tidak relevan; untuk saham individual, relevan.

DISIPLIN PEMAKAIAN
------------------
Dataset ini BELUM TERSENTUH — itulah seluruh nilainya. E[maxSR](62 trial) ≈ 2,34.
Dipakai untuk mencari-cari, ia habis persis seperti dataset sebelumnya dan hanya
menaikkan ambang tanpa memberi bukti. Tulis hipotesis di BUKU_PUTIH.md LEBIH DULU.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_yahoo.py
    .venv\\Scripts\\python.exe scripts\\fetch_yahoo.py --symbols GC=F,SI=F --start 2010-01-01
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

DATA_DIR = Path("data")
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"

# Instrumen terpilih untuk menguji apakah desain v0.17 tergeneralisasi.
# Dipilih karena keragaman KELAS ASET dan rezim volatilitasnya, bukan karena
# ada yang tampak menjanjikan -- memilih berdasarkan yang terlihat bagus adalah
# pemindaian yang menyamar.
INSTRUMEN_DEFAULT = {
    "GC=F": "emas berjangka (pembanding independen untuk XAUUSD spot)",
    "SI=F": "perak berjangka (logam, volatilitas lebih tinggi)",
    "HG=F": "tembaga berjangka (logam industri, siklus berbeda)",
    "CL=F": "minyak WTI berjangka (komoditas energi)",
    "^GSPC": "S&P 500 (ekuitas AS)",
    "EURUSD=X": "EUR/USD (FX paling likuid)",
    "USDJPY=X": "USD/JPY (FX, rezim carry)",
    "GBPUSD=X": "GBP/USD (FX)",
}


def fetch_daily(session: requests.Session, symbol: str,
                start: datetime, end: datetime, retries: int = 3) -> pd.DataFrame:
    """Ambil bar harian. Gagal dilaporkan lewat exception, TIDAK dipetakan ke kosong.

    Aturan yang dipelajari saat diagnosis Dukascopy (v0.19): jangan pernah
    memetakan galat ke nilai kosong yang juga punya arti sah, karena kegagalan
    lalu menyamar sebagai hasil.
    """
    params = {
        "period1": int(start.timestamp()),
        "period2": int(end.timestamp()),
        "interval": "1d",
    }
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = session.get(CHART_URL.format(sym=symbol), params=params, timeout=40)
            r.raise_for_status()
            payload = r.json()
            chart = payload.get("chart") or {}
            if chart.get("error"):
                raise RuntimeError(f"Yahoo menolak {symbol}: {chart['error']}")
            results = chart.get("result") or []
            if not results:
                raise RuntimeError(f"Yahoo mengembalikan hasil kosong untuk {symbol}")

            res = results[0]
            ts = res.get("timestamp") or []
            quote = (res.get("indicators", {}).get("quote") or [{}])[0]
            if not ts:
                raise RuntimeError(f"Tidak ada timestamp untuk {symbol}")

            df = pd.DataFrame(
                {k: quote.get(k) for k in ("open", "high", "low", "close", "volume")},
                index=pd.to_datetime(ts, unit="s", utc=True),
            )
            df.index.name = "datetime"
            return df.dropna(subset=["open", "high", "low", "close"])
        except Exception as e:                      # noqa: BLE001 - diulang lalu dilempar
            last_err = e
            if attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"gagal mengambil {symbol}: {last_err}")


def perbaiki_ohlc(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Jepit high/low agar benar-benar memuat open dan close.

    MENGAPA INI PERLU, DAN MENGAPA PERBAIKANNYA HANYA SEBEGINI.
    Data futures Yahoo mengandung bar yang high-nya di bawah close atau low-nya
    di atas open — diukur pada GC=F: 5,5% bar, pelanggaran median 0,25% dan
    maksimum 7,8%. Itu bukan sekadar kotor, itu merusak mekanisme backtest:
    `backtest/engine.py` menentukan apakah SL/TP tersentuh dengan membandingkan
    level terhadap high/low bar. Bila high tercatat DI BAWAH harga yang benar-benar
    terjadi, TP yang seharusnya kena akan terlewat, dan sebaliknya.

    Perbaikannya sengaja minimal dan konservatif: high dinaikkan hanya sampai
    max(open, close) dan low diturunkan hanya sampai min(open, close). Kita tidak
    tahu berapa ekstrem sebenarnya, jadi kita tidak mengarangnya — hasilnya adalah
    rentang bar TERSEMPIT yang masih konsisten secara aritmetika. Ini membuat
    backtest sedikit optimis soal jangkauan intrabar, dan itu harus disebut, bukan
    disembunyikan.

    Instrumen yang high/low-nya penting (strategi ber-SL/TP intrabar) sebaiknya
    tidak memakai sumber ini sama sekali. Untuk strategi berbasis close saja
    (seperti overlay vol targeting v0.17), masalah ini tidak menyentuh hasil.
    """
    out = df.copy()
    hi_seharusnya = out[["open", "close"]].max(axis=1)
    lo_seharusnya = out[["open", "close"]].min(axis=1)
    rusak = int(((out["high"] < hi_seharusnya) | (out["low"] > lo_seharusnya)).sum())
    out["high"] = out[["high"]].join(hi_seharusnya.rename("h2")).max(axis=1)
    out["low"] = out[["low"]].join(lo_seharusnya.rename("l2")).min(axis=1)
    return out, rusak


def validasi(df: pd.DataFrame, symbol: str) -> list[str]:
    """Pemeriksaan kewarasan dasar. Mengembalikan daftar masalah yang ditemukan."""
    masalah = []
    if df.index.has_duplicates:
        masalah.append(f"{int(df.index.duplicated().sum())} timestamp duplikat")
    if not df.index.is_monotonic_increasing:
        masalah.append("indeks tidak terurut")
    salah_ohlc = int(((df["high"] < df["low"])
                      | (df["high"] < df["close"])
                      | (df["low"] > df["close"])).sum())
    if salah_ohlc:
        masalah.append(f"{salah_ohlc} bar dengan OHLC tidak konsisten")
    if (df["close"] <= 0).any():
        masalah.append("ada harga close <= 0")
    gap = pd.Series(df.index).diff().dt.days
    if gap.max() and gap.max() > 10:
        masalah.append(f"jeda terpanjang {int(gap.max())} hari")
    return masalah


def main() -> int:
    ap = argparse.ArgumentParser(description="Unduh bar harian Yahoo Finance")
    ap.add_argument("--symbols", default=None,
                    help="dipisah koma; default: daftar instrumen terpilih")
    ap.add_argument("--start", default="2005-01-01")
    ap.add_argument("--end", default=None)
    args = ap.parse_args()

    symbols = ([s.strip() for s in args.symbols.split(",") if s.strip()]
               if args.symbols else list(INSTRUMEN_DEFAULT))
    start = datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end = (datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
           if args.end else datetime.now(timezone.utc))

    print("=" * 84)
    print("UNDUH BAR HARIAN — Yahoo Finance")
    print("=" * 84)
    print(f"Rentang  : {start:%Y-%m-%d} s.d. {end:%Y-%m-%d}")
    print(f"Instrumen: {len(symbols)}\n")

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    DATA_DIR.mkdir(exist_ok=True)

    berhasil, gagal = [], []
    for sym in symbols:
        ket = INSTRUMEN_DEFAULT.get(sym, "")
        try:
            df = fetch_daily(session, sym, start, end)
        except Exception as e:                      # noqa: BLE001
            print(f"  GAGAL {sym:<10} {e}")
            gagal.append(sym)
            continue

        df, n_rusak = perbaiki_ohlc(df)

        nama = sym.lower().replace("=", "").replace("^", "idx_")
        path = DATA_DIR / f"bars_{nama}_d1.csv"
        df.to_csv(path)

        masalah = validasi(df, sym)
        tahun = (df.index[-1] - df.index[0]).days / 365.25
        print(f"  OK    {sym:<10} {len(df):>6,} bar  "
              f"{df.index[0].date()} s.d. {df.index[-1].date()}  ({tahun:.1f} th)")
        if ket:
            print(f"        {ket}")
        print(f"        -> {path}")
        if n_rusak:
            print(f"        DIPERBAIKI: {n_rusak} bar ({n_rusak/len(df)*100:.1f}%) "
                  f"high/low tidak memuat open/close -> dijepit ke rentang "
                  f"tersempit yang konsisten")
        nonpos = int((df["close"] <= 0).sum())
        if nonpos:
            tgl = list(df.index[df["close"] <= 0].strftime("%Y-%m-%d"))
            print(f"        HARGA <= 0 pada {tgl} — untuk CL=F ini PERISTIWA NYATA")
            print(f"        (WTI menyentuh -$37 pada 2020-04-20), bukan data rusak.")
            print(f"        Return persentase dan logaritma tidak terdefinisi di")
            print(f"        titik itu; tangani eksplisit sebelum memakainya.")
        if masalah:
            print(f"        catatan: {'; '.join(masalah)}")
        berhasil.append(sym)
        time.sleep(0.4)      # jeda sopan antar permintaan

    print("\n" + "=" * 84)
    print(f"Selesai: {len(berhasil)} berhasil, {len(gagal)} gagal")
    if gagal:
        print(f"  Gagal: {', '.join(gagal)}")

    print("\n" + "!" * 84)
    print("SEBELUM MEMAKAI DATA INI UNTUK BACKTEST")
    print("!" * 84)
    print("  1. TIDAK ADA kolom spread. Biaya WAJIB dikonfigurasi eksplisit per")
    print("     simbol (CostModel atau backtest/spread_model.py). Membiarkannya")
    print("     nol berarti memperdagangkan tanpa biaya -- hasilnya fiksi.")
    print("  2. Dataset ini BELUM TERSENTUH; itulah seluruh nilainya. Tulis")
    print("     hipotesis dan ambang kelulusan di BUKU_PUTIH.md LEBIH DULU,")
    print("     baru jalankan. Sekali. Lalu catat hasilnya apa adanya.")
    print("  3. Dipakai untuk mencari-cari, ia habis seperti dataset sebelumnya")
    print("     dan hanya menaikkan E[maxSR] tanpa memberi bukti apa pun.")
    print("!" * 84)
    return 0 if berhasil else 1


if __name__ == "__main__":
    raise SystemExit(main())
