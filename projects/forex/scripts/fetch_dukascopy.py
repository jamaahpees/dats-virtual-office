"""Unduh data historis dari Dukascopy — tick mentah dengan BID dan ASK terpisah.

MENGAPA SUMBER INI
------------------
Dua masalah proyek diselesaikan sekaligus.

**1. Spread nyata, bukan tebakan.** `data/bars_xauusd_ext_m15.csv` memakai spread
TETAP 0,26 untuk seluruh 2009-2026. Di dunia nyata spread melebar persis saat
rilis berita dan likuiditas tipis — yaitu saat sistem tren paling mungkin masuk.
Konstanta menyembunyikan biaya ekor itu. Dukascopy memberi bid dan ask terpisah
per tick, sehingga spread per bar bisa dihitung, bukan diasumsikan. Prinsip yang
sama sudah dipegang untuk data broker (`CostModel.bar_spread_point_size`); data
eksternal selama ini melanggarnya diam-diam.

**2. Instrumen yang belum tersentuh.** Seluruh dataset proyek sudah dipakai
berkali-kali untuk mencari strategi, sehingga tidak ada lagi "soal ujian" yang
jujur. E[maxSR](62 trial) ≈ 2,34 dan naik tiap percobaan. Dukascopy menyediakan
puluhan instrumen sejak 2003 secara gratis.

PERINGATAN PEMAKAIAN — INI YANG PALING PENTING
-----------------------------------------------
Data baru hanya bernilai bila dipakai di bawah disiplin pra-registrasi: hipotesis
dan ambang kelulusan ditulis di BUKU_PUTIH.md LEBIH DULU, baru datanya disentuh.
Dipakai untuk mencari-cari, dataset ini akan habis sama seperti yang sebelumnya,
dan ambang deflated Sharpe naik lagi tanpa imbalan apa pun.

FORMAT SUMBER
-------------
URL : https://datafeed.dukascopy.com/datafeed/{SYM}/{YYYY}/{MM}/{DD}/{HH}h_ticks.bi5
      Bulan 0-INDEKS (Januari = 00). Ini sumber kesalahan paling umum.
Isi : LZMA-compressed, tiap tick 20 byte big-endian:
        uint32  milidetik sejak awal jam
        uint32  ask (bilangan bulat, dibagi point_divisor)
        uint32  bid
        float32 volume ask
        float32 volume bid
Waktu: UTC. Akhir pekan/libur mengembalikan 404 atau file kosong -- normal.

Jalankan (default: XAUUSD 3 tahun terakhir):
    .venv\\Scripts\\python.exe scripts\\fetch_dukascopy.py

Contoh lain:
    ... scripts\\fetch_dukascopy.py --symbol EURUSD --start 2015-01-01 --end 2024-12-31
    ... scripts\\fetch_dukascopy.py --symbol XAUUSD --start 2009-01-01 --end 2025-12-31
"""

from __future__ import annotations

import argparse
import lzma
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")

DATA_DIR = Path("data")
BASE_URL = "https://datafeed.dukascopy.com/datafeed"

# Tiap tick 20 byte: ms, ask, bid, vol_ask, vol_bid
TICK_STRUCT = struct.Struct(">3I2f")
TICK_SIZE = TICK_STRUCT.size

# Pembagi harga per instrumen. Dukascopy menyimpan harga sebagai bilangan bulat;
# pembaginya mengikuti jumlah desimal instrumen. Salah pembagi menghasilkan harga
# yang tampak masuk akal tetapi meleset 100x -- kesalahan yang sunyi, jadi peta
# ini eksplisit dan bukan tebakan dari nama simbol.
POINT_DIVISOR = {
    "XAUUSD": 1e3, "XAGUSD": 1e3,
    "USDJPY": 1e3, "EURJPY": 1e3, "GBPJPY": 1e3, "AUDJPY": 1e3, "CHFJPY": 1e3,
    "EURUSD": 1e5, "GBPUSD": 1e5, "AUDUSD": 1e5, "NZDUSD": 1e5,
    "USDCHF": 1e5, "USDCAD": 1e5, "EURGBP": 1e5, "EURCHF": 1e5,
    "USA500IDXUSD": 1e3, "USATECHIDXUSD": 1e3, "DEUIDXEUR": 1e3,
    "BRENTCMDUSD": 1e3, "LIGHTCMDUSD": 1e3,
}
DEFAULT_DIVISOR = 1e5

