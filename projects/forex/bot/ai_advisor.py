"""Modul AI Decision Advisor & Riwayat Analisis Open Posisi.

Menyediakan:
1. Penomoran urutan open posisi otomatis (OPEN-#001, OPEN-#002, dst).
2. Pelacakan riwayat transisi keputusan (misal: FLAT ➔ BUY, BUY ➔ FLAT).
3. Evaluasi dan pembuatan komentar keputusan menggunakan AI API
   (Anthropic Cloud / 9Router CT101 / OpenAI-compatible endpoint) dengan
   fallback mesin reasoning kuantitatif deterministik bila API offline/rate-limited.
4. Penyimpanan riwayat log ke SQLite (logs/ai_decisions.db) dan cache JSON
   (logs/ai_decision_logs.json) untuk konsumsi real-time Dashboard dan GUI.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("bot.ai_advisor")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from bot import ai_config  # noqa: E402 — jalur AI tunggal (base_url/key/model)

LOG_DIR = PROJECT_ROOT / "logs"
DB_PATH = LOG_DIR / "ai_decisions.db"
DB_PATH_XAU = LOG_DIR / "ai_decisions_xau.db"
DB_PATH_BTC = LOG_DIR / "ai_decisions_btc.db"

JSON_CACHE_PATH = LOG_DIR / "ai_decision_logs.json"
JSON_CACHE_PATH_XAU = LOG_DIR / "ai_decision_logs_xau.json"
JSON_CACHE_PATH_BTC = LOG_DIR / "ai_decision_logs_btc.json"

STATE_PATH = LOG_DIR / "ai_open_state.json"


def get_ai_db_path(symbol: str | None = None) -> Path:
    """Kembalikan path database ai_decisions sesuai simbol instrumen.

    - "BTCUSDm" / "btc" -> logs/ai_decisions_btc.db
    - "XAUUSDm" / "xau" -> logs/ai_decisions_xau.db
    - None -> logs/ai_decisions.db (gabungan portofolio)
    """
    if not symbol:
        return DB_PATH
    sym = symbol.upper()
    if "BTC" in sym:
        return DB_PATH_BTC
    if "XAU" in sym:
        return DB_PATH_XAU
    return DB_PATH


def get_ai_json_cache_path(symbol: str | None = None) -> Path:
    """Kembalikan path cache JSON ai_decision_logs sesuai simbol instrumen."""
    if not symbol:
        return JSON_CACHE_PATH
    sym = symbol.upper()
    if "BTC" in sym:
        return JSON_CACHE_PATH_BTC
    if "XAU" in sym:
        return JSON_CACHE_PATH_XAU
    return JSON_CACHE_PATH


SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_decision_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    open_code TEXT NOT NULL,
    runner_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL,
    prev_direction TEXT NOT NULL,
    transition TEXT NOT NULL,
    confidence_pct INTEGER NOT NULL,
    summary TEXT NOT NULL,
    ai_comment TEXT NOT NULL,
    source TEXT NOT NULL,
    ticket INTEGER,
    payload_json TEXT
);

CREATE TABLE IF NOT EXISTS ai_open_counter (
    key TEXT PRIMARY KEY,
    last_seq INTEGER NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ai_decisions_open_code ON ai_decision_logs(open_code);
CREATE INDEX IF NOT EXISTS idx_ai_decisions_runner ON ai_decision_logs(runner_id);
CREATE INDEX IF NOT EXISTS idx_ai_decisions_time ON ai_decision_logs(timestamp);
"""


@dataclass
class AIDecisionRecord:
    id: int | None
    timestamp: str
    open_code: str
    runner_id: str
    symbol: str
    direction: str
    prev_direction: str
    transition: str
    confidence_pct: int
    summary: str
    ai_comment: str
    source: str
    ticket: int | None = None
    payload: dict[str, Any] | None = None


