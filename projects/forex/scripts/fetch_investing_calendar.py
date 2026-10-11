"""Pengambil kalender ekonomi Investing.com — INKREMENTAL, hanya data terbaru.

Arsip lokal (`economic calender/*.csv` → `data/calendar_investing.csv`) sudah
memuat 1970–2026. Skrip ini TIDAK mengulang itu. Ia membaca `released_at`
terakhir di file yang ada dan hanya meminta sejak titik itu.

Diadaptasi dari `bahan_scraping/investing_economic_calendar_scraper.html`
(scraper konsol browser). Endpoint dan bentuk barisnya sama persis; yang
berbeda tiga hal:

1. **Berjalan tanpa browser.** Endpoint `endpoints.investing.com` publik dan
   tidak menuntut login — diverifikasi: permintaan tanpa cookie apa pun
   mengembalikan 200 berisi data. Versi HTML menuntut tab yang sudah login
   karena dijalankan dari konsol halaman itu, bukan karena datanya terkunci.
2. **Inkremental, bukan rentang penuh.** Versi HTML meminta tanggal awal/akhir
   dari pengguna. Di sini awalnya DITURUNKAN dari data yang sudah ada.
3. **Langsung ke skema internal.** Versi HTML menulis 20 kolom mentah; di sini
   dipetakan ke 8 kolom `CALENDAR_COLUMNS` yang sama dengan
   `convert_investing_calendar.py`, supaya `load_calendar()` tidak perlu tahu
   baris mana datang dari arsip dan mana dari pengambilan harian.

⚠️ BATASAN — SAMA PERSIS dengan arsipnya, dan wajib disebut tiap dipakai:
`occurrence_time` adalah waktu rilis TERJADWAL, bukan aktual. `actual` yang
diambil beberapa hari setelah rilis bisa jadi angka REVISI, bukan cetakan
pertama. Karena itu jendela ambil default mundur `--lookback-days` (bawaan 7)
dari titik terakhir: bukan untuk menangkap data yang terlewat saja, tapi juga
supaya baris yang nilainya baru terisi belakangan ikut diperbarui.

⚠️ Menjalankan ini TIDAK menambah trial — mengambil data bukan menguji
hipotesis. Yang menambah trial adalah memakai datanya untuk mencari sinyal.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_investing_calendar.py
    .venv\\Scripts\\python.exe scripts\\fetch_investing_calendar.py --days 30
    .venv\\Scripts\\python.exe scripts\\fetch_investing_calendar.py --dry-run
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.scraping.http import HttpError, fetch_json  # noqa: E402

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_URL = (
    "https://endpoints.investing.com/pd-instruments/v1/calendars/economic"
    "/events/occurrences"
)
OUT = ROOT / "data" / "calendar_investing.csv"

# Kolom internal — identik dengan convert_investing_calendar.py. Kalau kedua
# skrip berbeda, file gabungannya rusak diam-diam saat digabung.
KOLOM = ["released_at", "event_id", "event_name", "currency", "impact",
         "actual", "forecast", "previous"]

IMPACT_MAP = {"high": "high", "medium": "moderate", "low": "low"}

# Negara yang sama dengan widget kalender di dashboard, supaya apa yang
# ditampilkan dan apa yang disimpan berasal dari semesta yang sama.
COUNTRY_IDS_DEFAULT = "25,32,6,37,72,22,17,39,14,10,35,43,56,36,110,11,26,12,4,5"

HEADERS = {
    "Referer": "https://www.investing.com/",
    "Origin": "https://www.investing.com",
    "Accept": "application/json, text/plain, */*",
}


def baca_yang_ada() -> pd.DataFrame | None:
    """Kembalikan isi file, atau None bila file belum ada.

    None dan DataFrame kosong punya arti BERBEDA: "belum pernah diambil"
    vs "sudah diambil, nol baris". Memetakan keduanya ke nilai yang sama
    adalah pola bug yang sudah menghukum proyek ini (v0.19).
    """
    if not OUT.exists():
        return None
    df = pd.read_csv(OUT, encoding="latin-1", low_memory=False)
    df["released_at"] = pd.to_datetime(df["released_at"], errors="coerce",
                                       utc=True)
    return df


def titik_mulai(lama: pd.DataFrame | None, lookback_days: int,
                default_days: int) -> datetime:
    sekarang = datetime.now(timezone.utc)
    if lama is None or lama.empty or lama["released_at"].isna().all():
        return sekarang - timedelta(days=default_days)
    # Gunakan peristiwa masa lalu/sekarang sebagai jangkar lookback,
    # bukan jadwal masa depan yang sudah terlanjur tersimpan di arsip.
    past = lama[lama["released_at"] <= sekarang]
    if past.empty or past["released_at"].isna().all():
        terakhir = sekarang
    else:
        terakhir = past["released_at"].max().to_pydatetime()
    return min(sekarang, terakhir) - timedelta(days=lookback_days)


def ambil_halaman(cursor: str | None, mulai: str, akhir: str,
                  country_ids: str, limit: int) -> dict:
    params = [
        "domain_id=1",
        f"limit={limit}",
        f"start_date={mulai}",
        f"end_date={akhir}",
        f"country_ids={country_ids}",
    ]
    if cursor:
        params.append(f"cursor={cursor}")
    return fetch_json(f"{BASE_URL}?{'&'.join(params)}", headers=HEADERS)


def ratakan(occ: dict, cache: dict) -> dict:
    """Satu occurrence + metadata event-nya -> satu baris skema internal.

    `event_id` diambil apa adanya dari sumber — inilah alasan sumber ini
    dipilih di atas Forex Factory. `add_surprise_z()` mengelompokkan per
    event_id, dan hash-dari-nama pecah diam-diam saat ejaan berubah.
    """
    e = cache.get(occ.get("event_id"), {})
    return {
        "released_at": occ.get("occurrence_time"),
        "event_id": occ.get("event_id"),
        "event_name": (e.get("event_translated") or e.get("short_name") or ""),
        "currency": (e.get("currency") or "").strip().upper(),
        "impact": IMPACT_MAP.get(str(e.get("importance", "")).lower()),
        "actual": occ.get("actual"),
        "forecast": occ.get("forecast"),
        "previous": occ.get("previous"),
    }


def bersihkan(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["released_at"] = pd.to_datetime(df["released_at"], utc=True,
                                       errors="coerce", format="ISO8601")
    for c in ("actual", "forecast", "previous"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["event_name"] = (
        df["event_name"].astype(str).str.strip()
        .str.replace("’", "'", regex=False)
        .str.replace("‘", "'", regex=False)
        .str.replace("“", '"', regex=False)
        .str.replace("”", '"', regex=False)
        .str.replace("–", "-", regex=False)
        .str.replace("—", "-", regex=False)
    )
    return df[df["released_at"].notna() & df["impact"].notna()]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--days", type=int, default=30,
                   help="rentang mundur bila file belum ada sama sekali")
    p.add_argument("--lookback-days", type=int, default=7,
                   help="tumpang tindih ke belakang dari baris terakhir, "
                        "supaya nilai yang terisi belakangan ikut diperbarui")
    p.add_argument("--forward-days", type=int, default=14,
                   help="ambil juga event terjadwal ke depan (forecast saja)")
    p.add_argument("--country-ids", default=COUNTRY_IDS_DEFAULT)
    p.add_argument("--delay", type=float, default=0.5,
                   help="jeda antar halaman, detik")
    p.add_argument("--dry-run", action="store_true",
                   help="ambil dan laporkan, JANGAN tulis file")
    args = p.parse_args()

    lama = baca_yang_ada()
    if lama is None:
        print(f"CATATAN: {OUT.name} belum ada — mengambil {args.days} hari "
              f"terakhir sebagai awal.")
        print("  Untuk arsip penuh 1970-2026 jalankan "
              "convert_investing_calendar.py lebih dulu.")
    else:
        print(f"Arsip ada : {len(lama):,} baris, "
              f"terakhir {lama['released_at'].max()}")

    mulai_dt = titik_mulai(lama, args.lookback_days, args.days)
    akhir_dt = datetime.now(timezone.utc) + timedelta(days=args.forward_days)
    if mulai_dt >= akhir_dt:
        akhir_dt = mulai_dt + timedelta(days=max(1, args.forward_days))
    mulai = mulai_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    akhir = akhir_dt.strftime("%Y-%m-%dT%H:%M:%S.999Z")
    print(f"Jendela   : {mulai[:10]} s.d. {akhir[:10]}")
    print()

    baris: list[dict] = []
    cache: dict = {}
    cursor: str | None = None
    halaman = 0

    while True:
        try:
            data = ambil_halaman(cursor, mulai, akhir, args.country_ids, 200)
        except HttpError as e:
            # Gagal setelah semua retry. Dilaporkan sebagai KEGAGALAN dan
            # keluar dengan kode != 0 — bukan "selesai dengan 0 baris".
            print(f"GAGAL: {e}")
            if baris:
                print(f"  ({len(baris):,} baris sudah terambil sebelum gagal; "
                      f"TIDAK ditulis — file parsial lebih berbahaya daripada "
                      f"tidak ada file)")
            return 1

        for e in data.get("events", []):
            cache[e["event_id"]] = e

        occs = data.get("occurrences", [])
        cursor = data.get("next_page_cursor")
        halaman += 1
        baris.extend(ratakan(o, cache) for o in occs)
        print(f"  halaman {halaman:>3}: {len(occs):>4} occurrence "
              f"(total {len(baris):,})")

        if not cursor:
            break
        if not occs:
            break
        time.sleep(args.delay)

    if not baris:
        print("\nTidak ada occurrence pada jendela ini.")
        print("  (Ini hasil yang SAH — bukan galat. Kegagalan jaringan sudah "
              "keluar lebih awal dengan kode 1.)")
        return 0

    baru = bersihkan(pd.DataFrame(baris))
    print(f"\nTerambil  : {len(baru):,} baris valid dari {len(baris):,}")

    if lama is not None and not lama.empty:
        n_lama = len(lama)
        # `keep="last"` — baris BARU menang atas baris lama pada kunci yang
        # sama. Itu justru tujuannya: nilai `actual` yang saat rilis masih
        # kosong akan terisi pada pengambilan berikutnya.
        #
        # TAPI arah itu harus SATU arah. Bila balasan API suatu saat memuat
        # `actual: null` untuk baris yang arsipnya sudah punya angka, aturan
        # "yang baru menang" akan MENGHAPUS data — dan penghapusannya diam,
        # persis bentuk bug yang berulang di proyek ini. Jadi nilai kosong di
        # baris baru diisi lebih dulu dari baris lama; hanya nilai yang
        # benar-benar ada yang boleh menimpa.
        idx = ["event_id", "released_at"]
        ref = lama.drop_duplicates(subset=idx, keep="last").set_index(idx)
        b = baru.set_index(idx)
        n_diselamatkan = 0
        for kolom in ("actual", "forecast", "previous"):
            sejajar = ref[kolom].reindex(b.index)
            perlu = b[kolom].isna() & sejajar.notna()
            n_diselamatkan += int(perlu.sum())
            b.loc[perlu, kolom] = sejajar[perlu]
        baru = b.reset_index()
        if n_diselamatkan:
            print(f"  nilai lama dipertahankan: {n_diselamatkan:,} "
                  f"(balasan API kosong, arsip berisi)")

        gabung = pd.concat([lama, baru], ignore_index=True)
        gabung = gabung.drop_duplicates(subset=idx, keep="last")
        n_tambah = len(gabung) - n_lama
        n_perbarui = len(baru) - n_tambah
        print(f"  baris baru      : {n_tambah:,}")
        print(f"  baris diperbarui: {n_perbarui:,}")
    else:
        gabung = baru
        print(f"  baris baru      : {len(baru):,}")

    gabung = (gabung.sort_values("released_at")
              .reset_index(drop=True))

    if args.dry_run:
        print("\n--dry-run: file TIDAK ditulis.")
        return 0

    keluar = gabung.copy()
    keluar["released_at"] = keluar["released_at"].dt.strftime(
        "%Y-%m-%d %H:%M:%S")
    OUT.parent.mkdir(exist_ok=True)
    keluar[KOLOM].to_csv(OUT, index=False, encoding="latin-1",
                         errors="replace")

    print(f"\nTersimpan : {OUT}  ({OUT.stat().st_size / 1024 / 1024:.1f} MB, "
          f"{len(keluar):,} baris)")
    print(f"Rentang   : {keluar['released_at'].iloc[0]} s.d. "
          f"{keluar['released_at'].iloc[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
