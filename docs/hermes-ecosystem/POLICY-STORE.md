# Trusted policy extension store

`scripts/hermes-policy-store.cjs` stores approvals, leases, emergency stops and
sanitized audit metadata in SQLite. Hermes remains the source of tasks/runs/results;
this module creates no scheduler and never claims an effect was completed.

## Backend contract

Create one store per backend connection with an explicit database path and trusted
startup action registry, for example `{'development.patch': {risk: 'medium'}}`.
Unknown actions are denied. Registry fingerprint and global concurrency capacity
must agree across connections sharing the database. `:memory:` is for tests only.

`authenticateCommander(serverContext)` must resolve the current authenticated human
Commander from server-owned session state. Its default denies everyone.
`commander(serverContext)` returns an opaque in-process handle; JSON roles and model
output cannot forge it. Authority is revalidated on grant/revoke/stop/resume.
Do not pass HTTP body claims to this adapter.

An immutable binding contains `action`, `profile`, `project`, `connector`,
`targetDigest`, `specDigest`, and positive integer `version`. Digests are SHA-256
hex strings, optionally prefixed `sha256:`. Store identifiers, not credentials,
prompts, commands or filesystem paths.

1. `grant(handle, {binding, ttlMs})` records a one-use Commander approval (maximum
   one hour), with risk taken exclusively from the startup registry.
2. `acquireLease({binding, owner, ttlMs})` obtains one writer per profile and obeys
   the shared global capacity (maximum five-minute lease). `owner` must come from
   the backend worker, never from an untrusted caller.
3. Immediately before the effect, call
   `assertEffect({binding, grantId, leaseId, owner})`. It atomically checks all
   binding fields, expiry, stop state and lease ownership, then consumes approval.
4. Release ownership using `releaseLease({leaseId, owner})`. Renewal requires the
   same owner and rechecks stop state. A failed/unknown effect needs a new approval;
   a consumed grant is never replayed automatically.

## Emergency operation and limitations

`stop(handle, {scope, id})` supports global/project/profile/connector. Global omits
`id`. Matching leases are invalidated and pending grants revoked durably.
`resume` requires the trusted synchronous `reconcile(scope)` callback to return
`true` under the SQLite write lock. The default denies resume. Resuming restores
neither leases nor approvals. The caller must abort/stop an already executing
native process separately: this store cannot interrupt an external side effect.

`snapshot()` exposes bounded metadata (latest 100 grants/audit entries), no binding
payloads or auth context. Restrict it to authenticated backend diagnostics.
Protect the SQLite file and its directory; this module does not encrypt storage.
Budget enforcement and executor/native hooks belong to their adapters. The store
alone is not proof of production enforcement or native cutover.

Storage is bounded: defaults allow 10,000 grants, 10,000 historical leases, 1,000
scoped stop records, and 50,000 audit events. Grant/lease quotas reject new records
instead of deleting approval evidence. Audit retention removes oldest events and
exposes the durable `auditPruned` counter. These limits are pinned across database
connections. A global emergency stop remains available even when scoped stop,
grant or lease quotas are exhausted. Archive/export and a reviewed namespace
rollover are operator responsibilities; automatic destructive cleanup is absent.

## Verification

Run `node --test tests/hermes-policy-store.test.cjs`. Tests cover spoof denial,
revocation, expiry, immutable bindings, one-use approval, independent connections,
single-writer/global capacity, durable restart, stop scopes and reconciliation.
