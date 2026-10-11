"""Registri parameter per simbol.

Seluruh jalur order/risk sudah parametrik per simbol (SymbolSpec, get_symbol_spec,
fetch_rates, order_manager, watchdog, repairman). Yang masih mengunci emas adalah
parameter skalar yang sebelumnya global: ambang spread live, flat_before_weekend,
nama cache M1, floor spread order, buffer order block, dan switch Jalur A.

Registry ini memindahkannya ke satu tempat. `CONFIG.unverified()` tetap membaca
`bot/config.py` dan tidak terpengaruh -- registry hanya memberi default per simbol
kepada pipeline.

Angka yang belum diverifikasi dari data nyata ditandai None / [BELUM DIVERIFIKASI]
di komentar, sesuai konvensi proyek.
"""

import os

SYMBOL_REGISTRY: dict[str, dict] = {
    "XAUUSDm": {
        # PRESISI SAMA dengan perilaku hari ini (sebelum registry ada).
        "max_spread_points": 0.26,       # price-unit, dikalibrasi 50.000 bar broker
        "flat_before_weekend": True,     # pasar bursa tutup akhir pekan
        "m1_cache_name": "m1_live_cache.csv",
        "spread_floor_points": 160.0,    # live_runner: spec.point * 160 (median spread nyata)
        "order_block_buffer_points": 50.0,
        "path_a": {"calendar": True, "dxy": True, "cot": True, "news": True},
    },
    "BTCUSDm": {
        # DIKALIBRASI 2026-09-16 dari 50.000 bar M15 spread broker live
        # (fetch_btcusdt_spread_live.py -> calibrate_spread_model_btc.py):
        # median 1800 point = 18,00 price-unit (BUKAN ~4,7 tebakan lama, BUKAN
        # 0,26 emas). Gate spread live membandingkan (ask-bid) thd nilai ini.
        "max_spread_points": 18.00,
        "flat_before_weekend": False,    # pasar kripto 24/7
        "m1_cache_name": "m1_live_cache_btc.csv",
        "spread_floor_points": None,     # tidak dikonsumsi jalur live (emas: floor 160)
        # Catatan: order_block_buffer live dibaca dari CONFIG.risk (bukan registry),
        # jadi nilai di sini inert; default 50 point cukup kecil untuk BTC.
        "order_block_buffer_points": 10.0,
        "path_a": {"calendar": True, "dxy": True, "cot": False, "news": False},
    },
}


def registry_for(symbol: str) -> dict:
    """Kembalikan registry simbol, fallback ke XAUUSDm bila tidak dikenal.

    Fallback emas disengaja: nilai lama global identik dengan blok XAUUSDm,
    sehingga pemanggil yang belum sadar simbol tetap memakai perilaku historis.
    """
    return SYMBOL_REGISTRY.get(symbol, SYMBOL_REGISTRY["XAUUSDm"])


def m1_cache_path(symbol: str, data_dir: str) -> str:
    """Path absolut cache M1 per simbol (heatmap MTF tidak saling menumpuk)."""
    return os.path.join(data_dir, registry_for(symbol)["m1_cache_name"])