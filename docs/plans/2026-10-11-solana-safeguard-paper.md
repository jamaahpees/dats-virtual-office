# Solana Safeguard Paper Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use godmode:task-runner to implement this plan task-by-task.

**Goal:** Harden the local Solana Crypto snapshot around the approved quant safeguards without activating live execution.

**Architecture:** Add a pure Python policy gate for paper events, make wallet loading opt-in, and keep the dashboard/bot paper-only until a separately reviewed backend adapter exists. Correct misleading simulation status and document the enforced boundary.

**Tech Stack:** Python 3, Pydantic, PyYAML, pytest-compatible unittest style, existing Solana/solders snapshot.

---

### Task 1: Add failing safeguard-policy tests

**Files:**
- Create: `projects/crypto/tests/test_safeguard_policy.py`
- Reference: `docs/specs/SOLANA-SAFEGUARD-PAPER.md`

Write tests for positive paper eligibility, net-negative blocking, exposure/IL/drawdown blocking, stale or divergent price blocking, failed simulation blocking, and live-mode rejection. Run `python -m pytest projects/crypto/tests/test_safeguard_policy.py -q`; expected initial failure because the policy module is absent.

### Task 2: Implement the pure policy gate

**Files:**
- Create: `projects/crypto/src/quant/safeguard_policy.py`
- Modify: `projects/crypto/src/core/config.py`
- Modify: `projects/crypto/config/config.yaml`

Add typed hard limits and deterministic validation. Return structured reasons; never perform network, wallet, or filesystem actions. Run the focused tests and then the project test suite.

### Task 3: Fail closed for wallet and live mode

**Files:**
- Modify: `projects/crypto/src/core/wallet.py`
- Modify: `projects/crypto/src/bot.py`
- Modify: `projects/crypto/run.py`
- Modify: `projects/crypto/.env.example`
- Modify: `projects/crypto/README.md`

Load private keys only when an explicit future live adapter is enabled. Reject `--live` while that adapter is disabled, and state paper-only behavior in docs and environment examples.

### Task 4: Correct simulation labels and add integration tests

**Files:**
- Modify: `projects/crypto/src/arbitrage/executor.py`
- Create: `projects/crypto/tests/test_paper_boundaries.py`

Ensure paper arbitrage returns `simulated` status and cannot imply chain confirmation. Test the boundary and wallet behavior.

### Task 5: Verify and document

**Files:**
- Modify: `docs/CRYPTO-SAFEGUARDS.md`

Run `python -m pytest projects/crypto/tests -q`, `npm test`, and `git diff --check`. Record that no live wallet, transaction, deployment, or remote operation was performed.

### Task 6: Commit

```powershell
git add docs/specs/SOLANA-SAFEGUARD-PAPER.md docs/plans/2026-10-11-solana-safeguard-paper.md projects/crypto
git commit -m "feat: enforce Solana paper safeguard boundary"
```
