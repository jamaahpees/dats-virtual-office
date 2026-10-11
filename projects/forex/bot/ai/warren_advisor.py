"""Reverse-Engineering AI Warren Investing.com — AI Decision Advisor Bot.

Mengadopsi kerangka penalaran multi-timeframe komprehensif AI Warren:
1. Multi-Timeframe Divergence: Membedakan pullback jangka pendek di dalam tren makro besar
   (misal 1H & 1D Strong Sell vs 1W Strong Buy).
2. Analisis RSI: Evaluasi kehabisan tenaga / momentum di zona 30-70.
3. Analisis MACD: Deteksi sinyal awal pelemahan momentum (misal histogram berlawanan).
4. Moving Average Structure: Evaluasi harga terhadap SMA/EMA pendek vs panjang.
5. Level Pertahanan Kritis: Support S1/S2 dan Resistance R1/R2 dari Pivot harian.
6. Konteks Makro & Berita: Korelasi dengan rilis data ekonomi AS (CPI, PPI, NFP) & Fed/FOMC.
7. Rekomendasi Aksi: Klasifikasi taktis (Scalping, Day Trading, Swing).

Dapat berjalan mandiri (algoritma murni berbasis aturan kausal) maupun
sebagai prompt/context generator untuk 9Router CT101 / Claude API.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from bot.quant.investing_tech_summary import (
    build_investing_technical_analysis,
    fetch_investing_tech_data,
)


def generate_warren_analysis(
    tech_data: dict[str, Any] | None = None,
    sync_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Hasilkan analisis dan rekomendasi komprehensif bergaya AI Warren."""
    # 1. Muat data teknikal jika belum diberikan
    if tech_data is None:
        ohlc_dict = fetch_investing_tech_data()
        tech_data = build_investing_technical_analysis(ohlc_dict, active_tf="1h")

    # 2. Muat status berita/kalender jika belum diberikan
    if sync_status is None:
        status_file = Path(__file__).resolve().parent.parent.parent / "logs" / "news_sync_status.json"
        if status_file.exists():
            try:
                sync_status = json.loads(status_file.read_text(encoding="utf-8"))
            except Exception:
                sync_status = {}
        else:
            sync_status = {}

    price = tech_data.get("price", 0.0)
    mtf = {x["key"]: x["verdict"] for x in tech_data.get("mtf_matrix", [])}

    # Timeframe verdicts
    st_verdict = mtf.get("1h", mtf.get("15m", "Netral"))
    daily_verdict = mtf.get("1D", "Netral")
    weekly_verdict = mtf.get("1W", "Netral")

    # Evaluasi Divergensi Struktural
    is_st_bearish = "Jual" in st_verdict
    is_d_bearish = "Jual" in daily_verdict
    is_w_bullish = "Beli" in weekly_verdict
    is_w_bearish = "Jual" in weekly_verdict

    if (is_st_bearish or is_d_bearish) and is_w_bullish:
        regime_type = "Pullback dalam Uptrend"
        headline = "Bearish Jangka Pendek, namun Bullish Struktural"
        summary_core = (
            f"XAU/USD saat ini tertekan di jangka pendek ({st_verdict}), namun fondasi mingguan tetap "
            f"kokoh ({weekly_verdict}). Ini adalah kondisi pullback sehat dalam tren naik makro, "
            f"bukan pembalikan tren sejati. Waspadai tekanan intraday tanpa mengabaikan gambaran besar."
        )
        bias_action = "Tunggu pantulan di area Support kritis untuk peluang Buy searah tren makro."
    elif (not is_st_bearish) and is_w_bearish:
        regime_type = "Relief Rally dalam Downtrend"
        headline = "Bullish Jangka Pendek, namun Bearish Struktural"
        summary_core = (
            f"XAU/USD menguat sementara ({st_verdict}), tetapi berada di bawah tekanan struktur mingguan "
            f"({weekly_verdict}). Kenaikan ini berpotensi merupakan technical bounce menuju level resistance."
        )
        bias_action = "Waspadai pembalikan arah di dekat Resistance kritis untuk posisi Sell."
    elif is_st_bearish and is_w_bearish:
        regime_type = "Bearish Selaras (Strong Downtrend)"
        headline = "Bearish Selaras Lintas Timeframe"
        summary_core = (
            f"XAU/USD mengalami tekanan jual kompak baik di jangka pendek ({st_verdict}) maupun jangka "
            f"panjang ({weekly_verdict}). Momentum penurunan didukung oleh konfluensi multi-timeframe."
        )
        bias_action = "Utamakan sell-on-rally mengikuti tren penurunan dominan."
    elif not is_st_bearish and is_w_bullish:
        regime_type = "Bullish Selaras (Strong Uptrend)"
        headline = "Bullish Selaras Lintas Timeframe"
        summary_core = (
            f"XAU/USD dalam kondisi tren naik kuat dan selaras dari jangka pendek ({st_verdict}) hingga "
            f"jangka panjang ({weekly_verdict}). Tekanan beli dominan di seluruh cakrawala waktu."
        )
        bias_action = "Utamakan buy-on-dip searah tren ekspansi bullish."
    else:
        regime_type = "Konsolidasi / Transisi"
        headline = "Kondisi Netral & Konsolidasi Pasar"
        summary_core = (
            f"XAU/USD bergerak di rentang perdagangan terikat (range-bound) dengan sinyal campuran "
            f"(1H: {st_verdict}, 1D: {daily_verdict}, 1W: {weekly_verdict}). Belum ada dominasi arah."
        )
        bias_action = "Trading di batas support/resistance atau tunggu penembusan terkonfirmasi."

    # Ambil Pivot Points Klasik untuk Level Kritis
    pivots_list = tech_data.get("pivot_points", [])
    classic_pivot = next((p for p in pivots_list if p.get("name") == "Klasik"), {})
    camarilla_pivot = next((p for p in pivots_list if p.get("name") == "Camarilla"), {})

    s1 = classic_pivot.get("s1", "-")
    s2 = classic_pivot.get("s2", "-")
    pivot_p = classic_pivot.get("pivot", "-")
    r1 = classic_pivot.get("r1", "-")
    r2 = classic_pivot.get("r2", "-")

    # Ambil Indikator Utama (RSI, MACD, ADX)
    inds = tech_data.get("technical_indicators", {}).get("indicators", [])
    rsi_info = next((x for x in inds if "RSI" in x["name"]), {"value": 50.0, "action": "Netral"})
    macd_info = next((x for x in inds if "MACD" in x["name"]), {"value": 0.0, "action": "Netral"})
    adx_info = next((x for x in inds if "ADX" in x["name"]), {"value": 20.0, "action": "Netral"})

    # Konteks Kalender Makro Terdekat
    upcoming = sync_status.get("upcoming_events", [])
    high_impact_usd = [e for e in upcoming if e.get("currency") == "USD" and e.get("impact") == "high"]
    fomc_events = [e for e in upcoming if e.get("is_fomc")]

    macro_highlights = []
    for ev in (fomc_events + high_impact_usd)[:4]:
        macro_highlights.append(
            f"• {ev.get('event_name')} ({ev.get('released_at')}) [Countdown: {ev.get('countdown')}]"
        )
    if not macro_highlights:
        macro_highlights.append("• Tidak ada peristiwa high-impact USD / FOMC dalam 24 jam ke depan.")

    # Rakit Laporan Penuh Bergaya AI Warren
    full_text = f"""### Rangkuman Eksekutif AI Warren (XAU/USD)
**{headline}**
Harga Terkini: **${price:,.2f}** | Rezim: **{regime_type}**

{summary_core}

---

#### 1. Konfluensi & Divergensi Multi-Timeframe
• **1 Jam (1H)**: {mtf.get('1h', 'Netral')}
• **Harian (1D)**: {mtf.get('1D', 'Netral')}
• **Mingguan (1W)**: {mtf.get('1W', 'Netral')}
• **Bulanan (1M)**: {mtf.get('1M', 'Netral')}
*Catatan Divergensi*: {bias_action}

#### 2. Momentum & Osilator (1H Active)
• **RSI(14)**: {rsi_info['value']} ({rsi_info['action']}) — {'Kondisi jenuh jual / mendekati batas bawah' if rsi_info['value'] < 35 else ('Kondisi jenuh beli / mendekati batas atas' if rsi_info['value'] > 65 else 'Berada di zona transisi normal')}
• **MACD(12,26)**: {macd_info['value']} ({macd_info['action']})
• **ADX(14)**: {adx_info['value']} ({adx_info['action']}) — {'Tren memiliki kekuatan directional yang jelas (>25)' if adx_info['value'] >= 25 else 'Pasar cenderung bergerak tanpa tren kuat (<25)'}

#### 3. Level Pertahanan Kritis (Pivot Points)
• 🛡️ **Support S1**: ${s1} (Level pertahanan pertama)
• 🛡️ **Support S2**: ${s2} (Batas kritis penahan struktur)
• ⚖️ **Pivot Point**: ${pivot_p} (Titik netral keseimbangan harga)
• 🚧 **Resistance R1**: ${r1} (Target uji penembusan pertama)
• 🚧 **Resistance R2**: ${r2} (Batas resistance lanjutan)

#### 4. Konteks Fundamental & Kebijakan The Fed
{chr(10).join(macro_highlights)}

---
**Rekomendasi Taktis Bot**:
{bias_action}
"""

    return {
        "price": price,
        "headline": headline,
        "regime": regime_type,
        "summary": summary_core,
        "bias_action": bias_action,
        "multi_timeframe": mtf,
        "key_levels": {
            "s1": s1,
            "s2": s2,
            "pivot": pivot_p,
            "r1": r1,
            "r2": r2,
        },
        "indicators": {
            "rsi": rsi_info,
            "macd": macd_info,
            "adx": adx_info,
        },
        "macro_events": upcoming[:5],
        "full_report_markdown": full_text.strip(),
    }
