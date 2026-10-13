# Crypto Safeguards

The local Crypto snapshot is a Solana paper engine. It does not sign, submit, withdraw, deposit, or auto-fund a wallet. `--live` fails closed because no reviewed backend signer/adapter exists.

## Enforced limits

- Per-trade risk: `0.5%` of portfolio.
- Daily drawdown: `1%` maximum.
- Total LP exposure: `20%`; one pool: `5%`.
- Projected seven-day impermanent loss: `1%` maximum.
- Slippage hard cap: `0.30%` stable pairs, `0.75%` other pairs.
- Price impact hard cap: `0.75%`.
- Expected net return: at least `2x` all modeled costs.
- Confidence: at least `80%`.

Quant may tighten thresholds dynamically. It cannot relax the hard caps. Repeated qualifying events use only the remaining risk and exposure budget.

## Data and execution gates

Paper events require two independent price sources, fresh timestamps, divergence within the hard cap, and a successful simulation. Automatic and manual arbitrage share this gate; missing evidence blocks both. Decisions retain only timestamp, action, subject, eligibility, risk tier, allocation, and reason codes in the local scan database, bounded to the latest 200 records. Unknown outcomes require reconciliation before any retry. Security or exploit signals pause the affected pool; global resume remains a Commander action.

## Credential boundary

Paper mode ignores `WALLET_PRIVATE_KEY`. Secrets belong in a future backend signer, never in browser state, prompts, logs, or repository files. CEX keys must be trade-only; withdrawals and deposits remain unavailable.

## Virtual Office access

Open Crypto through **Pekerjaan → Crypto** after Commander login, or use the shortcut from the Trader desk. Simple mode reads Trader tasks and CEO plans from OfficeCore and reads only the sanitized paper summary from `/api/crypto/summary`. Full mode uses the same-origin `/crypto/` relay; it requires an active paper bot, removes RPC and wallet connection fields from browser state, rejects `/real` routes, and caps payload sizes. POST requests are limited to allowlisted paper actions; wallet connection, deposits, GMGN execution, copy trading, and unknown mutations are blocked. Office session, TOTP, and CSRF checks remain in force. The bot listener should bind to `127.0.0.1:12803`; do not publish its port or create a second login.

## Verification

Run from `projects/crypto/`:

```powershell
python -m pytest tests -q
```

This phase performs no live RPC mutation and no mainnet transaction.
