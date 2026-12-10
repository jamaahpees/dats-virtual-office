# Analisis, backtesting, testing dan deployment

## 1. Analisis yang dapat ditindaklanjuti

Intent harus menjadi pertanyaan yang bisa diuji: target, source, periode, hipotesis, ukuran keberhasilan, batas scope dan keputusan yang akan dipengaruhi. Oracle memberi rekomendasi dan kontra-bukti; worker menghitung/menguji. Unknown input tidak diubah menjadi angka fixture tanpa label.

Coding eval dan financial backtest dibedakan. Coding eval mengukur task correctness, tool policy, token/cost dan recovery. Financial backtest mengukur strategi pada historical dataset dengan assumptions execution. Hasil salah satu tidak membuktikan hasil lainnya.

## 2. Backtest contract

| Bagian | Parameter wajib |
| --- | --- |
| Tujuan | Hypothesis, strategy/version, benchmark, acceptance preregistered |
| Data | Provider/license/classification, immutable snapshot/hash, instruments, venue, timeframe, UTC period |
| Quality | Missing/duplicate bars, timezone/session, adjustments, timestamp meaning, volume/liquidity constraints |
| Split | Train/validation/OOS periods fixed chronological; gap/purge sesuai label overlap |
| Execution | Signal availability, order time, fill rule, same-bar ambiguity, bid/ask, fee/spread/slippage/impact/funding |
| Risk | Capital paper, sizing, exposure, max positions, stops, leverage/margin assumptions |
| Experiment | Engine/dependency/config hashes, seeds, parameter bounds, max trials, resource/cost cap |
| Report | Net returns, benchmark, drawdown, risk/exposure, turnover, fees, sample/trade count, stability, limitations |

Cost/fill assumptions wajib sebelum acceptance. Tidak memilih biaya nol atau fill harga close yang tidak bisa diketahui saat order dibuat hanya untuk mempercantik hasil. Spread/funding untuk Forex/Crypto/MT5 harus sesuai data/venue; ketidaktersediaan dicatat, bukan disamakan dengan data live terverifikasi.

## 3. Prosedur

1. Freeze hypothesis/specification, dataset manifest, split dan acceptance sebelum tuning.
2. Validasi data. Catat cleaning/transformation sebagai lineage artifact baru.
3. Jalankan deterministic baseline dan tests yang membuktikan tak ada future data lookahead.
4. Tune hanya pada train/validation dalam trial cap. Simpan semua trials, tidak hanya pemenang.
5. Jalankan frozen candidate pada OOS yang belum dipakai memilih parameter. Jangan retune memakai OOS lalu menyebutnya OOS yang sama.
6. Walk-forward/rolling validation bila sesuai; overlap/embargo mempertimbangkan horizon dan label, bukan angka universal.
7. Stress biaya/latensi/slippage, adverse regimes, liquidity, execution ambiguity; uncertainty interval sesuai sampel.
8. Pertimbangkan analisis selection bias/overfitting seperti PBO/DSR bila jumlah trials/data mendukung; metode, assumptions dan limitations dicatat.
9. Reviewer memeriksa sumber data, time alignment, code, results serta semua trials. Net performance saja bukan acceptance universal.
10. Paper-forward comparison/monitoring sebelum usulan live. Real trading adalah scope/executor/approval terpisah dan tetap disabled pada baseline ini.

Tidak menetapkan Sharpe/profit/winrate universal sebagai jaminan. Threshold disepakati dalam JobSpec penelitian dan dapat menolak kandidat. Dataset fixture hanya memvalidasi engine/tests; tidak menjadi bukti strategi profitable.

## 4. Artifact backtest

dataset-manifest.json, experiment-spec.json, trials.jsonl/parquet, trades.csv/parquet, metrics.json, cost-assumptions.json, leakage-test-report, engine/source/dependency hashes, reviewer report, and concise findings.md. LLM menerima ringkasan tabel/stats dan refs, bukan semua tick atau log. Reproducibility command berasal dari trusted manifest, tidak dari arbitrary shell di hasil model.

## 5. Coding test gates

Static/syntax/schema check → targeted unit/regression → contract/integration fixture → sandbox app tests → authorized staging smoke. Jenis bukti eksplisit: source inspection, fixture, unit/integration, browser, live observation. Exit code 0 pada command yang hanya lint tidak disebut app sehat. Skipped/flaky/known failing tests dicatat.

Trusted verifier memeriksa acceptance asli, dependency locks dan artifacts. Test credentials hanya fixture/test scope. Network-off tests tidak mengambil package/model/browser binary diam-diam. Baseline capture dan malicious-test-change detection melindungi reviewer dari 'test dibuat selalu pass'.

## 6. Deploy contract dan gate

ReleaseSpec: project, source SHA, build/image digest, dependencies/SBOM bila tersedia, manifest/env schema, test+review evidence refs, target environment, expected current release, migration compatibility, exact actions, approved authority, rollout health criteria, observation duration dan rollback digest/steps. Artifact build sekali dan promote digest yang sama; jangan rebuild tanpa evidence/approval baru.

Staging preauthorization hanya berlaku pada recipe/target/revision yang tertera. Production membutuhkan Commander approval yang terikat digest, action, target, expected revision dan policy. Perubahan image/env/DB/migration menginvalidasi binding lama. Deploy executor tidak diberi shell parameter dari worker.

## 7. Urutan rollout

1. Plan-only dan capability/manifest validation.
2. Dry-run/no-op executor pada target terdaftar, tanpa effect.
3. Backup/restore dan rollback readiness; data migration forward/backward strategy eksplisit.
4. Staging deployment dari verified digest → readiness/dependency/smoke checks.
5. Production authority check just-in-time; project/environment lock; rollout/canary bila target mendukung.
6. Observe health/error budget/invariants sesuai window. Receipt menyertakan release ID/digest, waktu dan target.
7. Healthy → verified. Failed → rollback yang telah diotorisasi bila aman. Data loss/destructive migration/ambiguous state → stop, reconcile, kembali ke Commander.

Code rollback tidak otomatis memulihkan perubahan DB. Migration irreversible memerlukan backup, recovery rehearsal dan plan tersendiri. Timeout deployment tidak ditangani dengan menekan deploy lagi; inspect release identity/receipt first.

## 8. Observability dan acceptance ekosistem

Dashboard menampilkan queue depth/age, active leases, blocked reasons, native/extension status, connector readiness, model usage/cost, budget remaining, cache hits, failed tests, unresolved evidence, approval expiry, release state dan stale timestamp. Sanitized aggregate metrics tidak menyimpan prompt/file rahasia.

Alert hanya untuk actionable threshold: failed authority check, imminent budget cap, repeated tool failure, stuck lease, lost receipt, stale evidence, disk/resource pressure, model route discrepancy, rejected production action atau rollback failure. Notifikasi pihak luar merupakan connector/action dengan scope tersendiri; tidak dikirim hanya karena model menulis 'alert'.
