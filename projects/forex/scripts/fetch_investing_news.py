"""Pengambil artikel analisis Investing.com — INKREMENTAL, berhenti sendiri.

Diadaptasi dari `bahan_scraping/investing_news_analysis_scraper.html`. Arsip
awalnya (`bahan_scraping/investing_analysis_xauusd.csv`, 9.973 artikel
2015-12 s.d. 2026-09) dipindahkan ke `data/news_analysis.csv` oleh skrip ini
pada jalan pertama. Setelah itu ia HANYA mengambil yang baru.

Bedanya dengan versi HTML:

1. **Berhenti otomatis.** Versi HTML menyapu 1.000 halaman dari awal tiap kali.
   Di sini pengambilan berhenti begitu satu halaman penuh berisi `article_id`
   yang semuanya sudah ada — itu tanda kita sudah menyusul arsip. Halaman
   pertama sering memuat artikel lama yang di-repost, jadi kriterianya
   "seluruh halaman sudah dikenal", bukan "ada satu yang dikenal".
2. **Berjalan tanpa browser.** `buildId` diambil dari HTML halaman, bukan dari
   `window.__NEXT_DATA__`. Nilainya berubah tiap Investing.com deploy, jadi
   TIDAK boleh ditulis mati di kode.
3. **`body` tidak diambil.** Versi HTML punya opsi `includeBody`. Di sini
   sengaja hanya `summary` (300 karakter): badan artikel adalah karya
   berhak cipta penerbit, dan proyek ini butuh metadata + ringkasan, bukan
   salinan lengkapnya.

⚠️ BATASAN — ini BUKAN sumber sinyal, dan tidak boleh menjadi sumber sinyal
tanpa uji tersendiri:
- `published_at` adalah waktu terbit artikel. Analisis yang MEMBAHAS suatu
  peristiwa terbit SETELAH peristiwanya. Memakai artikel bertanggal t untuk
  keputusan pada bar t adalah look-ahead (aturan #5), kecuali dibuktikan
  bahwa artikelnya benar-benar tersedia sebelum bar itu tutup.
- Isinya opini penulis, bukan data terukur. `keywords` dan `title` boleh
  dihitung frekuensinya; menerjemahkan opini jadi arah posisi menuntut
  pra-registrasi hipotesis sendiri, dengan ambang dikunci di muka.

⚠️ Menjalankan ini TIDAK menambah trial — mengambil data bukan menguji
hipotesis.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_investing_news.py
    .venv\\Scripts\\python.exe scripts\\fetch_investing_news.py --max-pages 5
    .venv\\Scripts\\python.exe scripts\\fetch_investing_news.py --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.scraping.http import HttpError, fetch_json, fetch_text  # noqa: E402

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OUT = ROOT / "data" / "news_analysis.csv"
SEED = ROOT / "bahan_scraping" / "investing_analysis_xauusd.csv"

FIELDS = [
    "article_id", "title", "url", "provider", "writer_id",
    "published_at", "updated_at", "date",
    "article_type", "news_type", "editors_pick", "featured",
    "instrument_ids", "category_ids", "country_ids", "economic_event_ids",
    "comments_count", "keywords", "summary",
]

HEADERS = {
    "Referer": "https://www.investing.com/",
    "Accept": "application/json, text/plain, */*",
}


def ambil_build_id(path_opini: str) -> str:
    """`buildId` Next.js berubah tiap deploy — wajib dibaca, bukan ditebak."""
    html = fetch_text(f"https://www.investing.com/{path_opini}",
                      headers={"Accept": "text/html,application/xhtml+xml"})
    m = re.search(r'"buildId":"([^"]+)"', html)
    if not m:
        raise HttpError(path_opini,
                        "buildId tidak ditemukan di HTML — struktur halaman "
                        "kemungkinan berubah")
    return m.group(1)


def ratakan(a: dict) -> dict:
    return {
        "article_id": a.get("id"),
        "title": (a.get("title") or "").replace(",", "，"),
        "url": "https://www.investing.com" + (a.get("link") or ""),
        "provider": (a.get("provider") or a.get("source_name") or "")
                    .replace(",", "，"),
        "writer_id": a.get("writerId") or a.get("created_by"),
        "published_at": a.get("published_at") or a.get("date"),
        "updated_at": a.get("updated_at"),
        "date": a.get("date"),
        "article_type": a.get("article_type"),
        "news_type": a.get("news_type") or a.get("newsType"),
        "editors_pick": a.get("editors_pick"),
        "featured": a.get("featured"),
        "instrument_ids": "|".join(
            str(i.get("id")) for i in (a.get("instruments") or [])),
        "category_ids": "|".join(str(x) for x in (a.get("category_ids") or [])),
        "country_ids": "|".join(str(x) for x in (a.get("country_ids") or [])),
        "economic_event_ids": "|".join(
            str(x) for x in (a.get("economic_event_ids") or [])),
        "comments_count": a.get("commentsCount"),
        "keywords": (a.get("keywords") or "").replace(",", "；"),
        # Hanya ringkasan, bukan badan artikel — lihat catatan hak cipta di
        # docstring modul.
        "summary": re.sub(r"[\r\n,]", " ",
                          (a.get("summary") or a.get("body") or "")[:300]),
    }


def baca_yang_ada() -> pd.DataFrame | None:
    """None = belum pernah diambil. DataFrame kosong = sudah, nol baris."""
    if OUT.exists():
        return pd.read_csv(OUT, low_memory=False)
    if SEED.exists():
        print(f"CATATAN: {OUT.name} belum ada — memakai arsip "
              f"{SEED.name} sebagai dasar.")
        return pd.read_csv(SEED, low_memory=False)
    return None


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--path", default="currencies/xau-usd-opinion",
                   help="jalur halaman opini di investing.com")
    p.add_argument("--max-pages", type=int, default=20,
                   help="batas atas halaman; pengambilan biasanya berhenti "
                        "jauh sebelum ini karena sudah menyusul arsip")
    p.add_argument("--delay", type=float, default=0.8)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    lama = baca_yang_ada()
    if lama is None:
        print("CATATAN: tidak ada arsip sama sekali — mengambil dari halaman 1.")
        dikenal: set[str] = set()
    else:
        dikenal = set(lama["article_id"].astype(str))
        print(f"Arsip     : {len(lama):,} artikel, "
              f"terbaru {lama['published_at'].max()}")

    try:
        build_id = ambil_build_id(args.path)
    except HttpError as e:
        print(f"GAGAL: {e}")
        return 1
    print(f"buildId   : {build_id}")
    slug = args.path.rsplit("/", 1)[-1]
    print()

    baru: list[dict] = []
    halaman_bersih = 0  # berapa halaman berturut-turut yang seluruhnya dikenal

    for hal in range(1, args.max_pages + 1):
        akhiran = "" if hal == 1 else f"/{hal}"
        url = (f"https://www.investing.com/_next/data/{build_id}/"
               f"{args.path}{akhiran}.json"
               f"?currency[0]={slug}&currency[1]={hal}")
        try:
            data = fetch_json(url, headers=HEADERS)
        except HttpError as e:
            if e.status == 404:
                print(f"  halaman {hal}: 404 — tidak ada halaman lagi.")
                break
            # Kegagalan lain adalah KEGAGALAN, bukan "selesai".
            print(f"GAGAL di halaman {hal}: {e}")
            if baru:
                print(f"  ({len(baru):,} artikel terambil sebelum gagal; "
                      f"TIDAK ditulis)")
            return 1

        artikel = (data.get("pageProps", {}).get("state", {})
                   .get("analysisStore", {}).get("_analysis") or [])
        if not artikel:
            print(f"  halaman {hal}: kosong — berhenti.")
            break

        ids = [str(a.get("id")) for a in artikel]
        belum = [a for a in artikel if str(a.get("id")) not in dikenal]
        baru.extend(ratakan(a) for a in belum)
        dikenal.update(ids)

        print(f"  halaman {hal:>3}: {len(artikel):>3} artikel, "
              f"{len(belum):>3} baru (total baru {len(baru)})")

        # Berhenti setelah SATU halaman penuh yang seluruhnya sudah dikenal.
        # Kriterianya "seluruh halaman", bukan "ada satu yang dikenal":
        # artikel lama kerap muncul lagi di halaman awal karena di-repost atau
        # dinaikkan editor, dan berhenti pada kecocokan pertama akan
        # melewatkan artikel baru di bawahnya.
        if not belum:
            halaman_bersih += 1
            if halaman_bersih >= 1:
                print("  seluruh halaman sudah dikenal — sudah menyusul arsip.")
                break
        else:
            halaman_bersih = 0

        time.sleep(args.delay)

    if baru:
        df_baru = pd.DataFrame(baru)[FIELDS]
        print(f"\nArtikel baru : {len(df_baru):,}")
        for _, r in df_baru.head(5).iterrows():
            print(f"  {str(r['published_at'])[:16]}  {str(r['title'])[:64]}")
        gabung = (df_baru if lama is None
                  else pd.concat([lama, df_baru], ignore_index=True))
    else:
        print("\nTidak ada artikel baru.")
        print("  (Hasil SAH — kegagalan jaringan keluar lebih awal, kode 1.)")
        # "Nol artikel baru" TIDAK berarti tidak ada yang perlu ditulis: pada
        # jalan pertama arsip masih ada di `bahan_scraping/` dan belum pernah
        # disalin ke `data/`. Menyamakan "nihil hasil pengambilan" dengan
        # "nihil pekerjaan" akan membuat file tujuan tidak pernah terbentuk
        # sampai kebetulan ada artikel baru saat skrip dijalankan.
        if lama is None or OUT.exists():
            return 0
        print(f"  Menyalin arsip {SEED.name} -> {OUT.name} (jalan pertama).")
        gabung = lama

    # Dedup di SINI, bukan hanya di cabang "ada artikel baru": arsip sumbernya
    # sendiri memuat 14 `article_id` ganda (artikel yang di-repost dengan
    # metadata sedikit berbeda). Dedup yang hanya berjalan saat ada artikel
    # baru akan membiarkan file tujuan lahir dengan duplikat itu.
    n_pra = len(gabung)
    gabung = (gabung.drop_duplicates(subset=["article_id"], keep="last")
              .sort_values("published_at", ascending=False)
              .reset_index(drop=True))
    if n_pra != len(gabung):
        print(f"  duplikat article_id dibuang: {n_pra - len(gabung):,}")

    if args.dry_run:
        print("\n--dry-run: file TIDAK ditulis.")
        return 0

    OUT.parent.mkdir(exist_ok=True)
    gabung[FIELDS].to_csv(OUT, index=False, encoding="utf-8")
    print(f"\nTersimpan : {OUT}  "
          f"({OUT.stat().st_size / 1024 / 1024:.1f} MB, {len(gabung):,} baris)")
    print(f"Rentang   : {gabung['published_at'].min()} s.d. "
          f"{gabung['published_at'].max()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
