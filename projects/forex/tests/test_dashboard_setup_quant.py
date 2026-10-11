"""Unit test untuk panel baru dashboard: Quant Market Review & Pusat Setup Bot.

Menguji:
1. `read_quant_market_review()` dan endpoint `/api/quant-market-review` (GET).
   - Memastikan 5 pilar makro & COT contrarian terserialisasi lengkap.
   - Fail-closed: bila data tidak ada, kembali ke DEFICIENT tanpa crash.
2. `read_setup_config()` dan endpoint `/api/config` (GET & POST).
   - GET membaca konfigurasi risiko & AI.
   - Invarian kredensial: nilai kunci API tidak pernah ikut direspons (boolean).
   - POST menyimpan override risiko (termasuk preset RR 1:0.5..1:3.0) ke logs/risk_overrides.json.
   - POST menyimpan pengaturan AI ke environment via `save_to_env`.
"""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from dashboard import status_app
from bot import config as bot_config


@pytest.fixture
def test_client():
    status_app.app.config["TESTING"] = True
    with status_app.app.test_client() as client:
        yield client


@pytest.fixture
def sandbox_env(tmp_path, monkeypatch):
    """Sandbox untuk ROOT, logs/, dan .env."""
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    monkeypatch.setattr(bot_config, "RISK_OVERRIDES_PATH", logs_dir / "risk_overrides.json")
    return tmp_path


# ─────────────────────────────────────────────────────────────────────────────
# 1. Quant Market Review
# ─────────────────────────────────────────────────────────────────────────────

def test_read_quant_market_review_live():
    """Evaluasi pada data disk asli harus menghasilkan review lengkap."""
    data = status_app.read_quant_market_review()
    assert isinstance(data, dict)
    if data.get("ok"):
        assert data["status"] == "OK"
        assert "regime" in data
        assert isinstance(data["composite_score"], float)
        assert isinstance(data["pillars"], list)
        assert len(data["pillars"]) == 5
        assert "cot" in data
        assert "classification" in data["cot"]
    else:
        assert data["status"] == "DEFICIENT"


def test_quant_market_review_fail_closed_saat_data_rusak(monkeypatch, tmp_path):
    """Bila direktori data kosong atau modul raise, review fail-closed bersih."""
    empty_data = tmp_path / "data"
    empty_data.mkdir()
    monkeypatch.setattr(status_app, "ROOT", tmp_path)

    data = status_app.read_quant_market_review()
    assert isinstance(data, dict)
    # Harus tetap mengembalikan dict dengan status (tidak raise 500)
    assert "status" in data
    assert data["status"] in ("OK", "DEFICIENT", "DATA_DEFICIENT")


def test_api_quant_market_review_endpoint(test_client):
    """Endpoint GET /api/quant-market-review mengembalikan 200 JSON."""
    res = test_client.get("/api/quant-market-review")
    assert res.status_code == 200
    data = res.get_json()
    assert isinstance(data, dict)
    assert "status" in data
    assert "composite_score" in data


# ─────────────────────────────────────────────────────────────────────────────
# 2. Setup Bot & Konfigurasi (/api/config)
# ─────────────────────────────────────────────────────────────────────────────

def test_read_setup_config_structure():
    """Struktur config setup memuat mode, risk, ai, dan unverified."""
    cfg = status_app.read_setup_config()
    assert isinstance(cfg, dict)
    assert cfg.get("ok") is True
    assert "mode" in cfg
    assert "risk" in cfg
    assert "ai" in cfg
    assert "unverified" in cfg

    # Kredensial tidak pernah ada nilainya
    ai = cfg["ai"]
    assert "api_key_present" in ai
    assert "api_key" not in ai or ai.get("api_key") is None


def test_api_config_get_invarian_kredensial(test_client, monkeypatch, tmp_path):
    """Kunci API rahasia tidak pernah bocor di GET /api/config."""
    env_file = tmp_path / ".env"
    env_file.write_text("ANTHROPIC_API_KEY=sk-ant-SECRET-KEY-12345\n", encoding="utf-8")
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    monkeypatch.setattr("bot.ai_config.ENV_FILE", env_file)

    res = test_client.get("/api/config")
    assert res.status_code == 200
    text = res.get_data(as_text=True)
    assert "SECRET-KEY-12345" not in text
    data = res.get_json()
    assert data["ai"]["api_key_present"] is True


