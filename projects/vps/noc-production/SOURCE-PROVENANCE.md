# Production NOC source snapshot

- Source: Tencent production VPS, `/home/ubuntu/noc-rust/`.
- Retrieved read-only over its documented Tailscale SSH route on 2026-10-11. The running process working directory was `/home/ubuntu/noc-rust`.
- This NOC service monitors the VPS fleet. Runtime database, inventory, credentials, environment files, target/build output, backup directories, logs, and key files were excluded.
- The Tencent host document describes an older cleanup state; live read-only inspection found `noc-rust` running.
- This copy did not change the VPS. Review and test changes locally before any separate production deployment.
- Initial static scan found no private-key files or common provider-token markers. One TOTP test fixture is defined inside a test-only function; it was retained as test source.
- `cargo test --locked`: passed, 62 tests. Validation ran locally on Windows; production runs on Ubuntu.
