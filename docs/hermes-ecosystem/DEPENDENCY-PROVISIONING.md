# Dependency provisioning contract — offline verification

`scripts/hermes-dependency-provisioning.cjs` verifies dependency materials. It has no installer, registry client, container start, package script or network operation. A passed contract is not evidence that application tests ran or dependencies were installed.

## Manifest and boundary

`validateProvisioning({manifest,lockBytes,artifacts})` is a pure, read-only contract. Manifest fields are exact: `schemaVersion:1`, `id`, positive `revision`, digest-pinned `image`, `lock:{path,sha256,maxBytes}`, `artifacts:[{ref,sha256,maxBytes,kind}]`, `totalMaxBytes`, `evidenceKind`, `network:false`. Allowed kinds are `npm-tarball`, `python-wheel`, `archive`; hashes verify opaque bytes, not package safety or archive extraction. SHA values use `sha256:` prefix. Manifest URL, command, installer and shell fields are rejected.

Lock ceiling is 4 MiB, individual artifact ceiling 64 MiB, total 128 MiB, count 128. Only common package lock filenames are accepted. Credential paths, traversal, absolute/Windows paths, symlinks and special files are rejected. Artifact sets must match the allowlist exactly; no arbitrary package resolution occurs.

## Trusted backend integration

`createDependencyProvisioner({sourceRoot,artifactRoot,resolveManifest,resolveArtifact,sandboxReadiness})` exposes `readiness()` and `prepare({manifestRef})`. Both roots are fixed absolute backend paths. The controller resolves a trusted immutable manifest reference and artifact references; model/browser manifests must never be promoted to trusted configuration. Artifact resolver returns only `{path}` relative to the artifact root.

`prepare` reads real bounded bytes using file identity checks, verifies lock/artifact hashes, and emits deterministic receipt lineage. Same reference with changed revision/hash is rejected; retries re-read actual files. `live-file` means local disk was read, not online registry provenance or a verified production runtime. Pure fixture validation keeps `trustedManifest:false`.

Only matching trusted `probeSandboxReadiness` evidence may mark rootless/image verification true. Runtime readiness remains distinct: `ready:false`, `installed:false`, `executable:false`, `network:false`, `readyToDeploy:false`. Missing rootless engine/image/resolvers is explicitly blocked. This module is not yet attached to the development executor; existing sandbox continues to use its digest-pinned backend image and offline tests.

## Provisioning versus testing

Any future network dependency acquisition must run in a separate operator-authorized provisioning lane, bound to this manifest and reviewed image artifact. It must not run inside the model's offline testing lane or fall back to host `npm install`, `pip install` or arbitrary URLs. Registry pulls and installs are intentionally absent here; installation readiness remains unresolved until a real rootless worker and approved dependency image are supplied.

Run `node --test tests/hermes-dependency-provisioning.test.cjs`. Tests distinguish synthetic fixture bytes from local-file reads and cover mismatches, replay, bounds, unsafe paths, symlinks and rejected network/command requests. No registry or installer is contacted.

Checkpoint: **16 tests passed, zero skipped** on Windows; the link rejection test uses a directory junction if file symlink creation requires privileges. Source and focused tests are registered in `scripts/check.cjs` and the first extension group in `scripts/test.cjs`, so `npm test` now includes this contract. This count describes the focused local contract suite, not the complete repository or a provisioning/application canary. HEP-036 remains partial until actual approved dependency/image provisioning and offline application execution are demonstrated.
