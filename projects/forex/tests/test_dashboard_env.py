"""Dashboard tidak boleh membocorkan kredensial.

Aturan arsitektur #8: kredensial tidak pernah masuk kode atau git. Dashboard
adalah jalur kebocoran yang paling mudah terlewat -- ia membaca `.env` dan
mengubah isinya jadi HTML. Uji ini mengunci perilakunya sebagai allowlist:
kunci baru yang ditambahkan ke `.env` di kemudian hari otomatis TIDAK terbaca,
sehingga menambah kredensial tidak bisa tanpa sengaja menampilkannya.
"""

from __future__ import annotations

import pytest

from dashboard import status_app

FIELD_YANG_BOLEH_TAMPIL = {"exists", "login", "server", "account_type", "api_keys"}

ENV_PALSU = """\
MT5_LOGIN=12345678
MT5_PASSWORD=rahasia-sekali-jangan-tampil
MT5_SERVER=Broker-Demo01
MT5_ACCOUNT_TYPE=demo
ALPHAVANTAGE_API_KEY=KUNCI-ALPHA-RAHASIA
NASDAQ_DATA_LINK_API_KEY=KUNCI-NASDAQ-RAHASIA
NINEROUTER_API_KEY=KUNCI-ROUTER-RAHASIA
KUNCI_BARU_YANG_BELUM_DIKENAL=NILAI-BARU-RAHASIA
"""

RAHASIA = (
    "rahasia-sekali-jangan-tampil",
    "KUNCI-ALPHA-RAHASIA",
    "KUNCI-NASDAQ-RAHASIA",
    "KUNCI-ROUTER-RAHASIA",
    "NILAI-BARU-RAHASIA",
)

# Diturunkan dari allowlist, bukan disalin: menambah kunci ke API_KEY_NAMES
# tanpa menambahkannya ke ENV_PALSU akan membuat tes gagal (present=False),
# jadi kunci baru tetap wajib melewati uji kebocoran di atas.
LABEL_YANG_DIHARAPKAN = [label for _, label in status_app.API_KEY_NAMES]


@pytest.fixture
def env_palsu(tmp_path, monkeypatch):
    """Arahkan ROOT dashboard ke .env sementara, jangan sentuh .env sungguhan."""
    (tmp_path / ".env").write_text(ENV_PALSU, encoding="utf-8")
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    return tmp_path


def test_hanya_field_yang_diizinkan_yang_dikembalikan(env_palsu):
    assert set(status_app.read_env_public()) == FIELD_YANG_BOLEH_TAMPIL


def test_password_dan_nilai_kunci_api_tidak_pernah_ikut(env_palsu):
    data = status_app.read_env_public()
    teks = repr(data)
    for rahasia in RAHASIA:
        assert rahasia not in teks, f"{rahasia!r} bocor lewat read_env_public()"


def test_kunci_api_dilaporkan_sebagai_boolean_saja(env_palsu):
    keys = status_app.read_env_public()["api_keys"]
    assert [k["label"] for k in keys] == LABEL_YANG_DIHARAPKAN
    for k in keys:
        assert set(k) == {"label", "present"}
        assert k["present"] is True


def test_kunci_kosong_dilaporkan_belum_ada(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "MT5_LOGIN=1\nALPHAVANTAGE_API_KEY=\n", encoding="utf-8"
    )
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    keys = {k["label"]: k["present"] for k in status_app.read_env_public()["api_keys"]}
    assert keys == {label: False for label in LABEL_YANG_DIHARAPKAN}


def test_env_tidak_ada_tidak_membuat_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    data = status_app.read_env_public()
    assert data["exists"] is False
    assert all(k["present"] is False for k in data["api_keys"])


def test_konfig_agent_tidak_pernah_memuat_nilai_kunci(tmp_path, monkeypatch):
    """`read_agent_config()` membaca .env untuk base URL — jalur itu harus
    dibuktikan tidak ikut membawa nilai kunci. Base URL bukan rahasia; kunci
    hanya boleh muncul sebagai boolean."""
    (tmp_path / ".env").write_text(
        "NINEROUTER_BASE_URL=https://contoh.invalid/v1\n"
        "NINEROUTER_API_KEY=KUNCI-ROUTER-RAHASIA\n"
        "ANTHROPIC_API_KEY=KUNCI-ANTHROPIC-RAHASIA\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    for nama in ("NINEROUTER_API_KEY", "ANTHROPIC_API_KEY",
                 "NINEROUTER_BASE_URL", "ANTHROPIC_BASE_URL"):
        monkeypatch.delenv(nama, raising=False)

    cfg = status_app.read_agent_config()
    teks = repr(cfg)
    assert "KUNCI-ROUTER-RAHASIA" not in teks
    assert "KUNCI-ANTHROPIC-RAHASIA" not in teks
    assert cfg["router_key_present"] is True
    assert cfg["api_key_present"] is True
    # Base URL memang ditampilkan — itu titik pakainya.
    assert cfg["router_url"] == "https://contoh.invalid/v1"
    assert cfg["default_base_url"] == "https://contoh.invalid/v1"
    assert cfg["router_is_default"] is True


def test_anthropic_base_url_menang_atas_router(tmp_path, monkeypatch):
    """Bawaan boleh ditimpa: kalau pengguna menyetel endpoint sendiri, itu yang
    dipakai. Ini yang membedakan 'setup bawaan' dari 'endpoint terkunci'."""
    (tmp_path / ".env").write_text(
        "NINEROUTER_BASE_URL=https://router.invalid/v1\n"
        "ANTHROPIC_BASE_URL=https://punya-sendiri.invalid/v1\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    for nama in ("NINEROUTER_BASE_URL", "ANTHROPIC_BASE_URL"):
        monkeypatch.delenv(nama, raising=False)

    cfg = status_app.read_agent_config()
    assert cfg["default_base_url"] == "https://punya-sendiri.invalid/v1"
    assert cfg["router_is_default"] is False


def test_base_url_sama_tetap_dihitung_sebagai_router(tmp_path, monkeypatch):
    """Regresi: `ANTHROPIC_BASE_URL` yang berisi URL router yang SAMA bukan
    penimpaan. Versi pertama membandingkan asal-usul variabel, bukan nilainya,
    sehingga endpoint yang identik dilaporkan 'bukan bawaan'."""
    sama = "https://router.invalid/v1"
    (tmp_path / ".env").write_text(
        f"NINEROUTER_BASE_URL={sama}\nANTHROPIC_BASE_URL={sama}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    for nama in ("NINEROUTER_BASE_URL", "ANTHROPIC_BASE_URL"):
        monkeypatch.delenv(nama, raising=False)

    cfg = status_app.read_agent_config()
    assert cfg["default_base_url"] == sama
    assert cfg["router_is_default"] is True


def test_field_yang_boleh_tampil_memang_hanya_yang_tidak_sensitif():
    """Penjaga terhadap perluasan diam-diam: menambah field baru ke allowlist di
    atas harus jadi keputusan sadar dengan uji ini ikut diubah."""
    assert "password" not in " ".join(FIELD_YANG_BOLEH_TAMPIL).lower()
    assert not any("key" in f.lower() and f != "api_keys" for f in FIELD_YANG_BOLEH_TAMPIL)
