# Catatan keputusan

| ID | Keputusan | Dasar / implikasi |
| --- | --- | --- |
| ADR-01 | Paket 1.1 adalah rancangan, bukan runtime terinstal | 80 TODO upstream seluruhnya planned; tracking lokal terpisah |
| ADR-02 | Jangan cutover tanpa readiness native | Default capability endpoint tidak terjangkau; source presence tidak cukup |
| ADR-03 | Tambahkan diagnostik read-only tanpa scheduler kedua | Owner task existing dipertahankan; tidak ada POST runs atau perubahan service |
| ADR-04 | Validator kontrak bukan authority | Actor/grant/scope diikat digest, tetapi grant/identity/revocation harus diverifikasi controller runtime |
| ADR-05 | Fingerprint custom diberi nama `hep-canonical-json-v1` | Sorted keys, UTF-8, compact JSON, urutan array tetap; bukan klaim implementasi RFC 8785 lintas bahasa |
| ADR-06 | Jangan aktifkan native tools default | Per-profile permission dan secret boundary harus diuji sebelum native session/run |
| ADR-07 | Tujuh skill tetap disabled proposal | Pin, lisensi, closure, quarantine, fresh-session loading dan canary belum dibuktikan |
| ADR-08 | Dashboard belum deploy | Finalisasi source lokal; publikasi belum diubah. Setup runtime development LAN kemudian diizinkan pengguna |
| ADR-09 | Runtime development pengganti melalui LAN | Host pengguna dipin; API/9Router melalui Tailscale; CT105 lama dipertahankan |
| ADR-10 | Custom provider memakai key_env eksplisit | Root dan 15 profil memakai OPENAI_API_KEY; menghindari placeholder no-key-required dan 401 |
| ADR-11 | Canary memvalidasi isi respons | Alias combo atau transport berhasil tidak cukup; CEO harus menghasilkan JSON tepat |
| ADR-12 | Advisory event cursor hanya milik proyeksi gateway | Native `_handle_run_events` memakai queue konsumtif dan drop transport saat disconnect; tidak menerima cursor replay. Epoch per run dan ring bounded, gap/restart selalu snapshot reconcile |
| ADR-13 | Progress event tidak membawa private text atau menyelesaikan task | Gateway hanya mengirim sequence/type allowlist; output sukses tetap divalidasi oleh snapshot native existing |

ADR-02/03 mencatat kondisi fondasi awal. Checkpoint terbaru: native API Tailscale tersedia, tetapi readiness run/session/dispatcher masih perlu acceptance terpisah. Service development baru aktif; tidak ada deployment dashboard atau cutover queue.
