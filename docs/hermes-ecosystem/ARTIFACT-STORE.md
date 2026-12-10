# Extension evidence store

`scripts/hermes-artifact-store.cjs` implements the local evidence portions of HEP-041/042/043/047/072. It is **not a native task dispatcher, scheduler, approval store, or proof of a completed cutover**. Hermes retains run/session/task authority. Extension records contain references, immutable evidence metadata, cache keys, and reference-write intents only.

## Storage and limits

`createHermesArtifactStore({directory})` requires an explicit backend data directory outside `dist/` and the repository. SQLite WAL with FULL synchronization owns `artifacts`, `outbox`, and `scoped_cache`; `blobs/<sha256>` stores original UTF-8 bytes. The hash and byte length are verified on every byte read, cache hit, and snapshot export. Extraction creates a new artifact with parent references; it cannot overwrite the original or downgrade parent classification. Identical content shares a blob while retaining separate provenance records.

Defaults: 1 MiB per artifact, 32 MiB unique referenced bytes, 10,000 records per table, at most 16 parents, and a one-day maximum cache TTL. Supported MIME types are `text/plain`, `text/markdown`, `application/json`, and `text/x-diff`. PDF, video, images, and arbitrary binary data return 415 until a separately reviewed extraction/secret-scanning pipeline exists. No raw-text search index is created.

Credential patterns are rejected **before persistence**, including key material, provider/GitHub/AWS tokens, JWTs, password/key assignments, and credential-bearing URLs. Pattern detection is conservative and cannot prove that arbitrary text contains no secret. Producers must provide sanitized evidence; this store is not a vault. No automatic redaction substitutes different bytes for the claimed source hash.

## Backend interface and authority

```js
const {createHermesArtifactStore}=require('./scripts/hermes-artifact-store.cjs');
const evidence=createHermesArtifactStore({directory:trustedDataDirectory});
// Derive this context from authenticated backend policy, never request JSON.
const context={actor:session.user,projects:['office'],clearance:'internal'};
const artifact=evidence.put(context,{
  projectId:'office',bytes:'Tests: 12 passed.',mime:'text/plain',
  classification:'internal',producer:'trusted-test-runner',parents:[],
  refs:{requestId:'request_123',jobId:'job_123',nativeRunId:'run_123'}
});
evidence.metadata(context,artifact.id); // Metadata only.
evidence.read(context,artifact.id); // {metadata, bytes: Buffer}; backend only.
evidence.trace(context,{projectId:'office',requestId:'request_123'});
evidence.close();
```

`list(context,{projectId})` checks project membership and filters classification. Shared project members with sufficient clearance may read evidence; outbox and cache are additionally actor scoped. Classification is `public`, `internal`, or `restricted`; even `public` requires an authenticated project member. API authentication/CSRF and trusted project/clearance selection belong to the BFF. The caller cannot turn a job/release reference into an approval. Trace returns `nativeState:null`; a linked ID is not verified native success.

`enqueueIntent(context,{projectId,idempotencyKey,kind,nativeRevision,nativeRef,artifactId?,refs?})` commits a durable intent. Allowed kinds are reference bindings only: `bind_native_reference`, `record_artifact_reference`, `record_review_reference`. Reusing a key with a different binding returns 409. `intent(context,id)` reads that actor's intent. `reconcileIntent` requires an externally verified native revision/reference and receipt digest. Exact matches become `reconciled`; mismatches become `reconcile_needed`. Neither state completes a task or authorizes an external write. No worker, timer, retry sender, or invented native endpoint exists in this module.

Cache methods take `{projectId,artifactId,sourceVersion,model,promptVersion,skillVersion}`; `cachePut` additionally requires `ttlMs`. Keys bind actor, project, classification clearance, source hash/version, model, prompt, and skill revision. Changed revisions miss, expired entries miss, and tampered source bytes fail verification. A connector must provide the newly observed source version; the store does not silently fetch a URL or claim external freshness.

## Backup, recovery, and verification

`exportSnapshot()` and `restoreSnapshot(snapshot)` are **trusted backend maintenance methods**, never anonymous HTTP routes. Export includes exact base64 bytes and a canonical SHA-256 checksum. Restore requires an empty store and validates all bytes, references, lineage, receipts, and cache keys before metadata insertion in one SQLite transaction. A checksum detects corruption; it is not an authenticity signature. Protect backups with the same ACL/encryption boundary as their evidence. This snapshot excludes native databases, credentials, and the secret vault.

Files are fsynced before committing metadata. Interruption may leave an unreferenced blob; it does not create a visible artifact record. Automatic orphan deletion is deliberately absent. An interrupted native effect requires reconciliation; restore explicitly returns `crossDatabaseAtomic:false` and `nativeReconciliationRequired` when intents exist. It does not claim a transaction across native and extension databases.

Use a private single-host filesystem with trusted owner permissions. Existing symlinks/junctions, database sidecar links, traversal identifiers, and non-file blobs are rejected. Unix reads also use `O_NOFOLLOW`. The module does not promise protection against a hostile process with the same operating-system identity, nor safe SQLite WAL over arbitrary network shares.

Run `node --test tests/hermes-artifact-store.test.cjs`. Local verification: 21 tests, 20 passed, one Windows file-symlink privilege skip. Directory junction/ancestor checks passed; actual child-process abrupt-exit recovery passed. Coverage includes immutable hashes, ACL, lineage, credential rejection, tamper, quota, durable idempotency, revision conflict, cache invalidation, backup restore, malformed/cyclic snapshots, and transaction rollback. No native integration, cloud connector, binary extraction, or live operational cutover is claimed by these tests.
