from datetime import datetime, timezone

from src.quant.safeguard_policy import PolicyLimits, SafeguardPolicy


def _event(now: float, **overrides):
    event = {
        "mode": "paper",
        "kind": "lp",
        "expected_net_return_pct": 2.0,
        "total_cost_pct": 0.5,
        "confidence": 0.85,
        "slippage_pct": 0.2,
        "price_impact_pct": 0.2,
        "il_pct_7d": 0.5,
        "pool_exposure_pct": 4.0,
        "total_lp_exposure_pct": 19.0,
        "daily_drawdown_pct": 0.5,
        "simulation_ok": True,
        "volatility_class": "stable",
        "prices": [
            {"source": "onchain", "price": 100.0, "timestamp": now - 2},
            {"source": "oracle", "price": 100.2, "timestamp": now - 4},
        ],
    }
    event.update(overrides)
    return event


def test_qualifying_paper_event_is_eligible():
    now = datetime.now(timezone.utc).timestamp()
    result = SafeguardPolicy().evaluate(_event(now), now=now)

    assert result.eligible is True
    assert result.reasons == []
    assert result.risk_tier == "low"
    assert result.max_allocation_pct == 5.0


def test_net_return_must_cover_cost_margin():
    now = datetime.now(timezone.utc).timestamp()
    result = SafeguardPolicy().evaluate(
        _event(now, expected_net_return_pct=0.8), now=now
    )

    assert result.eligible is False
    assert "net_return_below_cost_margin" in result.reasons


def test_hard_limits_block_event():
    now = datetime.now(timezone.utc).timestamp()
    result = SafeguardPolicy().evaluate(
        _event(
            now,
            il_pct_7d=1.1,
            pool_exposure_pct=5.1,
            total_lp_exposure_pct=20.1,
            daily_drawdown_pct=1.1,
        ),
        now=now,
    )

    assert result.eligible is False
    assert {
        "il_limit_exceeded",
        "pool_exposure_limit_exceeded",
        "total_lp_exposure_limit_exceeded",
        "daily_drawdown_limit_exceeded",
    }.issubset(result.reasons)


def test_stale_or_divergent_prices_block_event():
    now = datetime.now(timezone.utc).timestamp()
    result = SafeguardPolicy().evaluate(
        _event(
            now,
            prices=[
                {"source": "onchain", "price": 100.0, "timestamp": now - 31},
                {"source": "oracle", "price": 103.0, "timestamp": now - 2},
            ],
        ),
        now=now,
    )

    assert result.eligible is False
    assert "price_data_stale" in result.reasons
    assert "price_sources_diverge" in result.reasons


def test_failed_simulation_blocks_event():
    now = datetime.now(timezone.utc).timestamp()
    result = SafeguardPolicy().evaluate(_event(now, simulation_ok=False), now=now)

    assert result.eligible is False
    assert "simulation_failed" in result.reasons


def test_live_mode_is_rejected_until_adapter_exists():
    now = datetime.now(timezone.utc).timestamp()
    result = SafeguardPolicy().evaluate(_event(now, mode="live"), now=now)

    assert result.eligible is False
    assert "live_mode_disabled" in result.reasons


def test_limits_are_configurable_but_cannot_be_relaxed_past_hard_caps():
    limits = PolicyLimits(max_pool_exposure_pct=4.0)
    policy = SafeguardPolicy(limits)
    now = datetime.now(timezone.utc).timestamp()

    result = policy.evaluate(_event(now, pool_exposure_pct=4.1), now=now)

    assert result.eligible is False
    assert "pool_exposure_limit_exceeded" in result.reasons
