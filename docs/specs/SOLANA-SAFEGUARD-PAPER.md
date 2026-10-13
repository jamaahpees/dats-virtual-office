# Solana Safeguard Paper Mode Specification

## Purpose

Make the local Solana Crypto snapshot deterministic and paper-only while encoding the approved risk rules before any live adapter is considered.

## Inputs

| Input | Type | Required | Constraints | Default |
|---|---|---:|---|---|
| `mode` | enum | yes | `paper` only in this phase | `paper` |
| `expected_net_return_pct` | number | yes | Must be positive after all costs | `0` |
| `total_cost_pct` | number | yes | Fee, gas, slippage, reserve included | `0` |
| `confidence` | number | yes | `0..1` | `0` |
| `slippage_pct` | number | yes | Dynamic quant value within hard cap | `0` |
| `price_impact_pct` | number | yes | Non-negative | `0` |
| `il_pct_7d` | number | yes for LP | Absolute projected IL, maximum `1%` | `0` |
| `pool_exposure_pct` | number | yes for LP | Maximum `5%` of portfolio | `0` |
| `total_lp_exposure_pct` | number | yes for LP | Maximum `20%` of portfolio | `0` |
| `daily_drawdown_pct` | number | yes | Maximum loss `1%` | `0` |

Two independent price observations are required. Each observation contains a positive price and timestamp; source divergence and freshness are checked against configurable hard caps.

## Outputs

The policy returns `{eligible, reasons, riskTier, maxAllocationPct}`. It never signs, submits, retries, or confirms a blockchain transaction.

## Behavior

1. Reject live mode because no live adapter is enabled.
2. Reject missing, non-finite, negative, or stale numeric inputs.
3. Reject when expected net return does not exceed total cost and the configured quant margin.
4. Reject slippage, price impact, IL, daily drawdown, or exposure over hard limits.
5. Require two independent price sources and simulation success before a paper event is marked eligible.
6. Permit repeated qualifying events, but size each event from the remaining risk/exposure budget.
7. Treat unknown execution state as `unknown`; never retry without reconciliation.

## Acceptance Criteria

- [ ] Paper mode never loads or exposes a wallet private key.
- [ ] `--live` fails closed while the live adapter flag is disabled.
- [ ] Net-negative, stale, over-exposure, high-IL, and failed-simulation events are blocked with reasons.
- [ ] Paper arbitrage is labelled `simulated`, never `confirmed_atomic`.
- [ ] Existing dashboard and office tests remain green.

## Explicitly Excluded

- Mainnet signing, submission, withdrawal, deposit, auto-top-up, or live wallet adapter.
- Automatic allowlist changes, Telegram transaction commands, and profit guarantees.
