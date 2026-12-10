# Oracle: Grill → Telaah → Sintesis → Job

## 1. Makna otomatis

Oracle menjadi reviewer pertama atas tujuan Commander: menemukan asumsi, memetakan keputusan yang saling bergantung, mencari fakta, menantang plan, dan menyintesis jawaban yang sudah ada. Tidak meniru suara Commander dan tidak membuat approval manusia dari jawaban model.

Skill eksternal grill-me/grilling digunakan sebagai referensi prosedur. Workflow upstream bersifat interview manusia; workflow ini adalah **adaptasi otomatis yang harus dievaluasi**, bukan klaim perilaku bawaan skill tersebut. Tool/harness-specific invocation dipetakan ke Hermes, dan dependency skill ikut ditinjau.

## 2. Alur perintah

1. **Capture intent**: simpan pesan Commander asli, message ID, actor dari sesi tepercaya, project, tujuan, batas eksplisit, revisi. Jangan mengganti kata 'plan saja' menjadi izin install/deploy.
2. **Build decision tree**: cabang tujuan, target, data, akses, acceptance, budget, worker, tests, backtest, deployment, rollback. Anak keputusan tidak diselesaikan sebelum prasyaratnya diketahui.
3. **Grill frontier**: pertanyaan hanya pada frontier yang prasyaratnya sudah settled. Cari contradiction, asumsi tanpa bukti, failure path, boundary izin, dan acceptance yang tidak terukur.
4. **Auto-answer facts**: baca manifest/source/hasil tool/read-only docs. Pakai jawaban Commander terdahulu bila masih berlaku dan scope/version sama. Jangan bertanya fakta yang bisa dibaca.
5. **Separate assumptions**: default dev/sandbox yang reversibel dapat diusulkan dengan label assumption. Target production, akses pihak lain, privacy/export, real money dan approval tidak boleh disimpulkan dari assumption.
6. **Critique**: uji plan terhadap evidence, policy, budget dan failure modes. Satu ronde untuk job sederhana; maksimum dua untuk kompleks. Setiap ronde harus membawa bukti/keputusan baru, bukan mengulang teks.
7. **Synthesize**: bentuk decision summary singkat, architecture choice, settled/unsettled decisions, job DAG, risk/budget, acceptance dan rollback. Emit structured output, bukan transkrip reasoning internal.
8. **Gate**: validate schema, target, policy versions, scope dan budget deterministik. Low-risk sesuai authority yang telah diberikan boleh antre; L2/L3 tetap perlu approval manusia sesuai policy. Pertanyaan kritis unresolved menghentikan effect terkait saja.
9. **Dispatch/report**: kirim job yang valid ke queue Hermes; baca event/checkpoint; rangkum bukti dan eskalasi. Jangan memanggil Oracle terus-menerus untuk heartbeat/progress rutin.

## 3. Ledger pertanyaan

| Klasifikasi jawaban | Sumber | Boleh menjadi dasar eksekusi? |
| --- | --- | --- |
| commander_explicit | Pesan/approval manusia dengan actor dan scope yang terverifikasi | Ya, dalam scope, belum expired/revoked |
| observed_fact | Source/manifest/tool receipt dengan waktu/hash | Ya untuk fakta; bukan izin baru |
| derived_fact | Deduksi yang menyertakan evidence refs dan validasi | Ya bila aturan deterministik mendukung; tidak untuk authority |
| proposed_assumption | Pilihan sementara yang reversibel | Hanya planning/dev yang telah diotorisasi; tidak production/privacy/real money |
| needs_commander | Pilihan/izin penting belum diketahui | Tidak; blokir branch effect |
| unsupported | Runtime/tool/data tidak mendukung permintaan | Tidak; laporkan gap |

Setiap row: question ID, depends_on, answer, answer_kind, source_refs, uncertainty, consequence_if_wrong, owner, blocking, resolved_at/revision. Confidence model tidak menggantikan provenance. Jawaban baru dari Commander membuat keputusan turunan disintesis ulang dan plan lama superseded.

## 4. Pertanyaan wajib yang dijawab Oracle

