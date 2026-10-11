"""Panel baru dashboard: hasil preset, monitor proses, dan konfigurasi agent.

Dua invarian yang dikunci di sini, keduanya sudah pernah menghukum proyek ini
dalam bentuk lain:

1. **File belum ada != nol baris.** Reader mengembalikan `None` saat file tidak
   ada dan `[]`/dict berisi saat file ada tapi kosong. Memetakan keduanya ke
   nilai yang sama persis pola yang membuat 48 kegagalan SSL terbaca sebagai
   "0 tick" di v0.19.
2. **Panel agent tidak boleh membocorkan kredensial.** `read_agent_config()`
   membaca `.env` seperti `read_env_public()`, jadi ia tunduk pada aturan yang
   sama: hanya boolean, tidak pernah nilainya.
"""

from __future__ import annotations

import pytest

from dashboard import status_app


@pytest.fixture
def root_kosong(tmp_path, monkeypatch):
    (tmp_path / "reports").mkdir()
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    return tmp_path


# --------------------------------------------------------------------------
# 1. None vs kosong
# --------------------------------------------------------------------------

def test_reader_preset_mengembalikan_none_bila_file_belum_ada(root_kosong):
    assert status_app.read_preset_backtest() is None
    assert status_app.read_preset_weekday() is None
    assert status_app.read_preset_news() is None
    assert status_app.read_news_feed() is None
    assert status_app.read_calendar_upcoming() is None


def test_file_ada_tapi_kosong_tidak_dilaporkan_sebagai_belum_ada(root_kosong):
    """Header saja, nol baris data -- itu 'sudah dijalankan, nihil hasil'."""
    (root_kosong / "reports" / "preset_weekday.csv").write_text(
        "preset,mode,weekday,n_trades,total_pnl,avg_pnl,win_rate_pct,profit_factor\n",
        encoding="utf-8",
    )
    hasil = status_app.read_preset_weekday()
    assert hasil is not None, "file ada tapi dilaporkan seolah belum dijalankan"
    assert hasil["rows"] == []
    assert hasil["grouped"] == {}

    (root_kosong / "data").mkdir(exist_ok=True)
    (root_kosong / "data" / "news_analysis.csv").write_text(
        "article_id,title,url,provider,published_at,editors_pick,summary\n",
        encoding="utf-8",
    )
    news = status_app.read_news_feed()
    assert news is not None, "file news ada tapi dilaporkan seolah belum ada"
    assert news["total"] == 0
    assert news["terbaru"] == []
    assert news["per_tahun"] == []

    (root_kosong / "data" / "calendar_investing.csv").write_text(
        "released_at,event_id,event_name,currency,impact,actual,forecast,previous\n",
        encoding="latin-1",
    )
    cal = status_app.read_calendar_upcoming()
    assert cal is not None, "file kalender ada tapi dilaporkan seolah belum ada"
    assert cal["total"] == 0
    assert cal["mendatang"] == []


def test_reader_news_feed_menangani_tanggal_dan_penerbit(root_kosong):
    (root_kosong / "data").mkdir(exist_ok=True)
    csv_text = (
        "article_id,title,url,provider,published_at,editors_pick,summary\n"
        "1,Gold Rallies,https://x.com,ORBEX,2026-09-08 10:00:00,1,Summary 1\n"
        "2,Gold Slumps,https://y.com,Octa,2025-05-01 12:00:00,0,Summary 2\n"
        "3,No Date,https://z.com,ORBEX,,0,Summary 3\n"
    )
    (root_kosong / "data" / "news_analysis.csv").write_text(csv_text, encoding="utf-8")
    news = status_app.read_news_feed(n=2)
    assert news is not None
    assert news["total"] == 3
    assert len(news["terbaru"]) == 2
    assert news["rentang"] == ("2025-05-01", "2026-09-08")
    assert news["n_tanpa_tanggal"] == 1
    assert news["per_tahun"] == [("2025", 1), ("2026", 1)]
    assert news["penerbit"][0] == ("ORBEX", 2)


# --------------------------------------------------------------------------
# 2. Pengelompokan & penandaan Sharpe tertinggi
# --------------------------------------------------------------------------

CSV_PRESET = """\
preset,mode,timeframes,w_tech,w_fund,n_trades,return_pct,max_dd_pct,dd_p95_mc,\
win_rate_pct,profit_factor,sharpe,permutation_p,significant
day_trading,veto_only,M15-H4,0.7,0.3,100,-5.0,20.0,25.0,33.0,0.90,-0.40,0.6000,False
day_trading,gate,M15-H4,0.7,0.3,90,3.0,10.0,12.0,35.0,1.05,0.80,0.2000,False
swing,veto_only,H4-D1,0.6,0.4,40,12.0,8.0,9.0,40.0,1.30,1.60,0.0300,True
"""


