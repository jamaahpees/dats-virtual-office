# Development Fixer

Fixer edits isolated local copies; it never changes the trusted snapshot, production server, Git remote, or deployment. Supported sources are PresKal `production-web`, VPS `noc-production`, Forex, Crypto, and Store beneath `projects/`.

## Task lifecycle

`runDevelopmentTask(task, {invokeModel, signal})` prepares `logs/development-workspaces/<task-id>/source`. Parameters select `target`, an `instruction`, and optionally up to 12 relative `files`. Secrets, environment files, dependencies, runtime data, binary files, and symlinks are excluded. Files with recognized embedded credentials are omitted entirely; this heuristic does not replace a full secret audit.

A SHA-256 source fingerprint and file manifest connect evidence to the original snapshot. Snapshots publish by directory rename after copying finishes. The model receives bounded source text and proposes complete replacements for existing supplied files. The backend validates every replacement before writing. A persisted replacement journal lets restart finish the same patch without requesting a new model proposal.

## Verification and sandbox staging

JSON parsing and JavaScript syntax checks run locally without executing application code. These checks alone leave the task `incapable`, with patch artifacts for CEO escalation; they do not prove application health.

Optional backend configuration `{sandbox: {image: "node@sha256:<64-hex-digest>"}}` enables isolated `npm test`. The image must already exist in the local Docker daemon; the runner never pulls images. No browser/task parameter may configure this value. The current worker integration does not enable it by default.

Containers run as UID/GID 65534, without networking, inherited host environment, capabilities, Docker socket, or writable host mounts. The sanitized source is mounted read-only and copied into a 128 MiB temporary workspace; root filesystem stays read-only. Limits: 256 MiB RAM, one CPU, 64 processes, and 60 seconds. Timeout/cancellation removes the exact generated container. Test output is hashed rather than exposed verbatim.

Only the unchanged original `package.json` test entrypoint is accepted; npm runs offline with lifecycle hooks disabled. Missing images, dependencies, unsupported languages, test failures, or timeouts leave the task unresolved. Installing dependencies, Python/Go/Rust runners, and broader integration suites require separately provisioned sandbox images. Passing isolated tests completes only the development task; production release still requires Commander approval.
