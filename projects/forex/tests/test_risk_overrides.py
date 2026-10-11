"""Uji get_effective_risk_config: penerapan override logs/risk_overrides.json.

Menguji pintu masuk GUI/grid → RiskConfig efektif: RR preset string ("1:0.5"),
trailing dict (parsial), dan mode opsional % SL/TP (sl_tp_mode/sl_pct/tp_pct).
RISK_OVERRIDES_PATH di-monkeypatch ke tmp_path supaya tidak menyentuh file
override aktif milik user.
"""

from __future__ import annotations

import pytest

import bot.config as config_mod
from bot.config import get_effective_risk_config, save_risk_overrides
from bot.trailing import TrailingConfig


@pytest.fixture
def isolated_overrides(tmp_path, monkeypatch):
    path = tmp_path / "risk_overrides.json"
    monkeypatch.setattr(config_mod, "RISK_OVERRIDES_PATH", path)
    return path


def _set_overrides(path, data):
    ok, msg = save_risk_overrides(data)
    assert ok, msg


def test_rr_string_preset_parsed_through_override(isolated_overrides):
    _set_overrides(isolated_overrides, {
        "global": {"tp_r_multiple": "1:0.5"},
    })
    cfg = get_effective_risk_config(runner_id=None)
    assert cfg.tp_r_multiple == pytest.approx(0.5)


def test_rr_preset_per_runner_beats_global(isolated_overrides):
    _set_overrides(isolated_overrides, {
        "global": {"tp_r_multiple": "1:2.0"},
        "runners": {"scalping_pola": {"tp_r_multiple": "1:3.0"}},
    })
    cfg_global = get_effective_risk_config(runner_id="day_trading_weighted")
    cfg_local = get_effective_risk_config(runner_id="scalping_pola")
    assert cfg_global.tp_r_multiple == pytest.approx(2.0)
    assert cfg_local.tp_r_multiple == pytest.approx(3.0)


def test_sl_tp_percent_mode_and_pcts_override(isolated_overrides):
    _set_overrides(isolated_overrides, {
        "global": {"sl_tp_mode": "percent", "sl_pct": 0.0015, "tp_pct": 0.0030},
    })
    cfg = get_effective_risk_config()
    assert cfg.sl_tp_mode == "percent"
    assert cfg.sl_pct == pytest.approx(0.0015)
    assert cfg.tp_pct == pytest.approx(0.0030)


def test_sl_tp_mode_invalid_ignored_keeps_default(isolated_overrides):
    _set_overrides(isolated_overrides, {
        "global": {"sl_tp_mode": "sembarang"},
    })
    cfg = get_effective_risk_config()
    assert cfg.sl_tp_mode == "atr"


def test_trailing_dict_partial_override(isolated_overrides):
    base = TrailingConfig(stages_pct=(20.0, 40.0, 60.0, 80.0))
    _set_overrides(isolated_overrides, {
        "global": {"trailing": {"trail_buffer_units": 1.5}},
    })
    cfg = get_effective_risk_config(base=config_mod.RiskConfig(trailing=base))
    assert cfg.trailing.enabled is True
    assert cfg.trailing.trail_buffer_units == pytest.approx(1.5)
    assert cfg.trailing.stages_pct == base.stages_pct


def test_trailing_null_disables(isolated_overrides):
    _set_overrides(isolated_overrides, {"global": {"trailing": None}})
    cfg = get_effective_risk_config()
    assert cfg.trailing.enabled is False


def test_no_override_file_returns_base(isolated_overrides):
    cfg = get_effective_risk_config()
    assert cfg.tp_r_multiple == pytest.approx(2.0)
    assert cfg.sl_tp_mode == "atr"
    assert cfg.trailing.enabled is True