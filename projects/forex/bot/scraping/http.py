"""Pengambil HTTP dengan retry, backoff, dan galat yang TIDAK pernah disamarkan.

Aturan yang dipegang modul ini, langsung dari pelajaran v0.19 (Dukascopy):

    **Jangan pernah memetakan galat ke nilai kosong yang juga punya arti sah.**

`fetch_hour()` di `fetch_dukascopy.py` mengembalikan `[]` baik saat "jam ini
memang tidak ada tick" maupun saat "SSL gagal" — 48 kegagalan terbaca sebagai
"0 tick" tanpa satu pun pesan. Di sini setiap kegagalan melempar `HttpError`.
Pemanggil boleh menangkapnya dan memutuskan apa artinya; yang dilarang adalah
membiarkan kegagalan menyamar sebagai data kosong.

Header browser dipakai karena endpoint Investing.com menolak `python-urllib`
dengan 403 — diverifikasi: permintaan yang sama persis, hanya `User-Agent`
berbeda, menghasilkan 403 vs 200. Ini bukan menembus bot-protection (tidak ada
tantangan yang dipecahkan, tidak ada sesi yang dipalsukan); endpointnya publik
dan hanya menyaring User-Agent bawaan.
"""

from __future__ import annotations

import gzip
import json
import random
import time
import urllib.error
import urllib.request
import zlib
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

BASE_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
}


class HttpError(RuntimeError):
    """Permintaan gagal setelah semua percobaan ulang habis.

    Sengaja sebuah exception, bukan nilai balik. Lihat docstring modul.
    """

    def __init__(self, url: str, sebab: str, status: int | None = None) -> None:
        self.url = url
        self.sebab = sebab
        self.status = status
        super().__init__(f"{sebab} — {url}")


def _decode(resp: Any, raw: bytes) -> str:
    enc = (resp.headers.get("Content-Encoding") or "").lower()
    if enc == "gzip":
        raw = gzip.decompress(raw)
    elif enc == "deflate":
        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    return raw.decode("utf-8", errors="replace")


def fetch_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    retries: int = 4,
    backoff: float = 3.0,
) -> str:
    """Ambil URL sebagai teks. Melempar `HttpError` bila gagal.

    429 dan 5xx diulang dengan backoff eksponensial + jitter; 4xx selain 429
    TIDAK diulang — 403/404 tidak akan berubah dengan menunggu, dan mengulangnya
    hanya membuat kita terlihat seperti bot yang lebih agresif.
    """
    h = dict(BASE_HEADERS)
    if headers:
        h.update(headers)

    galat_terakhir = "tidak diketahui"
    status_terakhir: int | None = None

    for percobaan in range(retries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return _decode(resp, resp.read())
        except urllib.error.HTTPError as e:
            status_terakhir = e.code
            galat_terakhir = f"HTTP {e.code}"
            # 4xx selain 429 permanen — berhenti sekarang, jangan buang waktu.
            if e.code != 429 and 400 <= e.code < 500:
                raise HttpError(url, galat_terakhir, e.code) from e
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            galat_terakhir = f"{type(e).__name__}: {e}"

        if percobaan < retries - 1:
            tunggu = backoff * (2**percobaan) + random.uniform(0, 1.0)
            time.sleep(tunggu)

    raise HttpError(url, f"{galat_terakhir} setelah {retries} percobaan",
                    status_terakhir)


def fetch_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    retries: int = 4,
    backoff: float = 3.0,
) -> Any:
    """Seperti `fetch_text` tetapi mengurai JSON.

    Badan yang tidak bisa diurai juga `HttpError` — respons 200 berisi halaman
    HTML "akses ditolak" adalah kegagalan, bukan data kosong.
    """
    teks = fetch_text(url, headers=headers, timeout=timeout,
                      retries=retries, backoff=backoff)
    try:
        return json.loads(teks)
    except json.JSONDecodeError as e:
        raise HttpError(url, f"balasan bukan JSON ({teks[:80]!r})") from e
