"""Uji unit untuk bot/ai_config.py + parser SSE bot/ai_advisor.py.

Menguji: resolusi satu jalur (env → .env → default), helper URL, is_9router,
save_to_env round-trip, dan parser respons SSE/JSON tambahan yang dipakai
semua pemakai AI (bug `Extra data` saat endpoint mengirim `data: [DONE]`).
Murni tanpa MT5/Flask.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from bot import ai_advisor, ai_config


def test_defaults_when_no_env(tmp_path, monkeypatch):
    # Env kosong + .env tak ada → bawaan proyek 9Router.
    for k in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY",
              "NINEROUTER_BASE_URL", "NINEROUTER_API_KEY",
              "AI_MODEL", "AI_REASONING_EFFORT"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(ai_config, "ENV_FILE", tmp_path / ".env.missing")
    monkeypatch.setattr(ai_config, "_read_env_file_text", lambda: {})
    assert ai_config.get_base_url() == ai_config.DEFAULT_BASE_URL
    assert ai_config.get_api_key() == ai_config.DEFAULT_API_KEY
    assert ai_config.get_model() == ai_config.DEFAULT_MODEL


def test_priority_os_environ_over_envfile(tmp_path, monkeypatch):
    # os.environ menang atas .env (GUI set live saat simpan).
    fake_env = tmp_path / ".env"
    fake_env.write_text(
        "ANTHROPIC_BASE_URL='https://.env-value/v1'\nAI_MODEL='claude-env-model'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ai_config, "ENV_FILE", fake_env)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://os-value/v1")
    assert ai_config.get_base_url() == "https://os-value/v1"
    monkeypatch.delenv("ANTHROPIC_BASE_URL")
    assert ai_config.get_base_url() == "https://.env-value/v1"
    assert ai_config.get_model() == "claude-env-model"


def test_chat_completions_url_normalization():
    cases = {
        "https://ct101-router9.tail5b81a0.ts.net/v1": "https://ct101-router9.tail5b81a0.ts.net/v1/chat/completions",
        "http://192.168.1.101:8080": "http://192.168.1.101:8080/v1/chat/completions",
        "https://api.anthropic.com/v1/messages": "https://api.anthropic.com/v1/messages",
        "http://host/v1/chat/completions": "http://host/v1/chat/completions",
    }
    for base, expected in cases.items():
        assert ai_config.chat_completions_url(base) == expected


def test_is_9router():
    assert ai_config.is_9router("https://ct101-router9.tail5b81a0.ts.net/v1") is True
    assert ai_config.is_9router("https://api.anthropic.com") is False
    assert ai_config.is_9router("http://192.168.1.101:8080/v1") is True


def test_save_to_env_roundtrip(tmp_path, monkeypatch):
    fake_env = tmp_path / ".env"
    monkeypatch.setattr(ai_config, "ENV_FILE", fake_env)

    ai_config.save_to_env(
        "https://ct101-router9.tail5b81a0.ts.net/v1",
        api_key="sk-test123",
        model="claude-sonnet-5",
        effort="medium",
    )
    assert ai_config.get_base_url() == "https://ct101-router9.tail5b81a0.ts.net/v1"
    assert ai_config.get_api_key() == "sk-test123"
    assert ai_config.get_model() == "claude-sonnet-5"
    # 9Router → NINEROUTER_* ikut tertulis.
    text = fake_env.read_text(encoding="utf-8")
    assert "NINEROUTER_BASE_URL" in text
    assert "NINEROUTER_API_KEY" in text

    # save_to_env menyetel os.environ live (termasuk NINEROUTER_API_KEY) dan
    # monkeypatch.delenv justru MENGEMBALIKAN nilainya saat teardown (bocor ke
    # tes berikutnya: api_key_present dashboard jadi True lintas urutan).
    # Pop fisik: variabel-variabel ini tidak ada sebelum tes dalam proses
    # clean, jadi menghapusnya aman.
    for v in ("NINEROUTER_API_KEY", "ANTHROPIC_API_KEY",
              "ANTHROPIC_BASE_URL", "NINEROUTER_BASE_URL", "AI_MODEL",
              "AI_REASONING_EFFORT"):
        os.environ.pop(v, None)


def test_parse_sse_or_json_plain_and_trailer():
    # JSON murni.
    assert ai_advisor._parse_sse_or_json(
        '{"choices":[{"message":{"content":"OK"}}]}'
    )["choices"][0]["message"]["content"] == "OK"
    # JSON + trailer data:[DONE] (bug yang diperbaiki).
    body = '{"id":"x","choices":[{"message":{"content":"Halo"}}]}data: [DONE]\n\ndata: [DONE]\n\n'
    assert ai_advisor._parse_sse_or_json(body)["choices"][0]["message"]["content"] == "Halo"
    # SSE satu frame delta → dinaikkan ke message.content (fix).
    sse = 'data: {"choices":[{"delta":{"content":"se"}}]}\n\ndata: [DONE]\n\n'
    assert ai_advisor._parse_sse_or_json(sse)["choices"][0]["message"]["content"] == "se"
    # Garbage → dict kosong (tidak crash).
    assert ai_advisor._parse_sse_or_json("not json") == {}


def test_parse_sse_multichunk_accumulates_delta_content():
    """Regresi bug produksi 9Router/CT101 stream default.

    Server selalu stream SSE ketika payload tidak berisi ``stream: false``.
    Body memuat 4 chunk: role-only, "S", "IAP-OK-42", finish. Parser lama
    ambil chunk-1 (role, konten kosong) → semua komentar AI live kosong.
    Parser baru: gabung delta.content lintas chunk → "SIAP-OK-42".
    """
    body = (
        'data: {"id":"a","object":"chat.completion.chunk","model":"claude9-opus-5",'
        '"choices":[{"index":0,"delta":{"role":"assistant"},"finish_reason":null}]}\n\n'
        'data: {"id":"a","object":"chat.completion.chunk","model":"claude9-opus-5",'
        '"choices":[{"index":0,"delta":{"content":"S"},"finish_reason":null}]}\n\n'
        'data: {"id":"a","object":"chat.completion.chunk","model":"claude9-opus-5",'
        '"choices":[{"index":0,"delta":{"content":"IAP-OK-42"},"finish_reason":null}]}\n\n'
        'data: {"id":"a","object":"chat.completion.chunk","model":"claude9-opus-5",'
        '"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
        'data: [DONE]\n\n'
    )
    parsed = ai_advisor._parse_sse_or_json(body)
    assert parsed["choices"][0]["message"]["content"] == "SIAP-OK-42"
    assert parsed["choices"][0]["finish_reason"] == "stop"
    # Metadata dari chunk pertama tetap terbawa untuk konsumen legacy.
    assert parsed["model"] == "claude9-opus-5"
    assert parsed["id"] == "a"


def test_call_ai_api_sends_stream_false(monkeypatch):
    """`_call_ai_api_for_commentary` harus kirim ``stream: false`` di payload.

    Tanpa flag ini 9Router/CT101 stream SSE dan (walau parser sekarang
    defensif) request pun tidak efisien. Verifikasi payload lewat monkeypatch
    ``urllib.request.urlopen`` tanpa jaringan.
    """
    from io import BytesIO
    import urllib.request as ureq

    captured: dict = {}

    class _FakeResp:
        def __init__(self, body: bytes):
            self._b = BytesIO(body)
        def read(self):
            return self._b.read()
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def _fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["body"] = json.loads(req.data.decode("utf-8"))
        captured["headers"] = dict(req.headers)
        return _FakeResp(
            b'{"choices":[{"message":{"role":"assistant","content":"HI"}}]}'
        )

    monkeypatch.setattr(ureq, "urlopen", _fake_urlopen)
    ok, text, src = ai_advisor._call_ai_api_for_commentary(
        prompt="hi", system_prompt="s", model="claude9-opus-5", timeout_sec=3,
    )
    assert ok is True
    assert text == "HI"
    assert captured["body"]["stream"] is False
    assert captured["body"]["model"] == "claude9-opus-5"


def test_env_file_definition_same_as_module():
    """ai_config.ENV_FILE harus sama dengan file yang di-scan ai_advisor lama."""
    # Konsistensi pendefinisian — .env root proyek, bukan yang lain.
    assert isinstance(ai_config.ENV_FILE, Path)
    assert ai_config.ENV_FILE.name == ".env"