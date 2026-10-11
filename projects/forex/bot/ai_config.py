"""AI endpoint & model: SATU jalur konfigurasi untuk semua pemakai AI.

Seluruh konsumen LLM (AI advisor, AI repairman, health monitor, plan AI news,
ping GUI) memakai ``ai_config`` sebagai sumber tunggal `base_url`/`api_key`/
`model` — tidak ada lagi yang membaca `.env` / `os.environ` sendiri-sendiri,
hingga tidak ada duplikat yang bisa menyimpang antar-proses.

Prioritas nilai (konsisten memakai pakai `AI_MODEL` / `AI_REASONING_EFFORT`):
  1. variabel lingkungan proses (``os.environ``) — GUI set live saat simpan;
  2. file ``.env`` di root proyek (baca langsung tiap panggilan, tanpa cache,
     sehingga thread yang sudah berjalan ikut memakai nilai terbaru);
  3. bawaan proyek (9Router CT101 lokal / gateway).

Alamat resolusi tetap sama dengan versi lama ``ai_advisor._load_env_val``:
``ANTHROPIC_BASE_URL`` (atau ``NINEROUTER_BASE_URL``) + ``ANTHROPIC_API_KEY``
(atau ``NINEROUTER_API_KEY``) sebagai fallback → untuk `9Router` path
tailnet/`.ts.net`, tanam juga key ke `NINEROUTER_*`.

Murni stdlib (os / pathlib), tidak impor MT5/Flask — aman untuk semua exe.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

# Bawaan proyek bila tidak ada config sama sekali.
DEFAULT_MODEL = "claude-opus-5"
DEFAULT_BASE_URL = "http://192.168.1.101:8080/v1"
DEFAULT_API_KEY = "ct101-default"

# Kunci env yang dibaca. Urutan penting: ANTHROPIC dulu (paling eksplisit),
# lalu NINEROUTER (bawaan proyek 9Router).
_PRIORITY_KEYS = (
    ("base_url", ("ANTHROPIC_BASE_URL", "NINEROUTER_BASE_URL")),
    ("api_key", ("ANTHROPIC_API_KEY", "NINEROUTER_API_KEY")),
    ("model", ("AI_MODEL",)),
    ("effort", ("AI_REASONING_EFFORT",)),
)


def _read_env_file_text() -> dict[str, str]:
    """Baca `.env` root proyek jadi dict (baris `key=value`, komentar di-skip)."""
    out: dict[str, str] = {}
    if not ENV_FILE.exists():
        return out
    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            try:
                k, v = line.split("=", 1)
            except ValueError:
                continue
            out[k.strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    return out


def _value(key: str, default: str = "") -> str:
    """Prioritas: os.environ → `.env` → default."""
    val = os.environ.get(key, "").strip()
    if val:
        return val
    return _read_env_file_text().get(key, default).strip()


def get_base_url() -> str:
    """Base URL endpoint AI (tanpa trailing slash)."""
    return _value("ANTHROPIC_BASE_URL") or _value("NINEROUTER_BASE_URL", DEFAULT_BASE_URL)


def get_api_key() -> str:
    """API key untuk base_url di atas."""
    return _value("ANTHROPIC_API_KEY") or _value("NINEROUTER_API_KEY", DEFAULT_API_KEY)


def get_model() -> str:
    """Model default (nilai dari `AI_MODEL`, tidak boleh kosong)."""
    return _value("AI_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL


def get_effort() -> str:
    """Beban penalaran (`AI_REASONING_EFFORT`), boleh kosong."""

    return _value("AI_REASONING_EFFORT", "")


def chat_completions_url(base_url: str | None = None) -> str:
    """Sulap base_url jadi URL `POST /chat/completions` (OpenAI-compatible).

    Bila URL sudah berakhiran `/chat/completions` atau `/messages` biarkan apa
    adanya; bila memuat segmen `/v1` tambahkan `/chat/completions`; bila tidak
    ada keduanya, tambahkan `/v1/chat/completions`.
    """
    u = (base_url or get_base_url()).rstrip("/")
    if u.endswith("/chat/completions") or u.endswith("/messages"):
        return u
    return f"{u}/chat/completions" if "/v1" in u else f"{u}/v1/chat/completions"


def is_9router(url: str | None = None) -> bool:
    """Apakah base_url menunjuk 9Router CT101 (tailnet/lokal)?"""

    u = (url or get_base_url()).lower()
    return "192.168.1.101" in u or "ct101-router9" in u or "9router" in u or ".ts.net" in u


def resolve_all() -> dict:
    """Ringkasan config yang dipakai semua AI — untuk tampilan debug/ping."""
    base_url = get_base_url()
    return {
        "base_url": base_url,
        "api_key": get_api_key(),
        "model": get_model(),
        "effort": get_effort(),
        "chat_completions_url": chat_completions_url(base_url),
        "is_9router": is_9router(base_url),
        "env_file": str(ENV_FILE),
    }


def save_to_env(
    base_url: str,
    api_key: str = "",
    model: str = DEFAULT_MODEL,
    *,
    effort: str = "",
) -> None:
    """Tulis base_url/key/model/effort ke `.env` + set `os.environ` live.

    Konsumen yang sama seperti read: `ANTHROPIC_*` selalu; saat `is_9router`
    juga `NINEROUTER_*`. Lebih aman daripada duplikasi di GUI.
    """
    from dotenv import set_key  # lazy — jarang dipakai, hindari eager .venv deps

    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not ENV_FILE.exists():
        ENV_FILE.write_text("# HANZTRADE Configuration\n", encoding="utf-8")

    set_key(str(ENV_FILE), "ANTHROPIC_BASE_URL", base_url)
    set_key(str(ENV_FILE), "AI_MODEL", model)
    if effort:
        set_key(str(ENV_FILE), "AI_REASONING_EFFORT", effort)

    router = is_9router(base_url)
    if router:
        set_key(str(ENV_FILE), "NINEROUTER_BASE_URL", base_url)
    if api_key:
        set_key(str(ENV_FILE), "ANTHROPIC_API_KEY", api_key)
        if router:
            set_key(str(ENV_FILE), "NINEROUTER_API_KEY", api_key)

    os.environ["ANTHROPIC_BASE_URL"] = base_url
    os.environ["AI_MODEL"] = model
    if effort:
        os.environ["AI_REASONING_EFFORT"] = effort
    if api_key:
        os.environ["ANTHROPIC_API_KEY"] = api_key
        if router:
            os.environ["NINEROUTER_API_KEY"] = api_key