# Job Contract — VM Muse ⇄ CT105

Komunikasi antara Hermes (VM Muse, otak) dan worker (CT105, tangan) berlangsung lewat **GitHub sebagai broker**. Format file:

- `jobs/<jobId>/JOB.json` — dibuat VM Muse, ditarik CT105
- `jobs/<jobId>/HASIL.json` — dibuat CT105, dibaca VM Muse
- `jobs/<jobId>/logs/<n>.log` — log runtime (opsional)
- `jobs/<jobId>/artifacts/*` — hasil biner/teks (opsional)
- `jobs/<jobId>/LOCK` — ditulis CT105 saat mulai eksekusi (atomic claim)

## JOB.json

```json
{
  "id": "job-2026-12-10-001",
  "createdAt": "2026-12-10T13:00:00Z",
  "createdBy": "muse-vm",
  "objective": "Deploy fitur Y ke CT105 dan laporkan hasil",
  "skills": ["release_plan", "application_health"],
  "params": {
    "branch": "feat/fitur-y",
    "target": "ct105"
  },
  "timeoutSeconds": 900,
  "budget": { "maxCostMicros": 500000, "maxTokens": 200000 },
  "status": "queued"
}
```

Field wajib: `id`, `createdAt`, `createdBy`, `objective`, `skills`, `params`, `status`.
`status` ∈ `queued` | `claimed` | `running` | `done` | `failed` | `timeout` | `cancelled`.

## HASIL.json

```json
{
  "jobId": "job-2026-12-10-001",
  "status": "done",
  "finishedAt": "2026-12-10T13:14:55Z",
  "worker": "ct105",
  "summary": "Build sukses, deploy selesai, 1 service restart.",
  "evidence": [
    { "type": "http", "target": "http://127.0.0.1:12801", "status": 200, "verified": true },
    { "type": "service", "name": "dats-command-center", "active": true }
  ],
  "artifacts": ["artifacts/build-report.txt"],
  "nextAction": null
}
```

`evidence` mengikuti pola bawaan `office-orchestrator.cjs`: hanya type terkenal yang dipakai (`http`, `service`, `errors`, `dependencies`, `storage-host`, `docker-storage`, `tunnel-observation`, `container-storage`).

## Alur state

```
VM Muse                          CT105
  ├─ buat JOB.json (status:queued) ─┐
  │                                 │ git pull
  ├─ polling baca HASIL.json ◄──────┼─ cek job baru → tulis LOCK
  │                                 ├─ ubah status: running
  │                                 ├─ eksekusi (skill tertentu)
  │                                 ├─ push HASIL.json + logs
  │                                 └─ ubah status: done|failed|timeout
```

## Konvensi

- Satu `jobId` = satu folder; tidak pernah diubah isi `JOB.json` setelah `claimed` kecuali field `status`.
- CT105 hanya boleh menerima job yang `status:queued` dan belum ada `LOCK`.
- VM Muse melakukan polling minimal setiap 60 detik (cron Hermes).
- Setiap perubahan status di-commit dengan pesan `job(<id>): <aksi>`.
- Retensi: job selesai >30 hari dihapus (belum diotomasi).