@pytest.fixture
def root_berisi(root_kosong):
    (root_kosong / "reports" / "preset_backtest.csv").write_text(
        CSV_PRESET, encoding="utf-8")
    return root_kosong


def test_dikelompokkan_per_preset(root_berisi):
    hasil = status_app.read_preset_backtest()
    assert set(hasil["per_preset"]) == {"day_trading", "swing"}
    assert len(hasil["per_preset"]["day_trading"]) == 2


def test_mode_sharpe_tertinggi_ditandai_per_preset(root_berisi):
    """Penandaan ini murni visual -- tapi kalau salah preset, ia menandai
    pemenang yang tidak pernah menang."""
    best = status_app.read_preset_backtest()["best_sharpe_mode"]
    assert best == {"day_trading": "gate", "swing": "veto_only"}


def test_sharpe_tidak_terbaca_tidak_membuat_crash(root_kosong):
    (root_kosong / "reports" / "preset_backtest.csv").write_text(
        "preset,mode,sharpe\nday_trading,gate,nan\n", encoding="utf-8")
    hasil = status_app.read_preset_backtest()
    assert hasil is not None
    assert len(hasil["rows"]) == 1


# --------------------------------------------------------------------------
# 3. Monitor proses
# --------------------------------------------------------------------------

def test_log_tidak_ada_dilaporkan_apa_adanya(root_kosong, monkeypatch):
    monkeypatch.setattr(status_app, "_script_is_running", lambda _: False)
    out = status_app.read_run_log("preset_backtest_run.log")
    assert out["exists"] is False
    assert out["lines"] == []
    assert out["mtime"] is None


def test_status_hidup_tidak_disimpulkan_dari_umur_file(root_kosong, monkeypatch):
    """Log baru ditulis tapi prosesnya mati -> harus tetap `running=False`."""
    (root_kosong / "reports" / "preset_backtest_run.log").write_text(
        "baris a\nbaris b\n", encoding="utf-8")
    monkeypatch.setattr(status_app, "_script_is_running", lambda _: False)
    out = status_app.read_run_log("preset_backtest_run.log")
    assert out["exists"] is True
    assert out["lines"] == ["baris a", "baris b"]
    assert out["running"] is False


def test_ekor_log_dibatasi_n_baris(root_kosong, monkeypatch):
    (root_kosong / "reports" / "preset_backtest_run.log").write_text(
        "\n".join(str(i) for i in range(500)), encoding="utf-8")
    monkeypatch.setattr(status_app, "_script_is_running", lambda _: True)
    out = status_app.read_run_log("preset_backtest_run.log", n_lines=10)
    assert out["lines"] == [str(i) for i in range(490, 500)]
    assert out["running"] is True


# --------------------------------------------------------------------------
# 4. Konfigurasi agent -- kredensial
# --------------------------------------------------------------------------

def test_nilai_kunci_anthropic_tidak_pernah_ikut(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "ANTHROPIC_API_KEY=sk-ant-RAHASIA-JANGAN-TAMPIL\n"
        "MT5_PASSWORD=rahasia-juga\n", encoding="utf-8")
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    cfg = status_app.read_agent_config()
    teks = repr(cfg)
    assert "sk-ant-RAHASIA-JANGAN-TAMPIL" not in teks
    assert "rahasia-juga" not in teks
    assert cfg["api_key_present"] is True


def test_kunci_kosong_dilaporkan_belum_ada(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=\n", encoding="utf-8")
    monkeypatch.setattr(status_app, "ROOT", tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert status_app.read_agent_config()["api_key_present"] is False


def test_model_bawaan_ada_di_daftar_dan_tanpa_akhiran_tanggal():
    """`claude-opus-5` adalah string persis; menambahkan akhiran tanggal
    menghasilkan 404 pada model keluarga ini."""
    cfg = status_app.read_agent_config()
    ids = [m["id"] for m in cfg["models"]]
    assert cfg["default_model"] in ids
    for mid in ids:
        assert not mid[-8:].isdigit(), f"{mid} tampak memakai akhiran tanggal"


def test_setiap_model_punya_minimum_penalaran_yang_sah():
    cfg = status_app.read_agent_config()
    for m in cfg["models"]:
        assert m["min_effort"] in cfg["efforts"], m["id"]


def test_setiap_model_menyatakan_bentuk_thinking_nya():
    """Dipakai cuplikan kode di dashboard untuk memilih antara
    `{"type":"adaptive"}` dan `budget_tokens`. Bentuk yang salah ditolak API
    dengan 400 -- galat yang mudah dikira salah kredensial."""
    for m in status_app.read_agent_config()["models"]:
        assert isinstance(m.get("adaptive"), bool), m["id"]
        assert ("budget_tokens" in m["thinking"]) is (not m["adaptive"]), m["id"]
