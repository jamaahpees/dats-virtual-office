"""Unduh Forex Factory Economic Calendar dari HuggingFace.

Dataset: https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar
83.427 event, 2007–2025, 10 mata uang, lisensi MIT.

Output: data/calendar_ff.csv — format identik dengan data/calendar.csv
(kolom: released_at, event_id, event_name, currency, impact, actual,
forecast, previous) sehingga bisa langsung dibaca oleh
bot.news.calendar_feed.load_calendar().

CATATAN TIMEZONE: Sumber menggunakan +03:30 (Asia/Tehran). Dikonversi
ke UTC di sini. Iran punya DST sendiri (IRDT, UTC+4:30) — ditangani
otomatis oleh zoneinfo/pytz.

Jalankan:
    .venv\\Scripts\\python.exe scripts\\fetch_ff_calendar.py
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DATA_DIR = Path("data")

# Mapping impact Forex Factory → format internal
IMPACT_MAP = {
    "High Impact Expected": "high",
    "Medium Impact Expected": "moderate",
    "Low Impact Expected": "low",
    "Non-Economic": "non-economic",
}


def download_ff_calendar() -> pd.DataFrame:
    """Unduh dataset dari HuggingFace, kembalikan DataFrame mentah."""
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        print("GAGAL: huggingface_hub tidak terinstal. Jalankan:")
        print("  .venv\\Scripts\\pip install huggingface_hub")
        sys.exit(1)

    repo_id = "Ehsanrs2/Forex_Factory_Calendar"
    print(f"Mengunduh dari {repo_id}...")

    # Dataset punya satu file CSV
    local = hf_hub_download(
        repo_id, "forex_factory_cache.csv",
        repo_type="dataset",
    )
    df = pd.read_csv(local)
    print(f"  {len(df):,} baris diunduh")
    return df


def parse_ff_value(s) -> float | None:
    """Parse nilai numerik Forex Factory.

    Contoh:
      "167K"    → 167000.0
      "-58.2B"  → -58200000000.0
      "0.5%"    → 0.5
      "$1.23"   → 1.23
      "54.8"    → 54.8
      "1,234"   → 1234.0
      NaN/None  → None
    """
    if pd.isna(s) or s is None:
        return None
    s = str(s).strip()
    if not s or s.lower() in ("nan", "none", ""):
        return None

    # Hapus simbol mata uang di awal
    s = re.sub(r'^[\$€£¥]', '', s)
    # Hapus tanda persen dan catat
    is_pct = s.endswith('%')
    s = s.rstrip('%').strip()

    # Hapus koma pemisah ribuan
    s = s.replace(',', '')

    # Cari angka + suffix
    m = re.match(r'^([+-]?\d+\.?\d*)\s*([KMBTkmbt]?)$', s)
    if not m:
        # Coba parse langsung
        try:
            return float(s)
        except ValueError:
            return None

    val = float(m.group(1))
    suffix = m.group(2).upper()
    multipliers = {'K': 1e3, 'M': 1e6, 'B': 1e9, 'T': 1e12}
    if suffix in multipliers:
        val *= multipliers[suffix]

    # Persentase: simpan sebagai angka (0.5% → 0.5), konsisten dengan MQL5
    # yang juga menyimpan persentase sebagai angka

    return val


def generate_event_id(event_name: str, currency: str) -> str:
    """Hash stabil dari nama event + mata uang."""
    key = f"{currency}:{event_name}"
    return hashlib.md5(key.encode("utf-8")).hexdigest()[:12]


def convert_to_internal(df: pd.DataFrame) -> pd.DataFrame:
    """Konversi DataFrame FF mentah ke format internal calendar.csv."""

    # Kolom sumber: DateTime, Currency, Impact, Event, Actual, Forecast,
    #               Previous, Detail

    rows = []
    n_skip_tz = 0
    n_skip_impact = 0

    for _, r in df.iterrows():
        # Parse timezone
        dt_str = r.get("DateTime")
        if pd.isna(dt_str):
            n_skip_tz += 1
            continue
        try:
            # Format: "2007-01-02T13:30:00+03:30"
            dt = pd.Timestamp(dt_str)
            if dt.tzinfo is None:
                # Asumsikan Asia/Tehran jika tidak ada tz
                dt = dt.tz_localize("Asia/Tehran")
            # Konversi ke UTC
            dt_utc = dt.tz_convert("UTC")
        except Exception:
            n_skip_tz += 1
            continue

        # Impact
        impact_raw = str(r.get("Impact", ""))
        impact = IMPACT_MAP.get(impact_raw)
        if impact is None or impact == "non-economic":
            n_skip_impact += 1
            continue

        currency = str(r.get("Currency", "")).upper().strip()
        event_name = str(r.get("Event", "")).strip()

        rows.append({
            "released_at": dt_utc.strftime("%Y-%m-%d %H:%M:%S+00:00"),
            "event_id": generate_event_id(event_name, currency),
            "event_name": event_name,
            "currency": currency,
            "impact": impact,
            "actual": parse_ff_value(r.get("Actual")),
            "forecast": parse_ff_value(r.get("Forecast")),
            "previous": parse_ff_value(r.get("Previous")),
        })

    result = pd.DataFrame(rows)
    result["released_at"] = pd.to_datetime(result["released_at"], utc=True)
    result = result.sort_values("released_at").reset_index(drop=True)

    print(f"  Dilewati: {n_skip_tz:,} timezone gagal, "
          f"{n_skip_impact:,} non-economic/unknown impact")
    return result


def main() -> int:
    print("=" * 70)
    print("FETCH FOREX FACTORY CALENDAR — HuggingFace")
    print("=" * 70)

    raw = download_ff_calendar()
    print(f"\nKolom sumber: {list(raw.columns)}")
    print(f"Mata uang: {sorted(raw['Currency'].dropna().unique())}")
    print(f"Impact: {sorted(raw['Impact'].dropna().unique())}")
    print(f"Rentang: {raw['DateTime'].min()} s.d. {raw['DateTime'].max()}")

    print("\nMengkonversi ke format internal...")
    cal = convert_to_internal(raw)

    print(f"\nHasil konversi:")
    print(f"  Total event   : {len(cal):,}")
    print(f"  Rentang       : {cal['released_at'].min()} s.d. "
          f"{cal['released_at'].max()}")
    print(f"  Mata uang     : {sorted(cal['currency'].unique())}")
    print(f"  Impact        :")
    for imp in ("high", "moderate", "low"):
        n = (cal["impact"] == imp).sum()
        print(f"    {imp:10s}: {n:,}")

    # Statistik kelengkapan
    has_actual = cal["actual"].notna().sum()
    has_forecast = cal["forecast"].notna().sum()
    has_both = (cal["actual"].notna() & cal["forecast"].notna()).sum()
    print(f"  Punya actual  : {has_actual:,} ({has_actual/len(cal)*100:.1f}%)")
    print(f"  Punya forecast: {has_forecast:,} "
          f"({has_forecast/len(cal)*100:.1f}%)")
    print(f"  Punya keduanya: {has_both:,} ({has_both/len(cal)*100:.1f}%)")

    # Simpan — encoding latin-1 agar konsisten dengan load_calendar()
    DATA_DIR.mkdir(exist_ok=True)
    out = DATA_DIR / "calendar_ff.csv"
    cal.to_csv(out, index=False, encoding="latin-1")

    print(f"\nDisimpan: {out}  ({out.stat().st_size / 1e6:.1f} MB)")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
