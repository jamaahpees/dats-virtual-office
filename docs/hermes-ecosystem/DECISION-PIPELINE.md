# HEP decision pipeline

`scripts/hermes-decision-ledger.cjs` implements the local, deterministic planning slice for HEP024–028 and the adversarial evaluation cases in HEP032. It captures an original Commander message, builds a dependency ledger, accepts grounded facts or verified human decisions, limits critique, and emits versioned proposal DAGs. It does not call a model, dispatch a job, replace the Hermes queue, or authorize production effects.

## Backend contract

```js
const {createDecisionLedger} = require('./hermes-decision-ledger.cjs');
const ledger = createDecisionLedger({
  planId: 'plan-store-1', project: 'store',
  actor: {id: authenticatedSession.user, role: 'commander'},
  message: {id: serverMessageId, text: originalCommanderMessage},
  evidenceResolver: ref => trustedEvidenceStore.get(ref),
  messageResolver: id => trustedMessageStore.get(id),
  onCommit: state => persistAtomically(state)
});
const context = () => ({
  actor: {id: authenticatedSession.user, role: 'commander'},
  expectedRevision: ledger.snapshot().revision
});
```

Derive the actor from authenticated backend state. Never spread request JSON into the constructor or mutation context. The role string is an internal adapter contract, not proof of authentication. Keep the owner, captured message, evidence resolvers, and persisted state server-owned. HTTP mutations also require the existing CSRF checks.

The initial message remains unchanged. A later `commanderDecision(questionId, {answer, messageId}, context())` requires a trusted message receipt `{actorId, text, project}`. The complete receipt text must match the answer exactly. A model cannot invent a message ID, paraphrase a refusal into permission, or overwrite an explicit Commander answer.

## Ledger operations

- `addQuestions(rows, context)`: bounded rows `{id, question, depends_on, category, critical, consequence}`; rejects cycles, duplicate IDs and missing dependencies. Categories cover goal, target, fact, preference, authority, privacy, money, acceptance, budget, deployment and rollback.
- `proposeAnswer(id, {answer, kind, sourceRefs, uncertainty}, context)`: accepts `observed_fact`, `derived_fact`, `proposed_assumption`, `needs_commander`, or `unsupported`. Human decisions use the separate method above.
- `critique({evidenceRefs, findings}, context)`: at most two rounds. The second requires a previously unseen verified evidence ref/digest, not repeated prose.
- `synthesize({goal, tickets}, context)`: emits an immutable versioned spec with canonical SHA-256 digest. Ticket fields are `id`, `depends_on`, `instruction`, `acceptance`, `worker`, `reviewer`, `maxRetries`, and `decisionRefs`. Reviewer must differ from worker; retry limit is 0–2.
- `snapshot()`: immutable state plus dependency frontier, per-question status and unresolved critical IDs. `exportState()` returns backend storage state without computed display fields.

Every mutation requires the current revision. Concurrent stale requests return 409. Failed validation or failed persistence leaves the previous memory state unchanged. Changes invalidate dependent answers and supersede previous proposals; previous spec contents retain their original digest.

## Evidence and constraints

A backend evidence resolver returns `{ref, digest, observedAt, expiresAt, project, value}`. Digest format is `sha256:<64 hex>`, times are epoch milliseconds, and evidence must be fresh, scoped to the same project and observed in the past. `observed_fact` must exactly match the trusted typed `value`; a receipt hash alone cannot validate arbitrary model prose. Derived facts additionally require an explicit backend `derivedVerifier(question, answer, evidence)` that returns `true`; default behavior rejects them.

Possible credentials are rejected before committing text or restoring snapshots. Detection includes common credential assignments, private keys, JWT, provider tokens, authorization bearer values and URLs containing user/password authentication. The same protection covers trusted evidence values and nested persisted metadata. Error messages omit the rejected value. This is a defensive rejection rule, not a promise to recognize every possible secret format; route actual credentials through backend environment/key references.

Expiry, changed receipt digests, contradictory values and uncertainty are rechecked when reading/synthesizing. Critical assumptions remain unresolved. Facts never settle authority, deployment, privacy or real-money permission. All emitted specs retain `plan_only: true`, `executable: false`, `authority_verified: false`, and `dispatch_allowed: false`, even after a human decision. A separate authenticated policy/approval gate is mandatory before any effect.

## Persistence and verification

Provide `onCommit` from the existing backend storage adapter. It receives a frozen next state before the in-memory commit; write atomically under the backend's single-writer lock. Restore with the same constructor bindings plus `snapshot: persistedState`. Restoring rejects another owner/project/message, changed spec digests and unverified Commander message receipts. Snapshots are **not** a browser import format, and a plain digest is not an authentication signature.

Run `node --test tests/hermes-decision-ledger.test.cjs`. The focused suite covers dependency ordering, stale evidence, prompt/authority spoofing, explicit decision precedence, contradiction, critique limits, DAG validation, independent review, revision conflicts, restore and failed-write rollback. These are local deterministic tests; they do not prove native LLM planning, job dispatch, production approval, deployment or live trading.
