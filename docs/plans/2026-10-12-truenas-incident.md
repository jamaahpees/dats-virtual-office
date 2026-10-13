# TrueNAS Nextcloud and Tunnel Incident Plan

**Goal:** Give the TrueNAS agent a real, evidence-backed task for the reported Nextcloud and tunnel outage; keep SMB outside this task. Execution evidence: `docs/specs/TRUENAS-NEXTCLOUD-TUNNEL.md`.

**Architecture:** Health requests delegate `application_health` to `truenas`; explicit tunnel repair requests use `infra_repair`. After the existing Commander delegation confirmation, Oracle selects a bounded action from fresh evidence and a fixed backend executor validates, applies, verifies, and reports it. All host access uses pinned Tailscale SSH. See [the repair runbook](../TRUENAS-REPAIR-RUNBOOK.md).

**Stack:** Node.js Office orchestrator, Python Paramiko observer, TrueNAS Docker, Tailscale.

## Completed: correct the observation target

- Test: Add a regression case in `tests/vps-observer.test.cjs` requiring Docker Nextcloud checks, a tunnel service check, and a Tailscale HTTP URL.
- Verify red: `node tests/vps-observer.test.cjs` must fail on the current `systemctl nextcloud` and public URL configuration.
- Change: `config/vps-targets.json` now checks both tunnel Docker containers and logs. `config/agent-profiles.json` already points to the internal endpoint. The command runner remains allowlisted.
- Verify green: `npm test` passed, including observer regression tests 7/7 and orchestrator tests 14/14.

## Completed: enable the local observer

- Add only the TrueNAS SSH key path, Tailnet host, and verified host-key pin to ignored `.env.local`; never copy key material into the repo.
- Verify from a fresh Node process: all 9 normalized TrueNAS checks returned verified, including both tunnel services/logs and port 30027. No raw logs or credentials were printed.

## Completed: register the incident and test Oracle

- Recorded incident evidence and boundaries in `docs/specs/TRUENAS-NEXTCLOUD-TUNNEL.md` and `projects/truenas/README.md`.
- Oracle task `61a0f0f3-cb1d-4270-a3ff-9bd627d92afe` reached `awaiting_commander` after three escalation rounds. The worker could diagnose but could not execute VPS repair. Tunnel connectors were installed separately under Commander instruction.

## Completion checks

The results below belong to the earlier observation/connector installation stage; they do not certify the subsequent repair implementation.

- Run `npm test` and review the diff for secret exposure.
- Verified: both connectors running, zero restarts, four registered connections apiece; Nextcloud internal HTTP 200. Data and SMB were not changed. Public hostnames remain untested by design; SMB checks remain pending.
- Environment checks: `npm ci` completed with 0 vulnerabilities; `npm run dev -- --host 127.0.0.1 --port 12851` served HTTP 200, then the local process was stopped.

## Bounded repair implementation

- Scope is limited to `start`/`restart` of the two existing tunnel containers. Healthy containers receive no mutation; missing/replaced containers, unreadable logs, and unsupported actions stop for Commander review.
- Persist an operation receipt before dispatch; recover uncertain outcomes by inspection without replay. Limit each connector to one action per type per incident and a ten-minute cooldown across tasks.
- Support durable pause/resume/cancel; a dispatched remote operation cannot be undone by pausing. Resume retains the approved scope and reconciles the checkpoint.
- Complete only from fresh executor postconditions, not model claims. Repair failure goes directly to `awaiting_commander` rather than an additional peer-analysis loop.
- No install/recreate, credentials, DNS, storage, database, app, SMB, or data changes. Broad production coding and deployment remain outside this capability.
- Verify targeted repair/observer/orchestrator/UI tests, then `npm test` and secret/diff review. Implementation verification is recorded separately; prior passing results above must not be reused as evidence for these changes. Live validation must use inspection/healthy no-op only.

The original cause of the reported outage is unproven. The obsolete systemd probe explains misleading diagnosis, not why the original connectors stopped.