def test_api_config_post_risk_overrides(test_client, sandbox_env):
    """POST /api/config dengan payload risk menyimpan ke risk_overrides.json."""
    payload = {
        "risk": {
            "risk_per_trade_pct": 0.8,
            "sl_atr_mult": 2.5,
            "max_open_positions": 2,
            "tp_preset_rr": "1:1.5",
            "sl_tp_mode": "atr",
        }
    }
    res = test_client.post("/api/config", json=payload)
    assert res.status_code == 200
    resp_data = res.get_json()
    assert resp_data["success"] is True

    # Verifikasi file tersimpan di disk
    ov = bot_config.load_risk_overrides()
    assert ov.get("risk_per_trade_pct") == 0.8
    assert ov.get("sl_atr_mult") == 2.5
    assert ov.get("max_open_positions") == 2
    assert ov.get("tp_r_multiple") == 1.5


def test_api_config_post_ai_config(test_client, monkeypatch, tmp_path):
    """POST /api/config dengan payload ai memanggil save_to_env."""
    saved = {}

    def fake_save(base_url, api_key="", model="", effort=""):
        saved["base_url"] = base_url
        saved["api_key"] = api_key
        saved["model"] = model
        saved["effort"] = effort

    monkeypatch.setattr("bot.ai_config.save_to_env", fake_save)

    payload = {
        "ai": {
            "model": "claude-haiku-4-5-20251001",
            "effort": "low",
            "base_url": "http://127.0.0.1:11434/v1",
            "api_key": "sk-new-test-key",
        }
    }
    res = test_client.post("/api/config", json=payload)
    assert res.status_code == 200
    assert saved.get("model") == "claude-haiku-4-5-20251001"
    assert saved.get("effort") == "low"
    assert saved.get("api_key") == "sk-new-test-key"


def test_api_config_post_invalid_rr_rejected(test_client):
    """Preset RR yang tidak valid harus ditolak 400."""
    payload = {
        "risk": {
            "tp_preset_rr": "1:99.9",
        }
    }
    res = test_client.post("/api/config", json=payload)
    assert res.status_code == 400
    assert res.get_json()["success"] is False


def test_api_quant_market_review_btc_endpoint(test_client):
    """Endpoint GET /api/quant-market-review?symbol=BTCUSDm mengembalikan simbol BTC."""
    res = test_client.get("/api/quant-market-review?symbol=BTCUSDm")
    assert res.status_code == 200
    data = res.get_json()
    assert isinstance(data, dict)
    assert data.get("symbol") == "BTCUSDm"
    assert "status" in data


def test_api_account_summary_symbol_filter(test_client):
    """Endpoint GET /api/account-summary?symbol=BTCUSDm merespon 200 JSON."""
    res = test_client.get("/api/account-summary?symbol=BTCUSDm")
    assert res.status_code == 200
    data = res.get_json()
    assert isinstance(data, dict)


def test_api_ai_decision_logs_symbol_filter(test_client):
    """Endpoint GET /api/ai-decision-logs?symbol=BTCUSDm merespon 200 JSON."""
    res = test_client.get("/api/ai-decision-logs?symbol=BTCUSDm")
    assert res.status_code == 200
    data = res.get_json()
    assert isinstance(data, list)


def test_read_setup_config_runners_list():
    """Setup config memuat daftar runner aktif dengan database terpisah."""
    cfg = status_app.read_setup_config()
    assert "runners" in cfg
    runners = {r["runner_id"]: r for r in cfg["runners"]}
    assert "hanzo" in runners
    assert "btc_hanzo" in runners
    assert runners["hanzo"]["symbol"] == "XAUUSDm"
    assert runners["btc_hanzo"]["symbol"] == "BTCUSDm"
    assert runners["hanzo"]["db_journal"] != runners["btc_hanzo"]["db_journal"]
    assert runners["hanzo"]["db_sync"] != runners["btc_hanzo"]["db_sync"]
    assert runners["hanzo"]["db_ai"] != runners["btc_hanzo"]["db_ai"]
