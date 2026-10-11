"""Parse Economic calendar.htm yang diekspor dari MT5 menjadi format CSV
yang sama dengan yang dihasilkan ExportCalendar.mq5.

Format kolom output: released_at, event_id, event_name, currency, impact, actual, forecast, previous

Catatan: file .htm dari MT5 tidak menyertakan tahun secara eksplisit per-baris
(header grup menunjukkan tanggal). Script ini menyimpulkan tahun dari konteks.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HTM_PATH = Path("Economic calendar.htm")
OUT_PATH = Path("data/calendar_htm.csv")


def strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s).strip()


def parse_htm_calendar(path: Path) -> pd.DataFrame:
    with open(path, encoding="utf-16", errors="replace") as f:
        content = f.read()

    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", content, re.DOTALL | re.IGNORECASE)

    records = []
    current_date_str = ""
    current_year = datetime.now(timezone.utc).year

    # Deteksi header tanggal (mis. "September 05, 2026" atau "Sep 05")
    date_header_re = re.compile(
        r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+\d{1,2}(?:,\s*(\d{4}))?",
        re.IGNORECASE,
    )
    # Baris event punya class country + kolom waktu + USD/EUR dll + event name + actual + forecast + previous
    event_re = re.compile(r'class="country"', re.IGNORECASE)

    for row in rows:
        text = strip_tags(row)
        # Cek apakah ini header tanggal
        m = date_header_re.search(text)
        if m and "colspan" in row.lower():
            year_in_header = m.group(1)
            if year_in_header:
                current_year = int(year_in_header)
            current_date_str = m.group(0).strip()
            continue

        # Baris event?
        if not event_re.search(row):
            continue

        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.DOTALL | re.IGNORECASE)
        if len(cells) < 7:
            continue

        texts = [strip_tags(c).strip() for c in cells]

        # Format: [country_flag, time, currency, impact_stars, event_name, actual, forecast, previous, ...]
        try:
            time_str = texts[1] if len(texts) > 1 else ""
            currency = texts[2] if len(texts) > 2 else ""
            # Impact: bintang dalam teks atau gambar
            impact_raw = strip_tags(cells[3]) if len(cells) > 3 else ""
            stars = impact_raw.count("★") + impact_raw.count("*")
            impact = "high" if stars >= 3 else "moderate" if stars == 2 else "low"

            event_name = texts[4] if len(texts) > 4 else ""
            actual_str = texts[5] if len(texts) > 5 else ""
            forecast_str = texts[6] if len(texts) > 6 else ""
            previous_str = texts[7] if len(texts) > 7 else ""

            # Skip jika tidak ada actual atau forecast
            if not actual_str or not forecast_str:
                continue
            # Skip baris header
            if event_name.lower() in ("event", "currency", "impact"):
                continue

            # Bangun timestamp released_at
            if current_date_str and time_str:
                try:
                    dt = datetime.strptime(
                        f"{current_date_str.strip()}, {current_year} {time_str}",
                        "%B %d, %Y %H:%M",
                    )
                    released_at = dt.strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    released_at = f"{current_date_str}, {current_year} {time_str}"
            else:
                released_at = ""

            # ID sintetis (tidak ada di HTML): hash nama+waktu
            event_id = abs(hash(f"{event_name}_{released_at}")) % 10_000_000

            records.append(
                {
                    "released_at": released_at,
                    "event_id": event_id,
                    "event_name": event_name,
                    "currency": currency,
                    "impact": impact,
                    "actual": actual_str,
                    "forecast": forecast_str,
                    "previous": previous_str,
                }
            )
        except Exception as exc:
            print(f"  skip baris (error: {exc}): {texts[:5]}")

    return pd.DataFrame(records)


def main() -> int:
    print(f"Parsing {HTM_PATH}...")
    df = parse_htm_calendar(HTM_PATH)
    print(f"Hasil: {len(df)} baris")
    if df.empty:
        print("KOSONG — kemungkinan format HTML berbeda dari yang diharapkan.")
        return 1

    print(df.head(5).to_string())
    print(f"\nCurrency breakdown:\n{df['currency'].value_counts().head(10)}")
    print(f"Impact breakdown:\n{df['impact'].value_counts()}")

    OUT_PATH.parent.mkdir(exist_ok=True)
    df.to_csv(OUT_PATH, index=False)
    print(f"\nDisimpan ke {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