# Ukuran satu "point" dalam satuan harga -- kebalikan pembagi. Dipakai menyatakan
# kolom `spread` dalam POINT agar sebangun dengan data MT5 dan langsung cocok
# dengan CostModel.bar_spread_point_size di backtest/engine.py.
def point_size(symbol: str) -> float:
    return 1.0 / POINT_DIVISOR.get(symbol.upper(), DEFAULT_DIVISOR)


def hour_url(symbol: str, dt: datetime) -> str:
    """URL satu file jam. Perhatikan bulan 0-indeks."""
    return (f"{BASE_URL}/{symbol.upper()}/{dt.year:04d}/{dt.month - 1:02d}/"
            f"{dt.day:02d}/{dt.hour:02d}h_ticks.bi5")


def parse_bi5(raw: bytes, hour_start: datetime, divisor: float) -> list[tuple]:
    """Dekompresi dan bongkar satu file .bi5 menjadi daftar tick.

    File kosong (0 byte) berarti tidak ada tick pada jam itu — akhir pekan, libur,
    atau jeda likuiditas. Itu kondisi normal, bukan kesalahan.
    """
    if not raw:
        return []
    try:
        data = lzma.decompress(raw)
    except lzma.LZMAError:
        return []

    n = len(data) // TICK_SIZE
    out = []
    for i in range(n):
        ms, ask_i, bid_i, _va, _vb = TICK_STRUCT.unpack_from(data, i * TICK_SIZE)
        out.append((
            hour_start + timedelta(milliseconds=ms),
            ask_i / divisor,
            bid_i / divisor,
        ))
    return out


class AksesDitolak(RuntimeError):
    """Sumber menolak akses otomatis (bot-protection), bukan sekadar tidak ada data."""


def fetch_hour(session: requests.Session, symbol: str, dt: datetime,
               divisor: float, retries: int = 3) -> tuple[list[tuple], str]:
    """Ambil satu jam. Kembalikan (tick, status).

    status: "ok" | "kosong" | "ditolak" | "error"

    KENAPA STATUS DIPISAHKAN DARI HASIL KOSONG. Versi pertama fungsi ini menangkap
    `requests.RequestException` lalu mengembalikan `[]` — sama persis dengan
    "jam ini memang tidak ada tick". Akibatnya seluruh unduhan gagal karena
    bot-protection namun melapor "0 tick" tanpa satu pun pesan kesalahan, dan
    penyebabnya baru ketahuan setelah diagnosis terpisah.

    Ini pengulangan pola yang sudah menghukum proyek ini sebelumnya (bug look-ahead
    v0.10, RiskState dead code v0.11): kegagalan yang menyamar sebagai hasil yang
    sah. Aturannya sekarang eksplisit — jangan pernah memetakan galat ke nilai
    kosong yang juga punya arti sah.
    """
    url = hour_url(symbol, dt)
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=30)
            if r.status_code == 404:
                return [], "kosong"          # libur/akhir pekan -- normal
            if r.status_code in (403, 429) or r.headers.get("Cf-Mitigated"):
                return [], "ditolak"         # bot-protection
            r.raise_for_status()
            return parse_bi5(r.content, dt, divisor), "ok"
        except requests.RequestException:
            if attempt == retries - 1:
                return [], "error"
            time.sleep(1.5 * (attempt + 1))
    return [], "error"


def ticks_to_bars(ticks: pd.DataFrame, rule: str, symbol: str) -> pd.DataFrame:
    """Agregasi tick -> bar OHLC dengan SPREAD NYATA per bar.

    Harga bar memakai MID ((bid+ask)/2) supaya OHLC tidak bias ke salah satu sisi;
    biaya masuk terpisah lewat kolom `spread`, persis seperti data MT5. Mencampur
    keduanya (mis. OHLC dari ask) akan menghitung spread dua kali saat backtest.

    Kolom `spread` dinyatakan dalam POINT agar sebangun dengan `data/bars_m15.csv`
    dan langsung dipahami CostModel.
    """
    if ticks.empty:
        return pd.DataFrame()

    mid = (ticks["bid"] + ticks["ask"]) / 2.0
    spread_price = ticks["ask"] - ticks["bid"]

    g = mid.resample(rule)
    bars = pd.DataFrame({
        "open": g.first(),
        "high": g.max(),
        "low": g.min(),
        "close": g.last(),
    })
    bars["tick_volume"] = mid.resample(rule).count()
    # Spread rata-rata dan puncaknya per bar. Yang kedua penting: lonjakan spread
    # saat berita adalah biaya ekor yang justru paling menentukan, dan rata-rata
    # sendirian menyembunyikannya.
    bars["spread"] = (spread_price.resample(rule).mean() / point_size(symbol))
    bars["spread_max"] = (spread_price.resample(rule).max() / point_size(symbol))

    return bars.dropna(subset=["open", "high", "low", "close"])


