"""Skor sentimen berita (Komponen D) — LLM di LUAR jalur keputusan.

Baca `data/news_analysis.csv` (hasil scraping) → minta LLM menilai sentimen tiap
artikel untuk harga EMAS (XAUUSD) pada rentang -1..+1 → tulis inkremental ke
`data/news_sentiment.csv`. Jalur keputusan (`build_fundamental_view`) HANYA
membaca file itu, jadi tetap fungsi murni & deterministik (aturan #2), backtest
reproducible, dan bila AI/URL mati keputusan memakai skor TERAKHIR (STALE) —
Fundamental tidak abstain (keputusan pemilik 2026-09-17).

INKREMENTAL: hanya artikel yang belum punya skor (article_id baru) yang dinilai,
paling baru dulu. Bila LLM offline/401, skrip berhenti bersih tanpa mengarang
skor — file lama dipertahankan.

TIDAK menambah trial (membangun data, bukan menguji konfigurasi — sama seperti
skrip fetch_*). Wiring sentimen ke keputusan itulah yang dipra-registrasi di
BUKU_PUTIH sebagai komponen baru.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\score_news_sentiment.py            # 150 terbaru
    .venv\\Scripts\\python.exe scripts\\score_news_sentiment.py --limit 500
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from bot.ai_advisor import _call_ai_api_for_commentary  # noqa: E402
from bot import ai_config  # noqa: E402

NEWS_IN = ROOT / "data" / "news_analysis.csv"
SENTIMENT_OUT = ROOT / "data" / "news_sentiment.csv"
OUT_COLS = ["article_id", "published_at", "sentiment", "title"]

_SYSTEM = (
    "You are a precise financial news sentiment rater for GOLD (XAUUSD). "
    "Given a headline (and summary), reply with ONE number only in [-1, 1]: "
    "-1 = strongly bearish for gold, 0 = neutral, +1 = strongly bullish for gold. "
    "No words, just the number."
)
_NUM_RE = re.compile(r"[-+]?\d*\.?\d+")


def _parse_score(text: str) -> float | None:
    """Ambil angka pertama di [-1,1] dari balasan LLM. None bila tak ada."""
    if not text:
        return None
    m = _NUM_RE.search(text.strip())
    if not m:
        return None
    try:
        v = float(m.group(0))
    except ValueError:
        return None
    if v != v or v < -1.0 or v > 1.0:  # NaN atau di luar rentang
        return None
    return v


def _load_existing_ids() -> set[str]:
    if not SENTIMENT_OUT.exists():
        return set()
    try:
        df = pd.read_csv(SENTIMENT_OUT)
        return set(df.get("article_id", pd.Series(dtype=str)).astype(str))
    except Exception:
        return set()


def main() -> int:
    ap = argparse.ArgumentParser(description="Skor sentimen berita via LLM (pra-hitung)")
    ap.add_argument("--limit", type=int, default=150,
                    help="maksimum artikel BARU yang dinilai per jalan (terbaru dulu)")
    args = ap.parse_args()

    if not NEWS_IN.exists():
        print(f"[GAGAL] {NEWS_IN} tidak ada — jalankan scripts/fetch_investing_news.py dulu")
        return 1

    src = pd.read_csv(NEWS_IN)
    if "published_at" not in src.columns:
        print("[GAGAL] news_analysis.csv tak punya kolom published_at")
        return 1
    src["published_at"] = pd.to_datetime(src["published_at"], utc=True, errors="coerce")
    src = src.dropna(subset=["published_at"]).sort_values("published_at", ascending=False)

    done = _load_existing_ids()
    todo = src[~src["article_id"].astype(str).isin(done)].head(args.limit)
    if todo.empty:
        print(f"Tidak ada artikel baru untuk dinilai (sudah {len(done)} skor). Selesai.")
        return 0

    cfg = ai_config.resolve_all()
    print(f"Endpoint AI : {cfg['chat_completions_url']}  model={cfg['model']}")
    print(f"Akan menilai {len(todo)} artikel baru (dari {len(src)} total, {len(done)} sudah).")

    rows: list[dict] = []
    n_ok = n_fail = 0
    for r in todo.itertuples(index=False):
        title = str(getattr(r, "title", "") or "")
        summary = str(getattr(r, "summary", "") or "")
        prompt = f"Headline: {title}\nSummary: {summary}\n\nSentiment for gold (-1..+1):"
        ok, text, _src = _call_ai_api_for_commentary(prompt, _SYSTEM, timeout_sec=20)
        if not ok:
            n_fail += 1
            # Endpoint mati/401 → berhenti bersih; jangan mengarang skor.
            if n_fail <= 1:
                print(f"[AI GAGAL] {text or _src} — berhenti; file lama dipertahankan.")
            break
        score = _parse_score(text)
        if score is None:
            n_fail += 1
            continue
        rows.append({
            "article_id": str(getattr(r, "article_id", "")),
            "published_at": r.published_at.isoformat(),
            "sentiment": round(score, 4),
            "title": title[:200],
        })
        n_ok += 1

    if not rows:
        print(f"Tidak ada skor baru ditulis (ok={n_ok}, gagal={n_fail}).")
        return 0 if n_ok == 0 and n_fail == 0 else 1

    write_header = not SENTIMENT_OUT.exists()
    SENTIMENT_OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(SENTIMENT_OUT, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUT_COLS)
        if write_header:
            w.writeheader()
        for row in rows:
            w.writerow(row)

    print(f"[OK] +{len(rows)} skor ditulis ke {SENTIMENT_OUT} (gagal parse={n_fail}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