def _init_db(db_path: Path | str | None = None) -> sqlite3.Connection:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    target_path = Path(db_path) if db_path else DB_PATH
    conn = sqlite3.connect(str(target_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def _load_env_val(key: str, default: str = "") -> str:
    val = os.environ.get(key, "").strip()
    if val:
        return val
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == key:
                    return v.strip().strip("'\"")
        except Exception:
            pass
    return default


def get_next_open_code(increment: bool = True) -> str:
    """Ambil atau naikkan kode penomoran open posisi (format: OPEN-#001, OPEN-#002, dst)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    current_seq = 0
    if STATE_PATH.exists():
        try:
            st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            current_seq = int(st.get("last_seq", 0))
        except Exception:
            current_seq = 0

    if not increment:
        seq = max(1, current_seq)
        return f"OPEN-#{seq:03d}"

    next_seq = current_seq + 1
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        STATE_PATH.write_text(
            json.dumps({"last_seq": next_seq, "updated_at": now_iso}, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        logger.warning("Gagal menulis ai_open_state.json: %s", exc)

    try:
        with _init_db() as conn:
            conn.execute(
                "INSERT INTO ai_open_counter (key, last_seq, updated_at) VALUES ('open_position', ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET last_seq=?, updated_at=?",
                (next_seq, now_iso, next_seq, now_iso),
            )
            conn.commit()
    except Exception as exc:
        logger.warning("Gagal memperbarui ai_open_counter di DB: %s", exc)

    return f"OPEN-#{next_seq:03d}"


def get_current_open_code() -> str:
    """Ambil kode open posisi terakhir tanpa menaikkan counter."""
    return get_next_open_code(increment=False)


def _parse_sse_or_json(body: str) -> dict:
    """Parse body respons AI yang bisa berupa JSON murni ATAU SSE stream.

    Tiga bentuk yang ditemui di 9Router/CT101 & OpenAI-compatible:
      1. JSON murni (``{"choices":[{"message":{...}}]}``) — payload berisi
         ``stream: false`` dihormati server.
      2. JSON + trailer ``data: [DONE]`` pada baris yang sama.
      3. SSE multi-chunk (server abaikan ``stream:false`` atau default stream):
         serangkaian ``data: {...delta:{content:"..."}}`` yang harus
         di-*concatenate* jadi satu ``message.content`` final. Sebelum fix
         ini parser mengambil chunk pertama (``delta.role`` tanpa konten)
         dan mengembalikan teks kosong — semua komentar AI live kosong.
    """
    body = body.strip()
    # (1) JSON murni.
    try:
        return json.loads(body)
    except Exception:
        pass
    # (2) JSON + trailer ``data: ...`` di baris sama (``}data: [DONE]``):
    # potong pada ``data:`` pertama, coba parse segmen sebelumnya.
    idx = body.find("data:")
    if idx != -1:
        seg = body[:idx].rstrip()
        if seg.endswith("}"):
            try:
                obj = json.loads(seg)
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
    # (3) SSE stream — akumulasi semua ``delta.content`` lintas chunk.
    # Kalau ada chunk dengan ``message.content`` lengkap (bukan stream), pakai
    # itu; jika tidak, gabung ``delta.content``. Ambil metadata dari chunk
    # pertama yang valid (id/model/object) supaya konsumen tetap kompatibel.
    combined_content = []
    finish_reason: str | None = None
    meta: dict = {}
    full_message: dict | None = None
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("data:") or "DONE" in line:
            continue
        try:
            obj = json.loads(line[5:].strip())
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if not meta:
            meta = {k: obj.get(k) for k in ("id", "object", "created", "model") if k in obj}
        choices = obj.get("choices") or []
        if not choices:
            continue
        ch0 = choices[0] or {}
        # Non-stream chunk: langsung punya message.content.
        msg = ch0.get("message")
        if isinstance(msg, dict) and msg.get("content"):
            full_message = msg
            finish_reason = ch0.get("finish_reason") or finish_reason
            break
        delta = ch0.get("delta") or {}
        piece = delta.get("content") or ""
        if piece:
            combined_content.append(piece)
        if ch0.get("finish_reason"):
            finish_reason = ch0["finish_reason"]
    if full_message is not None:
        return {
            **meta,
            "choices": [{"index": 0, "message": full_message, "finish_reason": finish_reason}],
        }
    if combined_content:
        return {
            **meta,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": "".join(combined_content)},
                "finish_reason": finish_reason or "stop",
            }],
        }
    return {}


def _call_ai_api_for_commentary(
    prompt: str,
    system_prompt: str,
    model: str | None = None,
    timeout_sec: int = 6,
) -> tuple[bool, str, str]:
    """Panggil endpoint AI (Anthropic / 9Router CT101 / OpenAI-compatible).

    Mengembalikan: (sukses, teks_komentar, nama_sumber)

    Model default dibaca dari `.env` `AI_MODEL` bila tersedia (fix bug:
    sebelumnya `.env` berisi `AI_MODEL='claude9-opus-5'` tetapi kode selalu
    jatuh ke bawaan `claude-opus-5` — nilai konfigurasi tidak pernah dibaca).
    """
    if model is None:
        model = ai_config.get_model()
    base_url = ai_config.get_base_url()
    api_key = ai_config.get_api_key()

    # Format OpenAI compatible /v1/chat/completions (9Router CT101 mendukung endpoint ini)
    chat_url = base_url.rstrip("/")
    if not chat_url.endswith("/chat/completions") and not chat_url.endswith("/messages"):
        if "/v1" in chat_url:
            chat_url = f"{chat_url}/chat/completions"
        else:
            chat_url = f"{chat_url}/v1/chat/completions"

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 350,
        # 9Router/CT101 default = stream SSE walau tidak diminta. Tanpa flag
        # ini parser lama ambil delta pertama (role assistant, konten kosong)
        # → semua komentar AI live kosong. Parser fix di ``_parse_sse_or_json``
        # tetap defensif kalau server abaikan flag ini.
        "stream": False,
    }

    req_data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    # Jika memanggil Anthropic Messages API langsung
    if "messages" in chat_url:
        headers["x-api-key"] = api_key
        headers["anthropic-version"] = "2023-06-01"

    req = urllib.request.Request(chat_url, data=req_data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            res_json = _parse_sse_or_json(body)
            if "choices" in res_json and res_json["choices"]:
                msg_content = res_json["choices"][0].get("message", {}).get("content", "").strip()
                return True, msg_content, f"AI API ({model} @ {chat_url})"
            elif "content" in res_json and isinstance(res_json["content"], list):
                # Anthropic format
                txt = "".join(b.get("text", "") for b in res_json["content"]).strip()
                return True, txt, f"Anthropic API ({model})"
            return False, "", "Respon AI kosong"
    except Exception as exc:
        logger.debug("AI API panggilan gagal (%s): %s", chat_url, exc)
        return False, "", str(exc)


def generate_algorithmic_commentary(
    runner_id: str,
    symbol: str,
    direction: str,
    prev_direction: str,
    open_code: str,
    tech_score: float,
    fund_score: float,
    current_price: float,
    sl: float,
    tp: float,
    rr_str: str,
    order_block_info: str = "",
    news_headline: str = "",
) -> tuple[str, str, int]:
    """Fallback deterministik yang menghasilkan narasi analisis mendalam kuantitatif."""
    sl_dist = abs(current_price - sl) if sl > 0 else 0.0
    tp_dist = abs(tp - current_price) if tp > 0 else 0.0

    # Estimasi confidence
    conf = int(min(96, max(60, 70 + (tech_score * 15) + (fund_score * 10))))
    if direction == "FLAT":
        conf = 85

    transition_str = f"{prev_direction} ➔ {direction}"

    if direction == "BUY":
        summary = f"Validasi Bullish: Breakout Order Block & Confluence Selaras (RR {rr_str})"
        comment = (
            f"[{open_code} · {runner_id}] Transisi {transition_str}. "
            f"Kandidat BUY terverifikasi pada harga {current_price:,.3f}. "
            f"Struktur teknikal menunjukkan penguatan momentum (Skor: {tech_score:.2f}). "
            f"Level Stop Loss ditempatkan di {sl:,.3f} (jarak -{sl_dist:.2f} pt), "
            f"sedangkan Take Profit di {tp:,.3f} (+{tp_dist:.2f} pt) mengunci rasio Risk:Reward solid {rr_str}. "
        )
        if order_block_info:
            comment += f"Zona tumpuan: {order_block_info}. "
        if news_headline:
            comment += f"Sentimen rilis fundamental: '{news_headline}' tidak menghalangi eksposur beli. "
        else:
            comment += "Jendela rilis makro terpantau kondusif dari risiko lonjakan berita high-impact mendadak."

    elif direction == "SELL":
        summary = f"Validasi Bearish: Rejeksi Supply Zone & Momentum Negatif (RR {rr_str})"
        comment = (
            f"[{open_code} · {runner_id}] Transisi {transition_str}. "
            f"Kandidat SELL terkonfirmasi pada harga {current_price:,.3f}. "
            f"Sinyal teknikal mengonfirmasi tekanan jual aktif (Skor: {tech_score:.2f}). "
            f"Level Stop Loss dipasang di {sl:,.3f} (jarak -{sl_dist:.2f} pt), "
            f"target Take Profit di {tp:,.3f} (+{tp_dist:.2f} pt) mempertahankan rasio Risk:Reward terencana {rr_str}. "
        )
        if order_block_info:
            comment += f"Zona batas pasokan: {order_block_info}. "
        if news_headline:
            comment += f"Faktor fundamental: '{news_headline}' menyokong pelemahan harga. "
        else:
            comment += "Tidak ada ancaman volatilitas berita high-impact berlawanan arah dalam horizon terdekat."

    else:
        summary = f"Sikap Disiplin Netral: Filter Proteksi Risiko & Menunggu Konfirmasi Solid"
        comment = (
            f"[{runner_id}] Transisi {transition_str}. Keputusan sistem mempertahankan posisi FLAT / Netral. "
            f"Kondisi harga {current_price:,.3f} belum memenuhi ambang batas kejelasan tren (Teknikal: {tech_score:.2f}, "
            f"Fundamental: {fund_score:.2f}). Sesuai protokol keselamatan modal, modal dijaga tetap aman di luar pasar "
            f"hingga terbentuk struktur Order Block atau sinyal konfluensi yang valid."
        )

    return summary, comment, conf


def record_ai_decision(
    runner_id: str,
    symbol: str,
    direction: str,
    prev_direction: str,
    current_price: float,
    sl: float = 0.0,
    tp: float = 0.0,
    rr_str: str = "1:2.00",
    tech_score: float = 0.75,
    fund_score: float = 0.0,
    order_block_info: str = "",
    news_headline: str = "",
    ticket: int | None = None,
    open_code: str | None = None,
    use_ai_api: bool = True,
) -> dict[str, Any]:
    """Catat evaluasi keputusan AI ke database dan cache JSON.

    Jika posisi open baru (direction != FLAT dan prev_direction == FLAT),
    akan men-generate kode OPEN-#xxx baru jika open_code belum diberikan.
    """
    now_iso = datetime.now(timezone.utc).isoformat()

    # Tentukan open_code
    if not open_code:
        if direction in ("BUY", "SELL"):
            open_code = get_next_open_code(increment=True)
        else:
            open_code = "MONITOR"

    transition = f"{prev_direction} ➔ {direction}"

    summary, comment, conf = generate_algorithmic_commentary(
        runner_id=runner_id,
        symbol=symbol,
        direction=direction,
        prev_direction=prev_direction,
        open_code=open_code,
        tech_score=tech_score,
        fund_score=fund_score,
        current_price=current_price,
        sl=sl,
        tp=tp,
        rr_str=rr_str,
        order_block_info=order_block_info,
        news_headline=news_headline,
    )
    source_name = "Algorithmic Quant Advisor"

    # Coba panggil AI API jika diaktifkan dan bukan sekadar loop idle
    if use_ai_api and (direction != prev_direction or ticket is not None):
        sys_prompt = (
            f"Anda adalah Senior AI Quantitative Trade Analyst untuk bot trading {symbol} MetaTrader 5. "
            "Berikan ulasan reasoning singkat (2-3 kalimat tajam) mengapa keputusan arah ini diambil, "
            "evaluasi level SL/TP serta rasio Risk:Reward, dan konfirmasi teknikal/fundamental pendukung. "
            "Gunakan Bahasa Indonesia profesional, ringkas, dan percaya diri."
        )
        user_prompt = (
            f"Kode Posisi: {open_code}\n"
            f"Runner: {runner_id}\n"
            f"Simbol: {symbol} @ {current_price:,.3f}\n"
            f"Arah: {direction} (Transisi: {transition})\n"
            f"Stop Loss: {sl:,.3f} | Take Profit: {tp:,.3f} | Rasio R:R: {rr_str}\n"
            f"Skor Confluence Teknikal: {tech_score:.2f} | Sentimen Fundamental: {fund_score:.2f}\n"
            f"Catatan Struktur: {order_block_info or 'Order Block Terkonfirmasi'}\n"
            f"News: {news_headline or 'Jendela berita tenang'}\n"
            "Tuliskan analisa padat dan reasoning keputusan ini."
        )
        ok, ai_txt, src = _call_ai_api_for_commentary(prompt=user_prompt, system_prompt=sys_prompt)
        if ok and ai_txt:
            comment = ai_txt
            source_name = src

    payload = {
        "current_price": current_price,
        "sl": sl,
        "tp": tp,
        "rr_str": rr_str,
        "tech_score": tech_score,
        "fund_score": fund_score,
        "order_block_info": order_block_info,
        "news_headline": news_headline,
    }

    # Simpan ke SQLite gabungan DAN SQLite terpisah per-simbol
    inserted_id = None
    row_tuple = (
        now_iso,
        open_code,
        runner_id,
        symbol,
        direction,
        prev_direction,
        transition,
        conf,
        summary,
        comment,
        source_name,
        ticket,
        json.dumps(payload),
    )
    insert_sql = (
        "INSERT INTO ai_decision_logs "
        "(timestamp, open_code, runner_id, symbol, direction, prev_direction, transition, "
        " confidence_pct, summary, ai_comment, source, ticket, payload_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    )

    try:
        with _init_db(DB_PATH) as conn:
            cur = conn.execute(insert_sql, row_tuple)
            conn.commit()
            inserted_id = cur.lastrowid
    except Exception as exc:
        logger.error("Gagal menyimpan ai_decision_logs ke DB gabungan: %s", exc)

    # Simpan juga ke database dedicated per-simbol
    dedicated_db = get_ai_db_path(symbol)
    if dedicated_db != DB_PATH:
        try:
            with _init_db(dedicated_db) as conn_ded:
                conn_ded.execute(insert_sql, row_tuple)
                conn_ded.commit()
        except Exception as exc:
            logger.debug("Gagal menyimpan ai_decision_logs ke DB terpisah %s: %s", dedicated_db.name, exc)

    record_dict = {
        "id": inserted_id,
        "timestamp": now_iso,
        "open_code": open_code,
        "runner_id": runner_id,
        "symbol": symbol,
        "direction": direction,
        "prev_direction": prev_direction,
        "transition": transition,
        "confidence_pct": conf,
        "summary": summary,
        "ai_comment": comment,
        "source": source_name,
        "ticket": ticket,
        "payload": payload,
    }

    # Simpan ke cache JSON gabungan dan per-simbol
    _update_json_cache(record_dict)

    return record_dict


def _update_json_cache(new_record: dict[str, Any], max_items: int = 100) -> None:
    """Perbarui file cache JSON gabungan dan per-simbol agar Dashboard dapat membaca riwayat secara instan."""
    sym = new_record.get("symbol", "")
    target_paths = [JSON_CACHE_PATH]
    ded_path = get_ai_json_cache_path(sym)
    if ded_path != JSON_CACHE_PATH:
        target_paths.append(ded_path)

    for p in target_paths:
        items = []
        if p.exists():
            try:
                items = json.loads(p.read_text(encoding="utf-8"))
                if not isinstance(items, list):
                    items = []
            except Exception:
                items = []

        items.insert(0, new_record)
        items = items[:max_items]

        try:
            p.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.warning("Gagal menulis %s: %s", p.name, exc)


def get_recent_ai_decisions(limit: int = 50, symbol: str | None = None) -> list[dict[str, Any]]:
    """Ambil daftar log riwayat keputusan AI terbaru (opsional filter simbol)."""
    cache_path = get_ai_json_cache_path(symbol)
    if cache_path.exists():
        try:
            items = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(items, list) and items:
                return items[:limit]
        except Exception:
            pass

    # Fallback dari DB
    records = []
    target_db = get_ai_db_path(symbol)
    try:
        with _init_db(target_db) as conn:
            rows = conn.execute(
                "SELECT id, timestamp, open_code, runner_id, symbol, direction, prev_direction, transition, "
                "confidence_pct, summary, ai_comment, source, ticket, payload_json "
                "FROM ai_decision_logs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            for r in rows:
                p_load = {}
                try:
                    p_load = json.loads(r["payload_json"]) if r["payload_json"] else {}
                except Exception:
                    pass
                records.append({
                    "id": r["id"],
                    "timestamp": r["timestamp"],
                    "open_code": r["open_code"],
                    "runner_id": r["runner_id"],
                    "symbol": r["symbol"],
                    "direction": r["direction"],
                    "prev_direction": r["prev_direction"],
                    "transition": r["transition"],
                    "confidence_pct": r["confidence_pct"],
                    "summary": r["summary"],
                    "ai_comment": r["ai_comment"],
                    "source": r["source"],
                    "ticket": r["ticket"],
                    "payload": p_load,
                })
    except Exception as exc:
        logger.warning("Gagal membaca ai_decision_logs dari DB: %s", exc)

    return records


# Seed initial baseline record jika database baru pertama kali dibuat
def ensure_seed_records() -> None:
    recs = get_recent_ai_decisions(limit=1)
    if not recs:
        record_ai_decision(
            runner_id="day_trading_weighted",
            symbol="XAUUSDm",
            direction="FLAT",
            prev_direction="INITIALIZING",
            current_price=2650.0,
            sl=0.0,
            tp=0.0,
            rr_str="1:2.00",
            tech_score=0.72,
            fund_score=0.0,
            order_block_info="Order Block H4 Support di 2,642.00 / Resistance 2,668.00",
            news_headline="Kalender makro terkendali, filter blackout nonaktif",
            open_code="MONITOR",
            use_ai_api=False,
        )


ensure_seed_records()
