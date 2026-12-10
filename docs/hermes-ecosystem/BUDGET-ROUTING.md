# Budget, usage dan routing lokal

`scripts/hermes-budget-router.cjs` menyediakan extension ledger SQLite. Ledger tidak menjalankan model, membuat native task, mengubah izin atau menyediakan rate card. Task tetap dimiliki engine existing.

## Kontrak backend

`createBudgetLedger({filename, verifyReceipt})` memakai transaksi `BEGIN IMMEDIATE`, WAL dan busy timeout. `createParent({id,specDigest,tokenLimit,costLimitMicros})` mengikat ceiling pada immutable spec. `reserve({id,parentId,tokens,costMicros,role,requestDigest})` menerima role `oracle`, `worker`, `reviewer`, `reserve`; seluruh alokasi dijumlahkan sebelum diterima. Ceiling integer micro-currency mengikuti satu unit billing operator untuk satu parent; jangan mencampur currency.

`settle({reservationId,receiptId,receiptDigest,usage,provenance,runId})` menerima normalized `usage:{totalTokens,costMicros}`. Hitung digest dengan ekspor `digest` atas seluruh receipt kecuali field digest. Backend harus menyediakan verifier yang mencocokkan receipt dengan hasil adapter provider, native run dan immutable spec/request. Default verifier menolak actual usage: semua unknown/unverified dibebankan sebesar reservasi penuh. Digest hanya integritas, bukan bukti provider atau otorisasi. Jangan menjumlahkan reasoning/cache dua kali: normalisasi berdasarkan meter provider yang telah diverifikasi di adapter.

Actual overage tetap dicatat dan membekukan parent; `assertEffectAllowed(parentId)` wajib dipanggil oleh executor sebelum efek berikutnya. Settlement ulang identik aman; receipt tidak dapat dipakai dua reservation. Tidak ada auto-unfreeze, pemberian budget tambahan diam-diam atau refund unknown.

Reservasi harus memiliki token dan cost positif; unknown billing tidak boleh dianggap gratis. Agregat ekstrem disaturasi pada integer maksimum aman untuk tampilan, sementara overage per reservasi tetap membekukan parent dan receipt tetap tersimpan.

## Routing dan benchmark

`selectRoute` hanya memilih inventory backend dengan bukti `status:verified`; combo harus persis `dashboard-ceo-oracle`, `dashboard-low`, `dashboard-medium`, `dashboard-high`. Inventory menyertakan capability, context nyata, data classification dan evidence digest. Fallback memakai binding spec/authority/policy/target yang sama dan tidak menurunkan persyaratan. Model di dalam combo belum diinventarisasi langsung oleh modul ini; tidak ada asumsi context 1M.

`compareUsageReceipts` membutuhkan usage terverifikasi, golden dataset/spec/acceptance/meter yang sama, quality lulus dan zero critical bypass. Fixture tidak dibandingkan dengan live. Selisih hasil fixture bukan klaim penghematan produksi. Cache provider, Drive dan API eksternal belum diaktifkan oleh modul ini.

`validateProviderResponse` memvalidasi envelope adapter `{model,providerReceiptId,output,usage}` terhadap route terpilih, readiness berbukti, quota dan validator schema backend. Output JSON cacat atau model melenceng ditolak. Normalisasi usage hanya melalui adapter trusted; missing cost/meter menjadi unknown. Envelope ini kontrak extension, bukan endpoint atau format native Gemini/9Router yang dikarang. Direct provider probe belum dilakukan.

## Verifikasi

Jalankan `node --test tests/hermes-budget-router.test.cjs`. Tes meliputi reopen, replay/double charge, overage, aggregate parent, dua SQLite writer bersamaan, routing dan benchmark. Bukti ini bersifat lokal; receipt provider nyata dan metering lintas combo masih memerlukan canary terotorisasi.
