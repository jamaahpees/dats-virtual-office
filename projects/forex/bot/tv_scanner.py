"""Market Scanner TradingView (deepentropy/tvscreener) untuk dashboard.

Mengambil snapshot lintas kelas aset -- logam (XAUUSD via futures spot),
kripto (BTC dari Crypto/Perpetual), dan forex mayor -- lalu menyimpan ke
cache JSON dengan TTL tertentu. Dashboard MEMBACA cache (garansi tidak pernah
memperlambat GET /); fetch hidup dilakukan sekali per TTL oleh skrip CLI
(`scripts/scan_tv.py`) atau saat `force=True`.

Aturan proyek: modul ini TIDAK menyentuh MT5 / order apa pun -- murni data
market untuk konteks dashboard. Galat, tidak sinkron, atau TTL belum lewat
selalu kembali ke cache tanpa melempar.

Contoh CLI (refresh paksa):
    .venv\\Scripts\\python.exe -X utf8 scripts\\scan_tv.py --force
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CACHE_PATH = ROOT / "logs" / "tv_scanner.json"
TTL_SECONDS = 300  # 5 menit; refresh lewat CLI / force

# Instrumen yang dipindai: tuple (kode internal, label, kelas, kueri screener)
INSTRUMEN: list[dict[str, str]] = [
    {"kode": "XAUUSD",  "label": "XAU/USD (Gram Emas Spot)", "jenis": "Metal",
     "screener": "futures", "kueri": "XAUUSD"},
    {"kode": "BTCUSD",  "label": "BTC/USDT (Binance Perp.)",  "jenis": "Crypto",
     "screener": "crypto", "kueri": "BTC"},
    {"kode": "EURUSD",  "label": "EUR/USD",                  "jenis": "Forex",
     "screener": "forex", "kueri": "EURUSD"},
    {"kode": "GBPUSD",  "label": "GBP/USD",                  "jenis": "Forex",
     "screener": "forex", "kueri": "GBPUSD"},
    {"kode": "USDJPY",  "label": "USD/JPY",                  "jenis": "Forex",
     "screener": "forex", "kueri": "USDJPY"},
    {"kode": "AUDUSD",  "label": "AUD/USD",                  "jenis": "Forex",
     "screener": "forex", "kueri": "AUDUSD"},
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def read_cache() -> dict[str, Any]:
    """Baca cache tanpa impor tvscreener -- aman untuk request dashboard."""
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"scan_at": None, "source": "tvscreener", "instruments": [], "error": None}


def _field(flist: list, key: str):
    for f in flist:
        if f.value[1] == key:
            return f
    return None


def _num(v: Any) -> float | None:
    try:
        f = float(v)
        return f if f == f else None  # NaN -> None
    except (TypeError, ValueError):
        return None


def _one_snapshot(screener_key: str, query: str, want: tuple) -> dict[str, Any]:
    """Ambil satu baris instrumen terbaik dari screener tvscreener.

    `want` = (field_ket:str untuk change, field_rsi:str). Mengambil hanya
    baris pertama yang filter MATCH (sudah diurutkan streaming; untuk
    crypto kueri 'BTC' memilih baris BINANCE bila ada, fallback baris pertama).
    """
    from tvscreener import (  # impor lokal -> tidak membebani request dashboard
        CryptoScreener, FilterOperator, ForexScreener, FuturesScreener,
    )
    from tvscreener import (
        CRYPTO_PRICE_FIELDS, CRYPTO_TECHNICAL_FIELDS,
        FOREX_PRICE_FIELDS, FOREX_TECHNICAL_FIELDS,
        FUTURES_PRICE_FIELDS, FUTURES_TECHNICAL_FIELDS,
    )

    price_fields = {
        "futures": FUTURES_PRICE_FIELDS,
        "crypto": CRYPTO_PRICE_FIELDS,
        "forex": FOREX_PRICE_FIELDS,
    }[screener_key]
    tech_fields = {
        "futures": FUTURES_TECHNICAL_FIELDS,
        "crypto": CRYPTO_TECHNICAL_FIELDS,
        "forex": FOREX_TECHNICAL_FIELDS,
    }[screener_key]
    screener = {
        "futures": FuturesScreener, "crypto": CryptoScreener, "forex": ForexScreener,
    }[screener_key]()

    name_f = _field(list(price_fields), "name") or list(price_fields)[0]
    change_f = _field(list(price_fields), "change")
    rsi_f = _field(list(tech_fields), "RSI")
    high_f = _field(list(price_fields), "high")
    low_f = _field(list(price_fields), "low")

    screener.select(*([name_f] + list(filter(None, (change_f, rsi_f, high_f, low_f)))))
    screener.add_filter(name_f, FilterOperator.MATCH, query)

    df = screener.get()
    if df is None or df.empty:
        return {"error": f"{screener_key}:{query} tidak ditemukan"}

    # Prefer exchange yang terpercaya bila ada kolom Symbol.
    if screener_key == "crypto":
        sym = df.get("Symbol") if hasattr(df, "get") else None
        if sym is not None:
            for needle in ("BINANCE", "OKX"):
                hit = df[sym.str.upper().str.contains(needle, na=False)]
                if not hit.empty:
                    df = hit.iloc[[0]]
                    break
    row = df.iloc[0]

    def r(key: str) -> Any:
        return row.get(key) if hasattr(row, "get") else None

    col_change = None
    if change_f is not None:
        col_change = change_f.value[0]  # label kolom, mis. "Change %"
    col_rsi = rsi_f.value[0] if rsi_f is not None else None

    snapshot = {
        "symbol": str(r("Symbol") or ""),
        "name": str(r(name_f.value[0]) or ""),
        "change": _num(r(col_change)) if col_change else None,
        "rsi": _num(r(col_rsi)) if col_rsi else None,
        "high": _num(r(high_f.value[0])) if high_f is not None else None,
        "low": _num(r(low_f.value[0])) if low_f is not None else None,
    }
    # RSI sebagai computed_recommendation kadang berbentuk dict/multivalue;
    # fallback: biarkan None bila bukan angka.
    return snapshot


def scan_market(force: bool = False) -> dict[str, Any]:
    """Lakukan scan; baca cache bila masih fresh (ttl) dan bukan force."""
    if not force and CACHE_PATH.exists():
        try:
            cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            at = cached.get("scan_at")
            if at:
                age = (datetime.now(timezone.utc)
                       - datetime.fromisoformat(at.replace(" UTC", "+00:00"))).total_seconds()
                if age < TTL_SECONDS:
                    return cached
        except Exception:
            pass

    instruments: list[dict[str, Any]] = []
    errors: list[str] = []
    for spec in INSTRUMEN:
        try:
            snap = _one_snapshot(
                spec["screener"], spec["kueri"],
                (spec.get("f_change"), spec.get("f_rsi")),
            )
        except Exception as exc:  # tvscreener gagal per-instrumen -> jangan matikan seluruh scan
            snap = {"error": f"{type(exc).__name__}: {exc}"}
        snap["kode"] = spec["kode"]
        snap["label"] = spec["label"]
        snap["jenis"] = spec["jenis"]
        if "error" in snap:
            errors.append(f"{spec['kode']}: {snap['error']}")
        instruments.append(snap)

    out = {
        "scan_at": _now_iso(),
        "source": "tvscreener",
        "instruments": instruments,
        "errors": errors,
    }
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return out


def vector_for_ai() -> dict[str, Any]:
    """Vektor ringkas untuk AI (dipakai nanti sebagai konteks tambahan)."""
    data = read_cache()
    vec = {}
    for it in data.get("instruments", []):
        if it.get("kode") and it.get("rsi") is not None:
            vec[it["kode"]] = round(float(it["rsi"]), 1)
    return vec


if __name__ == "__main__":
    force = "--force" in sys.argv
    out = scan_market(force=force)
    print(json.dumps(out, indent=2, ensure_ascii=False))