def main() -> int:
    ap = argparse.ArgumentParser(description="Unduh tick Dukascopy -> bar M15/H4")
    ap.add_argument("--symbol", default="XAUUSD")
    ap.add_argument("--start", default=None, help="YYYY-MM-DD (default: 3 tahun lalu)")
    ap.add_argument("--end", default=None, help="YYYY-MM-DD (default: kemarin)")
    ap.add_argument("--workers", type=int, default=8,
                    help="unduhan paralel; jangan dinaikkan berlebihan")
    ap.add_argument("--out-prefix", default=None)
    args = ap.parse_args()

    symbol = args.symbol.upper()
    divisor = POINT_DIVISOR.get(symbol, DEFAULT_DIVISOR)
    if symbol not in POINT_DIVISOR:
        print(f"PERINGATAN: {symbol} tidak ada di POINT_DIVISOR, memakai "
              f"{DEFAULT_DIVISOR:.0f}. Periksa hasilnya — pembagi salah membuat "
              f"harga meleset kelipatan 10 tanpa error.")

    end = (datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
           if args.end else datetime.now(timezone.utc) - timedelta(days=1))
    start = (datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
             if args.start else end - timedelta(days=365 * 3))
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)
    end = end.replace(hour=23, minute=0, second=0, microsecond=0)

    if start >= end:
        print("GAGAL: --start harus sebelum --end")
        return 1

    hours = []
    cur = start
    while cur <= end:
        # Dukascopy tidak punya data Sabtu; Minggu hanya sebagian (pembukaan Asia).
        if cur.weekday() != 5:
            hours.append(cur)
        cur += timedelta(hours=1)

    print("=" * 78)
    print(f"UNDUH DUKASCOPY — {symbol}")
    print("=" * 78)
    print(f"Rentang   : {start:%Y-%m-%d} s.d. {end:%Y-%m-%d}")
    print(f"File jam  : {len(hours):,} (Sabtu dilewati)")
    print(f"Pembagi   : {divisor:,.0f}  (point = {point_size(symbol)})")
    print(f"Paralel   : {args.workers}")
    print("\nMengunduh ... (404 pada libur adalah normal)\n", flush=True)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (research; bot-trading)"})

    all_ticks: list[tuple] = []
    tally = {"ok": 0, "kosong": 0, "ditolak": 0, "error": 0}
    done = 0
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(fetch_hour, session, symbol, h, divisor): h
                   for h in hours}
        for fut in futures:
            ticks_h, status = fut.result()
            all_ticks.extend(ticks_h)
            tally[status] += 1
            done += 1

            # Berhenti lebih awal bila sumber jelas-jelas menolak akses otomatis.
            # Meneruskan ribuan permintaan ke server yang menolak bukan hanya
            # sia-sia, tapi juga tidak sopan.
            if tally["ditolak"] >= 20 and tally["ok"] == 0:
                for f in futures:
                    f.cancel()
                break

            if done % 500 == 0 or done == len(hours):
                el = time.time() - t0
                sisa = el / done * (len(hours) - done)
                print(f"  {done:,}/{len(hours):,} jam | {len(all_ticks):,} tick | "
                      f"{el/60:.1f} mnt terpakai, ~{sisa/60:.1f} mnt tersisa",
                      flush=True)

    print(f"\nRingkasan permintaan: ok={tally['ok']:,}  kosong={tally['kosong']:,}  "
          f"ditolak={tally['ditolak']:,}  error={tally['error']:,}")

    if tally["ditolak"] > 0 and tally["ok"] == 0:
        print("\n" + "!" * 78)
        print("GAGAL: Dukascopy menolak akses otomatis (Cloudflare bot-protection).")
        print("Responsnya berupa tantangan 'Just a moment...', bukan data.")
        print()
        print("Ini BUKAN kesalahan konfigurasi dan tidak bisa diperbaiki dengan")
        print("mengganti header, menurunkan paralelisme, atau menambah jeda —")
        print("semua itu adalah upaya melewati bot-detection, dan proyek ini tidak")
        print("menempuh jalan itu.")
        print()
        print("Alternatif yang tidak memerlukan pengelakan apa pun:")
        print("  - Stooq / Yahoo Finance / FRED  -> instrumen baru, data harian")
        print("  - HuggingFace                   -> sudah terbukti dipakai proyek ini")
        print("  - Model spread dari data broker -> lihat catatan di bawah")
        print()
        print("Untuk SPREAD NYATA, jalan yang lebih baik justru sudah ada di repo:")
        print("data/bars_m15.csv punya kolom spread sungguhan dari broker (2024+).")
        print("Kalibrasi hubungan spread<->volatilitas di sana, lalu terapkan ke")
        print("data eksternal — itu mengganti konstanta 0,26 dengan model yang")
        print("bersumber dari pengukuran, tanpa sumber data baru sama sekali.")
        print("!" * 78)
        return 2

    if tally["error"] == done and done > 0:
        print("\n" + "!" * 78)
        print("GAGAL: SETIAP permintaan berakhir dengan galat jaringan/TLS.")
        print("Diagnosis pada 2026-09-07: sertifikat datafeed.dukascopy.com tidak")
        print("cocok dengan hostname-nya, dan lewat HTTP host itu mengembalikan")
        print("tantangan Cloudflare. Host lain (Alpha Vantage, HuggingFace, CFTC)")
        print("tetap normal, jadi jaringannya sendiri tidak bermasalah.")
        print()
        print("Kesimpulan: sumber ini menolak akses otomatis. Lihat daftar")
        print("alternatif di docstring modul — jangan mencoba mengelak.")
        print("!" * 78)
        return 2

    if not all_ticks:
        print("\nGAGAL: tidak ada tick sama sekali. Periksa nama simbol dan rentang.")
        return 1

    print(f"\nTotal tick: {len(all_ticks):,}")
    print("Menyusun bar ...", flush=True)

    ticks = pd.DataFrame(all_ticks, columns=["datetime", "ask", "bid"])
    ticks["datetime"] = pd.to_datetime(ticks["datetime"], utc=True)
    ticks = ticks.set_index("datetime").sort_index()

    # Buang tick tak masuk akal: spread negatif mustahil dan menandakan data rusak.
    buruk = (ticks["ask"] < ticks["bid"]).sum()
    if buruk:
        print(f"  Membuang {buruk:,} tick dengan ask < bid (data rusak)")
        ticks = ticks[ticks["ask"] >= ticks["bid"]]

    prefix = args.out_prefix or f"bars_{symbol.lower()}_duka"
    DATA_DIR.mkdir(exist_ok=True)

    hasil = {}
    for rule, label in (("15min", "m15"), ("4h", "h4")):
        bars = ticks_to_bars(ticks, rule, symbol)
        path = DATA_DIR / f"{prefix}_{label}.csv"
        bars.to_csv(path)
        hasil[label] = (bars, path)
        print(f"  {label.upper():4} : {len(bars):,} bar -> {path} "
              f"({path.stat().st_size/1024/1024:.1f} MB)")

    # ── Laporan spread: inilah alasan utama memakai sumber ini ────────────────
    m15 = hasil["m15"][0]
    if not m15.empty:
        s = m15["spread"].dropna()
        smax = m15["spread_max"].dropna()
        pt = point_size(symbol)
        print("\n" + "=" * 78)
        print("SPREAD NYATA (satuan point, dan padanannya dalam harga)")
        print("=" * 78)
        for q in (50, 75, 90, 95, 99):
            v = np.percentile(s, q)
            print(f"  p{q:<3} rata-rata per bar : {v:9.2f} point = {v*pt:.5f}")
        v100 = float(smax.max())
        print(f"  puncak tertinggi        : {v100:9.2f} point = {v100*pt:.5f}")
        print(f"  rasio p99 / median      : {np.percentile(s,99)/np.percentile(s,50):.1f}x")
        print("\n  Rasio itu yang tidak terlihat pada spread konstan. Backtest yang")
        print("  memakai satu angka tetap memperlakukan bar bergejolak sama murahnya")
        print("  dengan bar tenang — padahal justru di bar bergejolak sistem tren masuk.")

    print("\n" + "=" * 78)
    print("LANGKAH BERIKUTNYA — disiplin yang menentukan nilai data ini")
    print("=" * 78)
    print("  Dataset ini BELUM TERSENTUH. Nilainya habis begitu dipakai mencari-cari.")
    print("  Sebelum menjalankan backtest apa pun di atasnya:")
    print("    1. Tulis hipotesis dan ambang kelulusan di BUKU_PUTIH.md LEBIH DULU")
    print("    2. Baru jalankan, sekali")
    print("    3. Catat hasilnya apa adanya di reports/trial_log.csv")
    print("  Tanpa itu, ia hanya menaikkan E[maxSR] tanpa memberi bukti apa pun.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
