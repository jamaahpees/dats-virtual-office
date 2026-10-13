# TrueNAS Nextcloud and Tunnel Incident

**Checked:** 12 October 2026, over the pinned Tailscale SSH connection.  
**Scope:** Nextcloud availability and the two supplied Cloudflare Tunnel connectors. SMB is deferred.

## Historical evidence: 12 October 2026

- Nextcloud `status.php` returned HTTP 200 at `http://100.64.84.58:30027/status.php` and from the TrueNAS host's local port.
- `ix-nextcloud-nextcloud-1`, `ix-nextcloud-postgres-1`, and `ix-nextcloud-redis-1` were running.
- `dats-nas-truenas-root-tunnel` and `dats-docker-trunas-tunnel` were running, restart count 0, with four registered connections each in the last 15 minutes.
- Both tunnel containers use a digest-pinned Cloudflare image, read-only root filesystem, and dropped capabilities. Tunnel tokens remain in a root-only host file mounted read-only; values are intentionally excluded from this report and the repository.
- The configured observer returned `verified: true` for all nine checks, including both tunnel logs and TCP port 30027.

## Changes made

The stale `systemctl cloudflared` probe was replaced by Docker checks for both tunnel containers and their logs in `config/vps-targets.json`. Regression tests now require both independent tunnel states and the internal Tailscale health URL. `projects/truenas/README.md` records the scope and current evidence.

## Historical agent task and boundary

Oracle read-only task `61a0f0f3-cb1d-4270-a3ff-9bd627d92afe` reached `awaiting_commander` after three escalation rounds. Its worker diagnosed the missing systemd unit and could not repair VPS services. The connectors were installed separately under the explicitly supplied Commander instruction; that action was not performed by the worker. This historical run does not prove the new repair executor has performed a live mutation. The cause of the original outage remains unproven; a stale systemd probe is not evidence that it caused the tunnel outage.

## New bounded repair capability

The [repair runbook](../TRUENAS-REPAIR-RUNBOOK.md) defines `infra_repair` for `truenas`, with connector `nas`, `docker`, or `all`. Existing Commander delegation confirmation is followed by automatic inspection, Oracle `start`/`restart`/`none` decision, fixed executor validation, postcondition checks, and task-linked reporting. Healthy connectors are left running. A missing container or identity/security/log verification failure cannot trigger installation or recreation.

Receipts persist before send; uncertain outcomes are inspected without replay. Pause/resume retains the original approval scope. Cancellation stops subsequent steps, not a remote action already dispatched. One start and one restart at most per connector per incident, with a ten-minute cross-task cooldown, prevent repeated intervention. Failed or inconclusive repair stops at `awaiting_commander`. Verification requires each requested connector and the internal Nextcloud origin to pass; model confidence cannot override failed evidence.

This is a narrow operational repair path, not broad production editing or deployment. SSH remains pinned and Tailscale-only; backend-held secrets never enter model input. New implementation tests and any live inspection must be reported separately from the historical results above.

## Data protection and limits

No Nextcloud data, database, dataset, backup, SMB share, DNS record, or Tailscale configuration was deleted or modified. App containers were not restarted. The only host change in this task was adding the two tunnel connector containers and their protected token files. Public hostnames were not probed or opened; verify only through approved Tailscale paths. SMB validation and repair remain pending.

The two tunnel tokens were pasted into chat. After connectivity is stable, rotate them in Cloudflare and replace the protected host files without exposing either value in logs, Git, or this report.
