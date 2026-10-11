"""Refresh cache Market Scanner TradingView (tvscreener).

Load saja: `scan_tv.py`, baca cache bila masih fresh (TTL 5 mnt).
Paksa fetch: `scan_tv.py --force`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.tv_scanner import scan_market  # noqa: E402


def main() -> int:
    force = "--force" in sys.argv
    out = scan_market(force=force)
    # Cetak ringkas untuk verifikasi tanpa membebani koneksi
    print(json.dumps(out["errors"], indent=1))
    for it in out.get("instruments", []):
        rid = "OK" if "error" not in it else "FAIL"
        print(f"[{rid}] {it.get('kode','?'):8s} {it.get('label',''):26s} "
              f"chg={it.get('change')} rsi={it.get('rsi')}")
    print(f"scan_at={out.get('scan_at')} source={out.get('source')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())