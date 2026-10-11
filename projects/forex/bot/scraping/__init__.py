"""Klien HTTP bersama untuk pengambilan data Investing.com.

Modul ini SENGAJA terpisah dari `bot/news/`. Aturan arsitektur #2 menuntut
`news/`, `quant/`, dan `synthesis.py` jadi fungsi murni — mereka membaca CSV,
tidak pernah menyentuh jaringan. Menaruh `urllib` di dalam `news/` akan
membuat modul yang sama berperilaku berbeda tergantung koneksi, dan itu
menghapus jaminan "kode identik di backtest, demo, dan live".

Jadi pembagiannya: `bot/scraping/` menulis CSV, `bot/news/` membacanya.
"""

from bot.scraping.http import HttpError, fetch_json, fetch_text

__all__ = ["HttpError", "fetch_json", "fetch_text"]
