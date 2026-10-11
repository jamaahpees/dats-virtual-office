# Draft PR Automation (Development Fixer)

Modul `scripts/github-pr.cjs` membuat Pull Request otomatis berstatus **draft** di GitHub (`jamaahpees/dats-command-center`) dari patch workspace Fixer yang sudah diverifikasi.

## Prinsip & Safeguards

1. **Draft Saja:** Selalu menggunakan flag `--draft` saat membuat PR. Tidak ada auto-merge dan tidak langsung mengubah production.
2. **Branch Terisolasi:** Setiap branch menggunakan pola `dats/<target>/<taskId>` (misal `dats/preskal/task-1234`). Dilarang keras push langsung ke `main` atau `master`.
3. **Penyaringan Credential:** Konten file dan `edits.json` diperiksa sebelum push. Jika ditemukan private key block, API key pattern (`sk-...`, `ghp_...`), atau inline credentials, push langsung dibatalkan.
4. **Path Terlarang:** Dilarang menyentuh `AGENTS.md`, `.env*`, `node_modules`, direktori rahasia, atau path di luar workspace.
5. **Idempotent:** Jika PR untuk branch yang sama sudah ada, URL PR lama dikembalikan tanpa membuat duplikat.
6. **Injected Runner:** Mendukung dry-run dan custom runner untuk pengujian tanpa jaringan eksternal.

## Penggunaan

```javascript
const { publishDraftPr } = require('./scripts/github-pr.cjs');

const result = await publishDraftPr({
  id: 'task-101',
  target: 'preskal',
  title: 'Perbaiki handler presensi'
});

console.log(result.prUrl); // https://github.com/jamaahpees/dats-command-center/pull/12
```

## Testing

```bash
node tests/github-pr.test.cjs
```

Uji mencakup penolakan credential, path guard, deteksi missing edits, validasi branch, dan mocking CLI GitHub via runner.
