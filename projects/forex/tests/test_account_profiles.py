"""Profil akun MT5 (bot/account_profiles.py) — murni, tanpa MT5.

Mengunci rencana v4 (keputusan pemilik):
- Prasetel standar = dolar nominal; cent mengganti skala sen dolar.
- skala cent: swap/slippage/komisi ÷100, contract/tick TIDAK diskalakan.
- Estimator PnL / ambang ekuitas pada akun cent ~10x lebih kecil.
- `reports/account_profile.json` yang diedit pengguna ikut terbaca.
- Profil cent yang belum dikalibrasi memblokir live lewat unverified().
- build_spec_cost: profil standard IDENTIK dgn literal proyek (proof backtest
  tidak berubah); profil cent diskalakan hanya pada komponen biaya.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bot import account_profiles as ap
from bot.algo_status import equity_floor, read_algo_status
from bot.config import Config
from backtest.engine import CostModel
from backtest.oos_data import COST, SPEC, build_spec_cost
from bot.risk import SymbolSpec


# ── fixture: profil pengguna back-up/tulis sementara ──────────────────────────
@pytest.fixture(autouse=True)
def _isolate_user_profile(monkeypatch, tmp_path):
    """Jangan menimpa reports/account_profile.json pengguna selama tes."""
    fake = tmp_path / "account_profile.json"
    monkeypatch.setattr(ap, "USER_PROFILE_PATH", fake)
    monkeypatch.setattr(ap, "REPORTS_DIR", tmp_path)
    yield fake


def _with_os_env(account_type):
    prev = os.environ.get("MT5_ACCOUNT_TYPE")
    os.environ["MT5_ACCOUNT_TYPE"] = account_type
    yield
    if prev is None:
        os.environ.pop("MT5_ACCOUNT_TYPE", None)
    else:
        os.environ["MT5_ACCOUNT_TYPE"] = prev


# ── prasetel + klaim broker ───────────────────────────────────────────────────
def test_profil_default_standard_membawa_klaim_broker():
    p = ap.profile("standard")
    assert p.is_cent is False
    assert p.price_unit_value_per_lot == 100.0
    # Klaim broker (keputusan pemilik): spread min 0,2 pip, komisi 0, leverage 1:2..1:∞
    assert p.spread_min_points == 0.2
    assert p.commission_per_lot == 0.0
    assert 2 in p.leverage_options
    assert 2000 in p.leverage_options
    assert None in p.leverage_options        # 1:tanpa batas
    assert p.spread_default_points == 0.26   # p95 terukur, BUKAN diganti klaim


def test_profil_cent_mengunci_nilai_wajib_sebagai_none():
    p = ap.profile("cent")
    assert p.is_cent is True
    assert p.price_unit_value_per_lot is None   # wajib kalibrasi
    assert p.swap_per_lot_day is None
    assert p.scale == 0.01
    assert p.calibrated is False                # belum siap live


# ── override pengguna di baca ─────────────────────────────────────────────────
def test_override_pengguna_terbaca(tmp_path, monkeypatch):
    blob = {
        "account_type": "standard",
        "profiles": {
            "standard": {
                "price_unit_value_per_lot": 110.0,
                "spread_min_points": 0.3,
                "commission_per_lot": 7.0,
            }
        },
    }
    (tmp_path / "account_profile.json").write_text(
        __import__("json").dumps(blob), encoding="utf-8")
    assert ap.read_user_profile()["account_type"] == "standard"
    p = ap.profile("standard")
    assert p.price_unit_value_per_lot == 110.0
    assert p.spread_min_points == 0.3
    assert p.commission_per_lot == 7.0
    assert p.spread_default_points == 0.26  # tak disebut override -> prasetel


# ── skala cent: swap/slippage/komisi ÷100, contract/tick tetap ────────────────
def test_build_spec_cost_standard_identik_dengan_literal():
    spec, cost = build_spec_cost("standard")
    assert spec == SPEC
    assert cost == COST


def test_build_spec_cost_cent_menskala_biaya_bukan_kontrak():
    spec, cost = build_spec_cost("cent")
    assert spec == SPEC                       # contract/tick/tick TIDAK diskalakan
    assert cost.spread_points == COST.spread_points      # spread nominal harga
    assert cost.slippage_points == pytest.approx(COST.slippage_points * 0.01)
    assert cost.commission_per_lot == pytest.approx(COST.commission_per_lot * 0.01)
    assert cost.swap_long_per_lot_day == pytest.approx(COST.swap_long_per_lot_day * 0.01)
    assert cost.swap_short_per_lot_day == pytest.approx(COST.swap_short_per_lot_day * 0.01)


# ── estimator PnL lintas akun ─────────────────────────────────────────────────
def test_estimator_rr_metrics_pakai_price_unit_profil():
    from bot import account_sync

    base = dict(price_open=2500.0, price_current=2500.0, sl=2490.0, tp=2530.0, volume=0.10)
    std = account_sync.compute_position_rr_metrics(
        "long", price_unit_value=100.0, **base)
    cent = account_sync.compute_position_rr_metrics(
        "long", price_unit_value=10.0, **base)
    # jarak SL 10,0 harga x PUV x 0,10 lot
    assert std["est_sl_loss"] == pytest.approx(10.0 * 100.0 * 0.10)
    assert cent["est_sl_loss"] == pytest.approx(10.0 * 10.0 * 0.10)
    assert cent["est_sl_loss"] == pytest.approx(std["est_sl_loss"] / 10.0)


def test_equity_floor_akun_cent_turun_10x():
    lo_std = equity_floor(2.0, 0.5, 0.01, 100.0, 5.0)
    lo_cent = equity_floor(2.0, 0.5, 0.01, 10.0, 5.0)
    assert abs(lo_std - 2000.0) < 1e-6
    assert lo_cent == pytest.approx(lo_std / 10.0)


# ── gate live: cent belum kalibrasi memblokir ─────────────────────────────────
def test_gate_unverified_profil_cent_belum_kalibrasi():
    # standard: profil tidak pernah memblokir
    std = Config(account_type="standard")
    assert not any("account_profile" in item for item in std.unverified())
    # cent belum kalibrasi -> wajib ada di daftar penahan live
    cen = Config(account_type="cent")
    assert any("account_profile 'cent'" in item for item in cen.unverified())
    # cent TERKALIBRASI -> tak lagi diblokir olch profil
    ap.write_profile("cent", {
        "price_unit_value_per_lot": 10.0, "swap_per_lot_day": 0.0})
    assert ap.is_calibrated("cent") is True
    cen2 = Config(account_type="cent")
    assert not any("account_profile 'cent'" in item for item in cen2.unverified())


# ── write_profile atomik ──────────────────────────────────────────────────────
def test_write_profile_menjaga_profil_lain():
    ap.write_profile("standard", {"commission_per_lot": 9.0})
    cent = ap.profile("cent")
    assert cent.commission_per_lot == 0.0   # standard tidak merusak cent
    assert ap.profile("standard").commission_per_lot == 9.0