# Local quant validation contracts

`scripts/hermes-quant-validation.cjs` supplies deterministic local interfaces for HEP-050–055. **No real licensed dataset, trusted strategy engine, or paper-forward provider is configured.** `readiness()` therefore reports `blocked`. The module performs no downloads, network calls, wallet operations, broker actions, or transactions. Fixture results never authorize live trading or establish profitability.

## Dataset and experiment contracts

`validateDataset({manifest,bytes})` checks actual UTF-8 JSON bytes against the declared SHA-256. Missing bytes return 503; a manifest alone is not a read receipt. Limits are 16 MiB and 100,000 candles. The manifest requires:

- Identity, instrument, venue, classification, `fixture`/`historical` evidence kind, and byte hash.
- Provider, credential-free origin URI, declared license, and license evidence reference. The validator explicitly returns `originVerified:false` and `licenseVerified:false`; declaring a license is not permission verification.
- UTC start-inclusive/end-exclusive period, interval in milliseconds, `bar_open`/`bar_close` timestamp semantics, session and adjustment policies, and a freeze time after the period.

HTTPS and `fixture:` origins are references only; no fetching occurs. Historical data cannot claim a fixture origin. UTC normalization is for research data; dashboard time remains Asia/Makassar.

`validateExperiment(spec,manifest)` binds the dataset hash, hypothesis, benchmark, preregistered metric/threshold/minimum trade count, strategy/engine/source/dependency hashes, seed, parameter bounds, trial cap, ordered train/validation/OOS splits, purge/embargo/horizon, and paper-only exposure assumptions. Declared source hashes are immutable bindings, not proof that external code was executed.

All five costs are mandatory finite nonnegative numbers: `feeBps`, `spreadBps`, `slippageBps`, `impactBps`, and `fundingBpsPerBar`. Costs need a source reference/date; any zero requires an explicit justification. Execution is restricted to `previous_closed_bar`, `next_bar_open`, and `reject_ambiguous`. The local accounting baseline is unleveraged. Venue-specific tax, liquidity, borrow, funding direction, order-book fills, and exchange rules require a separate real engine and independent review; missing assumptions are not replaced with a zero-cost profit claim.

## Quality, purging, and fixtures

`analyzeQuality({manifest,bytes,experiment})` verifies source bytes, OHLC/volume, order, duplicate/missing candles, interval alignment, feature availability, and label horizons. A `bars` array may replace bytes only when its exact JSON encoding matches the manifest hash. Missing market sessions are not silently filled: normalize a new dataset with recorded provenance. The current contract expects continuous configured intervals.

Candles have `{timestamp,open,high,low,close,volume,featureAvailableAt?,labelEndAt?}`. Price fields must be positive; volume cannot be negative. Feature availability later than the candle's close is rejected. Missing feature metadata does not prove a strategy is leakage-free; strategy-source audit remains necessary. Purging conservatively removes labels ending after `partition.end - purgeMs`; `purgeMs` must cover the declared maximum label horizon, and split gaps must satisfy the embargo. Reports retain excluded indices/counts; empty purged partitions fail.

`runFixtureBacktest({manifest,bytes,experiment,partition?,costMultiplier?})` supports only the explicitly named fixture buy-and-hold baseline with the built-in accounting version. Entry uses the next eligible bar's open, exit uses the last eligible close, and costs account for entry/exit notional plus conservative holding-period funding. Multipliers 1–100 stress declared costs. The receipt binds experiment/data/seed, records a deterministic result hash, and sets `profitEvidence:false` and `liveTradingAuthorized:false`. It does not claim a production-grade backtester, market fill simulation, risk-adjusted metrics, or a passing financial acceptance gate.

## Durable trial and review ledger

```js
const {createQuantLedger}=require('./scripts/hermes-quant-validation.cjs');
const ledger=createQuantLedger({directory:trustedPrivateDataDirectory});
ledger.freeze({experiment,manifest});
ledger.recordTrial({
  id:'trial-001',experimentId:experiment.id,partition:'validation',
  parameters:{lookback:3},resultHash:verifiedResultArtifactHash,
  candidateDigest:verifiedCandidateHash,datasetHash:manifest.sha256,
  engineHash:experiment.engine.sourceHash,seed:experiment.seed,status:'succeeded'
});
const receipt=ledger.snapshot(experiment.id);
ledger.close();
```

These are trusted backend research interfaces, not anonymous HTTP mutation routes. An upstream verifier must hash actual result artifacts and authenticate producer/reviewer identity. The ledger marks `executionVerified:false`; producer-supplied trial status is not execution evidence by itself. SQLite WAL/FULL persists immutable experiment bindings and all trial outcomes, including failed/cancelled trials. Repeated identical IDs are idempotent; changed payloads conflict. Limits are 1,000 experiments, 100,000 total trials, and each frozen experiment's maximum 10,000-trial cap. Use a private single-host filesystem, not an unverified network share.

An OOS trial must match a recorded successful validation candidate and exact parameters. The first OOS consumption seals further tuning. `reclassifyOos({experimentId,reason,actor})` explicitly labels the consumed holdout exploratory and preserves its original partition/history; it permits further exploratory tuning, **never reuse of the same OOS label**. A fresh holdout needs a new frozen experiment.

`review({experimentId,reviewer,evidenceRefs,findings,limitations,verdict})` requires an independent reviewer, evidence references, and explicit limitations. Allowed verdicts are `reject`, `needs_evidence`, and `research_only`. The review seals the experiment and binds the complete trial digest. It always returns `quantAcceptance:false`; real independent financial acceptance remains external and unconfigured.

## Paper-forward checks and verification

`validatePaperObservation({manifest,observation,thresholds,now})` checks source binding, explicit paper mode, signal/observation timestamps, freshness, finite fee/price divergence, and minimum samples. Repackaging an old signal with a fresh observation timestamp does not restore freshness. Fixture observations cannot become real forward evidence. Provider provenance remains unverified, and live mode is rejected.

Run `node --test tests/hermes-quant-validation.test.cjs`. Local result: **23 tests passed, zero skipped**. Coverage includes byte/hash/license contracts, splits/costs, missing/duplicate/alignment/future-feature errors, purged label overlap, deterministic fixture stress, durable freeze/restart, bounded complete trial history, OOS sealing/reclassification, independent review, and paper freshness/divergence. No real historical performance, licensed data availability, live paper feed, trading profitability, or deployment is claimed.