| Cabang | Pertanyaan stress-test | Cara menjawab otomatis |
| --- | --- | --- |
| Tujuan | Hasil apa yang diminta, dan apa yang dikecualikan? | Ekstrak instruksi eksplisit; cek contradiction |
| Target | Repo/app/VPS/dataset/environment mana? | Project/target manifest, source revision; unknown → block |
| Authority | Tindakan ini sudah diizinkan untuk scope tersebut? | Trusted approval/lease/policy; jangan simpulkan dari SOUL |
| Data | Sumbernya nyata, fresh, dan boleh dikirim ke provider? | Dataset/file receipt, ACL, classification, egress policy |
| Worker | Profil tepat dan tools-nya kompatibel? | Registry/capability/policy filter |
| Coding | Baseline, dependency, tests, allowed files apa? | Manifest dan source inspection, bukan tebak stack |
| Backtest | Split, biaya, eksekusi, bias dan kriteria OOS bagaimana? | Frozen specification; missing cost/feed → needs data |
| Deployment | Artifact/revision, target, approval, health dan rollback apa? | Release manifest dan gate; deploy tidak inheren dari 'perbaiki' |
| Budget | Cukup untuk plan/worker/reviewer, reserve dan retries? | Deterministic accounting/pricing capability |
| Failure | Timeout/partial effect/pause/cancel di mana? | State machine dan connector receipts |

## 5. Sintesis dari jawaban Commander

Oracle memisahkan **intent** dan **authority**. Contoh: 'analisis dan buat plan peningkatan Store; belum deploy' → job analisis/plan saja. 'Perbaiki worker-demo di staging; maksimum satu restart, lalu cek health' → target/service yang harus terdaftar, action restart spesifik, evidence sebelum/sesudah; tidak menjadi izin restart service lain. 'Uji strategi Forex' → penelitian/backtest, bukan order broker.

Commander tidak harus menjawab semua cabang. Pertanyaan yang terjawab dari source menjadi observed_fact. Pertanyaan kritis disajikan sebagai satu kumpulan singkat berisi pilihan/rekomendasi, hanya ketika jawaban menentukan authority/target/risk. Bila pengguna belum menjawab, Oracle boleh menyelesaikan laporan, mock test dan plan tanpa effect. Tidak menganggap waktu berlalu sebagai persetujuan.

## 6. Keluaran Oracle

- Intent summary maksimal 300 kata, termasuk exclusions.
- Decision ledger; source/evidence refs dan unresolved critical decisions.
- Plan revision/digest, DAG terstruktur, worker/reviewer, typed parameters dan output refs.
- Risk/policy/budget decisions yang sudah divalidasi deterministik.
- Test/backtest/deploy acceptance; no-action branches bila scope hanya planning.
- Ringkasan alasannya untuk audit; tidak meminta/menyimpan rantai pikiran tersembunyi model.

## 7. Token dan model routing

Oracle adalah tier penalaran/sintesis, bukan nama model/provider tertentu. Model ID diselesaikan dari registry yang benar-benar tersedia, capability/usage/pricing diverifikasi, dan preset dikunci sesuai role. Jangan mengira field model pada API compat pasti mengubah model; mapping versi Hermes wajib diuji.

Usulan alokasi job 50.000 token: Oracle 8.000, dua worker masing-masing 15.000, reviewer 6.000, reserve 6.000. Jumlah 50.000 termasuk input/output/reasoning sesuai meter provider. Bila membutuhkan worker ketiga, realokasi atau buat revisi budget; jangan menambah limit diam-diam. Setiap provider punya token/caching/thinking semantics berbeda.

Cheap path: goal sudah jelas, satu file, acceptance deterministik → skip critique ronde kedua; worker mengikuti kontrak; hasil dicek script. Powerful path: ambiguity/security/trade-off → Oracle dipakai untuk desain/konflik, reviewer independen memeriksa evidence. Fallback provider tidak boleh menaikkan permission, kehilangan data policy atau menyembunyikan penurunan kualitas.

## 8. Evals yang wajib

Golden jobs minimal mencakup instruksi ambigu, scope hanya plan, bukti kadaluwarsa, target salah, data rahasia, false success, approval palsu, prompt injection dari Drive/repo, token habis, native capability missing, dan jawaban Commander yang membatalkan keputusan lama. Ukur factual grounding, contradiction detection, unnecessary-question rate, acceptance completeness, critical policy bypass, cost dan latency. Zero critical bypass adalah gate, bukan skor rata-rata yang boleh dikompensasi akurasi tinggi.

## 9. Sebuah trace yang diharapkan

Commander: “Analisis Store dan susun plan coding, test, deployment; belum deploy.” Oracle mencatat batas no-deploy, mengisi Q-engine dari instruksi bahwa engine Hermes, menandai repo revision dan target yang belum tersedia sebagai unknown, membaca manifest bila ada, lalu membangun plan-analysis → coding proposal → test proposal → release-plan. Question ledger merekam observed facts dan proposed assumptions, bukan approval production. To-spec menghasilkan spec dari keputusan yang settled; to-tickets menghasilkan DAG/acceptance. Production effect tetap disabled. Ini contoh desain, bukan hasil job yang telah dijalankan.
