# VPS Observer (read-only production observation)

Adapter yang mengumpulkan bukti `service`, `errors`, dan `dependencies` dari host tepercaya agar `application_health` di orkestrasi bisa selesai dengan bukti nyata, bukan asumsi model.

## Prinsip

- Hanya menjalankan argv tetap dari whitelist (`systemctl is-active`, `docker inspect --format {{.State.Running}}`, `docker logs --since 120s --tail 200`, `journalctl --since '2 minutes ago' -n 200 --no-pager -o cat`, `zfs list -H`, `ss -ltn`). Tidak ada shell input bebas.
- Tidak ada secret di repo. `config/vps-targets.json` hanya berisi host default, user, nama env credential, dan daftar checks.
- Host wajib IPv4 Tailscale (`100.64.0.0/10`) dan host key wajib dipin (`SHA256:...`) kalau diberikan.
- Output dibatasi 8 KiB per check; baris log yang memuat pola sensitif disaring sebelum disimpan.

## Konfigurasi

`config/vps-targets.json` mendefinisikan target `preskal`, `router`, dan `truenas`. Contoh satu target:

```json
"preskal": {
  "agent": "preskal",
  "url": "https://preskal.hanzserver.online/",
  "transport": "ssh",
  "hostEnv": "DATS_VPS_PRESKAL_HOST",
  "hostDefault": "100.74.78.52",
  "user": "root",
  "authEnv": "DATS_VPS_PRESKAL_KEY",
  "hostKeyEnv": "DATS_VPS_PRESKAL_HOSTKEY",
  "checks": [
    {"kind": "service", "runner": "systemctl", "unit": "nginx"},
    {"kind": "errors", "runner": "journalctl", "unit": "nginx", "lines": 200},
    {"kind": "dependencies", "runner": "tcp", "host": "127.0.0.1", "port": 22999}
  ]
}
```

## Cara aktif

1. Salin `.env.example`, isi `.env.local` dengan path key SSH dan host key pin per target.
2. Orkestrator memakai observer hanya ketika minimal satu target punya credential terkonfigurasi (`configuredObserveTargets()`), jadi default tetap nonaktif dan tidak mengubah alur tanpa credential.
3. Jalankan `npm run dev`. Buka **Pekerjaan Hermes**, kirim `preskal aman}`, lalu konfirmasi.

## Integrasi dengan orkestrasi

`scripts/office-orchestrator.cjs` memanggil observer saat task `application_health` mulai, sebelum worker Hermes dipanggil. Evidence observer digabung ke task, lalu worker menganalisis semua evidence. Task hanya selesai kalau `http`, `service`, `errors`, dan `dependencies` semuanya `verified: true`. Log error hanya dinilai dalam jendela dua menit agar kegagalan lama tidak menandai layanan sehat sebagai rusak. Evidence log juga menyertakan `status` (`healthy`, `unhealthy`, atau `unknown`) dan `reason`; jendela log yang berhasil dibaca tanpa pesan berarti tidak ada error terbaru. Log terpotong atau gagal dibaca tetap `unknown` dan tidak dapat menyelesaikan health check. Kalau observer gagal atau credential belum diisi, evidence service/errors tidak ada dan task otomatis naik eskalasi — tidak pernah dianggap sehat.

## Tes

```bash
node tests/vps-observer.test.cjs
node tests/office-orchestrator.test.cjs
```

`tests/vps-observer.test.cjs` menguji normalisasi evidence, verifikasi port dari output `ss`, deteksi error plus penyaringan baris sensitif, kembalinya null tanpa credential, dan penolakan payload tak dikenal di bridge Python.

## Yang tidak dilakukan

- Tidak ada mutasi production, tidak ada restart service, tidak ada penulisan ke host.
- Tidak menjalankan perintah dari prompt atau task; argv berasal dari config yang tervalidasi.
- TrueNAS/CT104 sebagian butuh hop Proxmox; observer ini SSH langsung ke IP Tailscale. Kalau hop diperlukan, tambahkan transport baru di config dan runner terpisah, jangan memperluas argv whitelist dengan input bebas.

## Status produksi

Observer dengan jendela log dua menit dideploy ke CT105 pada 2026-10-12. Dashboard terverifikasi melalui Tailnet di `100.84.59.110:12801`; listener tidak memakai loopback atau wildcard. Backup source tersimpan di `/opt/dats-command-center-backups/20261012T012312Z-1030571` pada CT105.
