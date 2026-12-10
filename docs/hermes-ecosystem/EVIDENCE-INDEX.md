# Indeks bukti

| ID | Artefak / perintah | Klasifikasi / batas |
| --- | --- | --- |
| E01 | [capability-baseline.json](evidence/capability-baseline.json); `node scripts/hermes-capabilities.cjs --live` | Observasi SSH baca-saja; tidak menjalankan model, tidak membuktikan API native siap |
| E01-R | [capability-recheck.json](evidence/capability-recheck.json) | Probe ulang 14 Oktober WITA; endpoint default tetap tidak tersedia; tanpa inference/mutasi |
| E02 | [planning-validation.json](evidence/planning-validation.json), `config/hermes-ecosystem/package-receipt.json` | Validasi statis paket pada temporary copy; bukan runtime skill test |
| E03 | `tests/hermes-contracts.test.py`, `tests/hermes-capabilities.test.py` | 5 + 4 unit tests lokal, tanpa SSH |
| E04 | `tests/hermes-native-api.test.cjs` | 7 tes: upstream fixture dan HTTP server lokal; bukan native Hermes live |
| E05 | [migration-map.md](migration-map.md), source orchestrator/adapters | Inspeksi ownership, bukan canary migrasi |
| E06 | [TEST-REPORT.md](TEST-REPORT.md); `npm ci`, `npm test` | Regresi lokal; satu tes Linux skipped di Windows |

Evidence runtime/fixture/source tidak saling menggantikan. Nilai `source_content_verified` pada contoh skill upstream adalah metadata proposal paket, bukan receipt audit atau instalasi yang dihasilkan implementasi ini. Slice advisory mendapat review independen subagent; audit menyeluruh dan bukti penghematan token belum tersedia.

## Bukti development LAN terbaru

| ID | Artefak | Batas |
| --- | --- | --- |
| E07 | [lan-inventory.json](evidence/lan-inventory.json), [lan-capability-current.json](evidence/lan-capability-current.json), [lan-runtime-ready.json](evidence/lan-runtime-ready.json) | Inventaris awal sebelum instalasi, lalu source/host saat ini; loopback default berbeda dari listener Tailscale; versi CLI multiline tetap null pada collector |
| E08 | [lan-api-readiness.json](evidence/lan-api-readiness.json), [lan-http-smoke.json](evidence/lan-http-smoke.json) | Native API nyata, scope key, login HTTP lokal; tidak menjalankan native task |
| E09 | [lan-ceo-canary.json](evidence/lan-ceo-canary.json), [lan-combo-canary.json](evidence/lan-combo-canary.json) | Empat inference live tool-free; respons CEO divalidasi sebagai JSON tepat |
| E10 | [lan-router-configuration.json](evidence/lan-router-configuration.json) | Provider inventory dan penerapan credential backend; tanpa nilai secret; host development saja |
| E11 | [lan-local-verification.json](evidence/lan-local-verification.json) | Full suite exit 0 setelah perubahan collector; scan nilai credential pada dokumentasi dan diff lulus |
| E12 | [native-advisory-live.json](evidence/native-advisory-live.json) | Native CEO advisory nyata: auth/CSRF, idempotency, restart lokal, isolasi profil, SSE terbaca tool-free, stop→cancelled; tanpa task produksi; UI memakai polling |
| E13 | [native-final-local-verification.json](evidence/native-final-local-verification.json), [native-final-http-smoke.json](evidence/native-final-http-smoke.json) | Full npm test exit 0; native 42 pass/1 skip, satu skip executor Linux; startup/login/state lokal, nol task/model request; secret scan dan private-file ignore lulus |
| E14 | [native-event-source-contract.json](evidence/native-event-source-contract.json) | Source Hermes terpin: queue event konsumtif, heartbeat 10 detik, transport dilepas saat disconnect, tidak ada cursor replay native |
| E15 | [native-event-live.json](evidence/native-event-live.json) | Lima check live: auth event, batch sanitized/dedup, cursor restart reconcile, memory dua giliran pada session sama setelah DATS restart, nol task produksi; dua request advisory tool-free |
| E16 | [native-event-local-verification.json](evidence/native-event-local-verification.json) | Full npm test exit 0; native group 67 pass/1 skip, satu skip executor Linux; private-value publication scan dan Git ignore; bukan GPU QA |
| E17 | [native-chat-live.json](evidence/native-chat-live.json) | Canary terdahulu enam PASS chat staf: auth/CSRF, idempotency, conflict, isolasi PresKal/Router, memory setelah restart lokal; tiga request model, nol task operasional dan perubahan produksi |
| E18 | [native-chat-checkpoint-local.json](evidence/native-chat-checkpoint-local.json), [native-chat-checkpoint-http.json](evidence/native-chat-checkpoint-http.json) | Regresi lokal terbaru dan startup/login/state terisolasi; bukan uji container, native skill install, browser/GPU atau deploy |
| E19 | [native-skills-install-live.json](evidence/native-skills-install-live.json), [replay](evidence/native-skills-install-replay.json), [negative controls](evidence/native-skills-negative-controls.json), [penolakan V1](evidence/native-skills-scan-v1-rejected.json) | Scanner community safe untuk 12 adaptasi; 180 native discovery/load pada 15 profil development; replay tanpa overwrite, tools/config/skill lama tetap; nol request model. Bukan task canary, benchmark, rollback rehearsal atau produksi |
| E20 | [native-skills-local-verification.json](evidence/native-skills-local-verification.json) | `npm test` exit 0 setelah installer ditambahkan ke runner; installer 6 pass/1 skip dan bundle 17 pass/1 skip pada Windows. Bukti native terpisah pada E19; bukan rendering GPU atau sandbox live |
| E21 | [hep031-native-source-review.json](evidence/hep031-native-source-review.json), [native Kanban protocol](NATIVE-KANBAN-PROTOCOL.md) | Source terpin: Python/SQLite task API, no jobs-admin HTTP API; concurrent create race; dry-run dispatch masih menjalankan reclaim. Tidak menjalankan dispatcher/board operasional |
| E22 | `tests/hermes-server-control.test.cjs`, `tests/office-orchestrator.test.cjs`, `tests/hermes-control-api.test.cjs` | GET migration pasif membuktikan runtime belum diinisialisasi dan tiada state/lock; freeze/closed/storage-error guard diuji lokal. Bukan ownership cutover |
| E23 | [hep079-local-browser-baseline.json](evidence/hep079-local-browser-baseline.json), [Playwright trace](evidence/hep079-chrome-local-trace.zip) | Tiga run lokal Chrome/Windows/Intel UHD/headless pada build sama; satu mesin dan loopback. Bukan field performance, perbandingan pre-change atau jaminan GPU/frame-rate |
| E24 | [final-local-verification.json](evidence/final-local-verification.json) | Clean `npm ci`, focused migration tests, full `npm test`, localhost dev-start smoke dan lima pengulangan test konkurensi. Tidak membuktikan staging/produksi/sandbox atau Hermes queue cutover |
