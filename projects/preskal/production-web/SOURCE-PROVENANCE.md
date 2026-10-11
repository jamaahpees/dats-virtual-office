# Production source snapshot

- Source: CT104 PresKal production web at `/opt/preskal/web/`.
- Retrieved read-only through the documented Proxmox `pct exec 104` path on 2026-10-11.
- This snapshot is kept separate from the local working copy in `projects/preskal/`.
- Environment files, credentials, generated `dist/`, dependencies, runtime data, backups, and logs were excluded.
- Review and test changes locally before any production update; this copy operation did not change the server.

## Initial local checks

- `npm run typecheck`: passed.
- `npm run build`: passed; Vite reports a JavaScript chunk above 500 kB.
- `npm run lint`: failed with 9 errors and 13 warnings, including `any`, unused values, missing browser globals, and a missing ESLint rule.
- `npm test`: 19 of 22 test files passed; 114 of 115 tests passed. One timeout-message assertion fails, and two suites fail during Leaflet import because `window` is unavailable.
- The copied lockfile points one package tarball to a Tencent npm mirror that this workstation could not resolve. The lockfile was restored unchanged after local validation.
- Checks ran on the workstation's Node.js 26 / npm 11; production documentation lists Node.js 20.
- Read-only verification on 2026-10-11 found `preskal-web` under PM2 on CT104 and HTTP 200 from its local port. Proxmox CT101 instead listed `9router` and `10router`; if “101” refers to a NOC inventory ID, it must be mapped separately.
