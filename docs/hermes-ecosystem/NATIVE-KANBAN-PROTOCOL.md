# Native Kanban database protocol

DATS still owns the operational task queue. Hermes exposes native Kanban Python/database functions, but the inspected gateway does not advertise a Kanban job administration HTTP API. This document records an isolated protocol experiment; it does not enable dispatch, migrate existing tasks, or establish native cutover.

## Source contract inspected

Development source: `/usr/local/lib/hermes-agent`, revision `d3b25b52ad1318c526bdb259b600eeca3d5f38e6`. The native `hermes_cli/kanban_db.py` file SHA-256 is `b51a4ea1d2fe614f9c69c79e8c9a5345e711b2f1171916840a4ada5edb106edf`.

- `create_board(slug, ...)` creates metadata and initializes the database. Connections come from `hermes_cli.kanban_db_connect.connect(board=...)`.
- `create_task(conn, ..., initial_status=...)` accepts **running or blocked** at this revision. Do not pass `ready` or infer initial status from an outdated example/docstring.
- `unblock_task(conn, task_id)` restores the resumable phase and rechecks parents. A child with an unfinished parent lands in `todo`.
- `recompute_ready(conn)` promotes eligible dependencies in a separate transaction; sticky human blocks remain blocked until explicit unblock.
- `claim_task(conn, task_id, ttl_seconds=..., claimer=...)` performs a transactional ready→running compare-and-swap and opens a native task run. Only one competing database connection wins.
- `complete_task(..., expected_run_id=..., fire_lifecycle_hook=False)` fences completion by the current native run ID. A stale run cannot complete the task. Successful completion can promote children.

The native default board is shared across profiles by design. Set `HERMES_KANBAN_HOME` explicitly for an isolated namespace; `HERMES_HOME` alone is insufficient. An inherited `HERMES_KANBAN_DB` can override board routing and must not leak into a canary.

## Isolated canary

Operator-only script: `scripts/hermes-kanban-canary.py`. Run in a fresh process on a development machine containing the pinned native source:

```sh
/usr/local/lib/hermes-agent/venv/bin/python -B scripts/hermes-kanban-canary.py \
  --source /usr/local/lib/hermes-agent --execute-isolated
```

The script verifies the source revision, creates a fresh temporary directory, clears inherited credentials/profile/board/database overrides, and sets Hermes, HOME and XDG roots **before native imports**. It suppresses lifecycle callbacks and installs a process-local audit fence denying network connections, subprocesses and filesystem/database writes outside that temporary root. It never starts the dispatcher, invokes a model, or runs a task worker. A fresh board is required, each database connection is checked with `PRAGMA database_list`, and all temporary contents are removed after closing connections. Python optimized mode is rejected because it disables assertions. The audit hook is deliberately irreversible: do not import and execute this CLI in a running dashboard/gateway process.

## Development-host evidence

On 2026-10-14, the script ran through the existing pinned SSH helper using the private development LAN/Tailscale route. Source was sent in memory to a fresh Python process; no source/package/service installation or permanent remote file was required. Final native execution exited 0, with seven passing checks:

1. New blocked task and sequential idempotent replay.
2. Unfinished parent prevents child claim.
3. Explicit unblock and readiness recomputation.
4. Two concurrent database connections yield one successful claim.
5. Completion with a stale run ID is rejected.
6. Completion by the current owner promotes its child.
7. Two terminal tasks correspond to two native database run records.

Receipt flags: `nativeProtocolProbed: true`, `tasksCreated: 2`, `lifecycleHooksSuppressed: 2`, `modelRequests: 0`, `workersStarted: 0`, `dispatcherStarted: false`, `sharedBoardTouched: false`, `temporaryRootRemoved: true`, `nativeCutoverComplete: false`, `queueOwner: "legacy-dats"`. These task/run records were temporary protocol fixtures; they are not completed Commander application work.

Local command `python -B -X utf8 tests/hermes-kanban-canary.test.py` passes eight tests. Tests use an explicitly named SQLite double and separate child-process audit checks; they validate the harness and fences, not a local native installation or live model.

## Remaining migration gates

The native source's idempotency lookup occurs **before** its write transaction and explicitly documents a concurrent-create race. Sequential replay evidence does not prove exactly-once concurrent submission. A trusted single-owner adapter/outbox must serialize create attempts and durably bind native IDs before retry; it must reconcile ambiguous outcomes rather than blindly resubmit.

Source review also found that `dispatch_once(dry_run=True)` still enters `_run_reclaim_phase` before the dry-run branch. Reclaim can update worker claims, requeue stale work, reconcile orphans, detect crashes, enforce maximum runtime, and recompute readiness. Do not use the CLI dry-run as a passive capability probe against an existing board; only an isolated disposable board is suitable. The isolated E19 protocol canary did not invoke the dispatcher, so it does not prove this operation safe.

Operational migration still needs authenticated project/profile access control, durable request/run bindings, leases and approvals, budget accounting, worker sandbox/executor readiness, restart/reconnect/cancellation reconciliation, truthful event projection and staged acceptance. Claim CAS and run fencing alone do not satisfy those gates. No existing production/shared board was inspected or modified by this canary, and no production worker permission changed. The follow-up source review is summarized in [E21](evidence/hep031-native-source-review.json).
