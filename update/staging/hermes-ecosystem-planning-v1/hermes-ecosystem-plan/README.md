# Hermes Ecosystem Planning Pack — v1.1

Tanggal: 13 Oktober 2026 · Commander: Achmad · Zona waktu tampilan/jadwal: Asia/Makassar.

Paket ini adalah **blueprint dan backlog implementasi**, dengan schema/contoh konfigurasi untuk coding berikutnya. Tidak memasang skill, menghubungi VPS, menjalankan Hermes, backtesting, transaksi, atau deploy. Tidak membahas model objek maupun scene 3D.

Keputusan inti: Hermes memiliki ekosistem agent, sesi, memory, orkestrasi dan lifecycle. Dashboard adalah klien chat gateway dan proyeksi state. Backend dashboard mempertahankan autentikasi/transport, bukan planner/queue kedua. Guard operasional dijalankan oleh extension Hermes dan executor yang tepercaya, bukan oleh kalimat SOUL saja.

Katalog awal 100 profil (1 CEO/Oracle + 99 spesialis) bersifat dinamis: create/edit/aktif/nonaktif/archive dapat menambah profil ke-101 dan seterusnya. Jumlah profil tidak sama dengan jumlah proses/worker serentak. Default usulan: maksimum 3 job worker, satu writer aktif per profile home; sesuaikan setelah inventory VPS.

## Cara membaca

| Berkas | Isi |
| --- | --- |
| MASTER-PLAN.md | Blueprint inti, kepemilikan state, tahapan dan kriteria penerimaan |
| ORACLE-GRILL-SYNTHESIS.md | Telaah otomatis, evidence, jawaban Commander, sintesis dan budget |
| SAFEGUARD.md | Matriks risiko, policy, approval, sandbox, recovery dan audit |
| WORKER-VPS-ENV.md | Topologi, setup coding worker, inventory dan parameter |
| DATA-API.md | Struktur data, chat, Gemini, GDrive dan kontrak integrasi |
| BACKTEST-DEPLOY.md | Analisis, dataset, backtesting, staging, production dan rollback |
| SEVEN-SKILLS-HERMES.md | Tujuh pilihan Commander: role/trigger/dependensi/gate dan status belum installed |
| SKILLS-SETUP.md | Kurasi repository eksternal, instalasi selektif, pinning dan evaluasi |
| TODO-ROADMAP.md / TODO.csv / todo.json | Urutan coding, owner, dependensi, acceptance dan bukti |
| schemas/ | Kontrak job dan ledger pertanyaan, bukan implementasi policy |
| examples/ | Job, ledger, manifest worker/target, policy dan connector contoh |
| env/ | ENV template dengan secret kosong; variabel extension diberi label |
| CODEX-HANDOFF.md | Instruksi untuk mengimplementasikan tahap P0 dahulu |
| SOURCES.md | Sumber primer dan pemisahan fakta/usulan |

Baca MASTER-PLAN lalu ORACLE-GRILL-SYNTHESIS dan TODO. Template belum siap dipakai production: model ID, commit pin, target, secret reference dan runtime capability harus diisi dari inventory. Valid JSON/Schema bukan bukti safeguard atau integrasi sudah berjalan.

## Pemeriksaan paket planning

Validator hanya memeriksa schema/contoh/DAG, tidak menghubungi Hermes atau VPS.

```bash
python -m venv .venv
# Linux: source .venv/bin/activate
# Windows: .venv\Scripts\activate
python -m pip install -r requirements-validation.txt
python tools/validate-plan.py
```

Hasil pemeriksaan awal ada pada PLAN-VALIDATION.md/json. Policy enforcement dan runtime integrations tetap pekerjaan backlog, bukan hasil validator ini.

## Perubahan v1.1

Tujuh skill Commander telah dipetakan ke Hermes dengan routing metadata, 12 kasus selection statis, remote guideline pinning, dan delapan TODO tambahan (total 80). Tidak ada instalasi runtime. Lihat SEVEN-SKILLS-HERMES.md dan CHANGELOG.md.
