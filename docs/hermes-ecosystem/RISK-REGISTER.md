# Risiko dan mitigasi

| Risiko | Dampak | Mitigasi / gate | Status |
| --- | --- | --- | --- |
| Dua dispatcher mengirim pekerjaan sama | Efek ganda | Satu owner; drain dan fence sebelum cutover | Cutover blocked |
| Native API tools default terlalu luas | Akses host/secret tidak sesuai scope | Verifikasi per-profile allowlist dan controller authority | Belum diverifikasi |
| Schema/digest dianggap approval | Eskalasi izin palsu | Validator selalu `executable:false`, `authority_verified:false` | Unit tested |
| SSRF atau secret bocor melalui diagnostik | Akses endpoint asing | IP loopback/Tailscale, fixed path, no redirect, auth env reference, response allowlist | Fixture tested |
| Timeout setelah mutasi diulang | Efek production ganda | Rekonsiliasi operation ID; bukan replay | Native belum diimplementasikan |
| Skill/include bergerak tanpa pin | Instruksi berubah saat job berjalan | Exact revision, recursive closure, hash, canary | Proposal disabled |
| Resource snapshot dianggap kapasitas aman | OOM/overload | Ukur load dan provider budget sebelum menambah concurrency | Belum benchmark |
| Worktree dirty tertimpa rollback | Perubahan pengguna hilang | Hindari reset/clean; rollback hanya diff tahap ini | Perubahan dipertahankan |
| Event native dianggap replay durable | Progres hilang/ganda atau sukses semu sesudah reconnect | Satu reader/run, epoch per run, ring bounded, status snapshot authoritative; tidak replay model turn | Source native diverifikasi, adapter sedang dikerjakan |
| Stream membawa reasoning/secret/tool arguments | Kebocoran data ke browser | Proyeksi allowlist sequence/type saja; bounded parser dan teardown | Verifikasi fixture/live menunggu implementasi |
| Test Windows dianggap bukti Linux/GPU | Klaim safeguard/render keliru | Catat satu O_NOFOLLOW test skipped dan tanpa QA GPU | Terdokumentasi |
