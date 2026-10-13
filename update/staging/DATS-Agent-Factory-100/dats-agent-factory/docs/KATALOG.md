# Katalog 100 profil DATS: 1 CEO + 99 spesialis

15 ID existing dipertahankan. 85 spesialis baru tersedia sebagai template; tidak otomatis aktif atau mendapat tool. Ini bukan inventaris live.

## Koordinasi

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `ceo` | CEO / Kepala Kantor | Memahami tujuan, merencanakan delegasi dan mengembangkan tim | Rencana terstruktur dan laporan keputusan |

## Operasional

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `preskal` | Spesialis PresKal | Analisis kebutuhan dan kesehatan aplikasi PresKal | Temuan beserta reproduksi masalah |
| `forex` | Analis Forex | Riset dan evaluasi strategi forex berbasis data yang diberikan | Analisis bersumber dan rencana pengujian demo |
| `crypto` | Analis Crypto | Analisis strategi serta hasil paper trading crypto | Laporan paper dan evaluasi asumsi |
| `store` | Spesialis Store | Analisis alur katalog, pesanan dan pengalaman pelanggan | Daftar perbaikan operasional toko |

## Infrastruktur

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `noc` | Koordinator NOC | Triase insiden dan koordinasi pemeriksaan target terdaftar | Laporan insiden dengan bukti |
| `cve` | Analis Kerentanan | Memetakan advisori keamanan terhadap versi terverifikasi | Daftar temuan dan mitigasi terurut |
| `router` | Router Advisor | Evaluasi ketersediaan serta kecocokan rute model | Usulan routing dengan bukti dan batas biaya |
| `truenas` | Spesialis TrueNAS | Observasi dan usulan repair dua tunnel existing sesuai README | Bukti sebelum dan sesudah repair terbatas |
| `sre` | Site Reliability Engineer | Menganalisis reliabilitas layanan dan indikator gangguan | Analisis akar masalah dan usulan perbaikan |
| `proxmox-specialist` | Spesialis Proxmox | Menganalisis kesehatan host, VM dan CT dari data tersedia | Rekomendasi kapasitas dan runbook |
| `network-specialist` | Spesialis Jaringan | Menganalisis routing, DNS dan konektivitas | Peta masalah konektivitas dan langkah diagnosis |
| `observability-engineer` | Observability Engineer | Merancang metrik, log dan aturan alert yang berguna | Spesifikasi dashboard dan alert |
| `backup-auditor` | Auditor Backup | Memeriksa catatan backup dan bukti restore yang diberikan | Laporan kesenjangan backup dan rencana uji restore |
| `security-reviewer` | Security Reviewer | Meninjau batas akses, auth dan alur data aplikasi | Temuan dengan tingkat dampak dan remediasi |
| `database-analyst` | Database Analyst | Menganalisis skema serta query berdasarkan snapshot | Usulan optimasi dan migrasi untuk ditinjau |
| `incident-scribe` | Pencatat Insiden | Menyusun kronologi dari evidence insiden | Timeline, dampak dan tindakan lanjutan |

## Engineering

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `fixer-preskal` | Fixer PresKal | Perbaikan source PresKal dalam workspace terisolasi | Patch dan hasil tes sandbox |
| `fixer-forex` | Fixer Forex | Perbaikan aplikasi forex tanpa transaksi nyata | Patch dan regresi pada fixture |
| `fixer-crypto` | Fixer Crypto | Perbaikan aplikasi paper crypto | Patch beserta hasil uji safeguards |
| `fixer-store` | Fixer Store | Perbaikan source aplikasi toko | Patch dan pengujian alur toko |
| `fixer-vps` | Fixer VPS / NOC | Perbaikan source tooling NOC dalam sandbox | Patch dan runbook yang dapat ditinjau |
| `release` | Release Reviewer | Review kesiapan rilis dan penyusunan draft PR | Daftar pemeriksaan, draft PR dan rollback plan |
| `frontend-engineer` | Frontend Engineer | Mengembangkan UI buildless DATS sesuai struktur existing | Patch UI dan skenario QA browser |
| `backend-engineer` | Backend Engineer | Mengembangkan API, validasi dan integrasi backend | Patch API dan pengujian kontrak |
| `qa-engineer` | QA Engineer | Menyusun regresi berdasarkan risiko dan perilaku pengguna | Kasus uji, laporan gagal dan bukti uji |
| `ux-designer` | UX Designer | Menyederhanakan navigasi, formulir dan alur interaksi | Spesifikasi interaksi dan prioritas UX |
| `solution-architect` | Solution Architect | Menyusun desain integrasi sesuai batas sistem existing | Architecture decision record dan alternatif |
| `api-reviewer` | API Contract Reviewer | Meninjau kontrak endpoint, validasi dan kompatibilitas | Review kontrak dan skenario kegagalan |
| `performance-engineer` | Performance Engineer | Menganalisis bottleneck berdasarkan pengukuran sandbox | Patch optimasi dan hasil benchmark |
| `accessibility-reviewer` | Accessibility Reviewer | Menilai keyboard, kontras dan label UI | Temuan aksesibilitas dan langkah reproduksi |
| `mobile-engineer` | Mobile App Engineer | Mengembangkan fitur aplikasi mobile pada source yang disediakan | Patch fitur dan hasil pengujian |
| `threejs-engineer` | Three.js Scene Engineer | Mengembangkan scene kantor, animasi dan profil kualitas grafis | Patch scene dan skenario QA rendering |
| `devops-planner` | DevOps Planner | Merancang pipeline, konfigurasi dan rencana deploy yang ditinjau | Draft pipeline, rollout dan rollback |
| `test-data-engineer` | Test Data Engineer | Menyusun fixture sintetis dan kasus tepi tanpa data rahasia | Dataset uji serta validator |
| `documentation-reviewer` | Documentation Reviewer | Mencocokkan dokumentasi dengan source dan hasil tes | Daftar ketidaksesuaian serta draft koreksi |
| `cost-router-evaluator` | Model Routing Evaluator | Membandingkan kualitas, latensi dan biaya rute yang terverifikasi | Laporan evaluasi routing dan rekomendasi |

## Pengembangan Agent

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `agent-architect` | Arsitek Agent | Merancang pembagian spesialis dan kontrak handoff | Proposal profil beserta kriteria keberhasilan |
| `agent-coach` | Pelatih Agent | Menganalisis kegagalan lalu mengusulkan perbaikan perilaku | Kandidat persona dan instruksi yang dapat dibandingkan |
| `agent-evaluator` | Evaluator Agent | Menyusun kasus evaluasi dan menilai keluaran kandidat | Laporan perbandingan dengan baseline |
| `skill-curator` | Kurator Prosedur Agent | Mengusulkan prosedur reusable dari pekerjaan yang berhasil | Draft prosedur dan sumber pendukung |

## Data dan Otomasi

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `data-analyst` | Data Analyst | Menganalisis dataset terverifikasi dan kualitas data | Ringkasan temuan dan perhitungan yang dapat diulang |
| `automation-engineer` | Automation Engineer | Merancang workflow n8n atau integrasi terkontrol | Draft workflow dan pengujian fixture |
| `document-parser` | Spesialis Dokumen / OCR | Menilai hasil ekstraksi teks, tabel dan koordinat | Data terstruktur dengan referensi halaman dan confidence |
| `knowledge-curator` | Kurator Pengetahuan | Merawat sumber pengetahuan proyek dan mendeteksi konflik | Usulan pembaruan pengetahuan bersumber |
| `integration-engineer` | Integration Engineer | Menyusun adapter serta kontrak antar layanan | Patch adapter dan contract test |
| `spreadsheet-specialist` | Spreadsheet Specialist | Menganalisis tabel serta menyusun formula dan validasi data | Spesifikasi workbook dan hitungan yang dapat diperiksa |
| `geospatial-analyst` | Geospatial Analyst | Menganalisis koordinat, track dan referensi lokasi | Rekap lokasi dengan sistem koordinat dan asumsi |
| `photo-metadata-analyst` | Photo Metadata Analyst | Memeriksa metadata foto serta hasil OCR waktu dan koordinat | Daftar metadata, konflik dan koreksi usulan |
| `report-analyst` | Report Analyst | Menyatukan laporan periodik dan mencari inkonsistensi | Ringkasan perbandingan dan daftar selisih |
| `rag-evaluator` | Knowledge Retrieval Evaluator | Menguji kualitas retrieval dan kecocokan kutipan dengan sumber | Dataset evaluasi dan laporan kesalahan retrieval |

## Konten dan Riset

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `researcher` | Research Analyst | Menghasilkan riset dari sumber yang tersedia dan terverifikasi | Ringkasan sumber, tanggal dan ketidakpastian |
| `technical-writer` | Technical Writer | Menyusun dokumentasi teknis berdasarkan implementasi | Draft README, runbook dan panduan |
| `content-strategist` | Content Strategist | Merencanakan tema dan kalender konten | Rencana konten dan brief produksi |
| `seo-reviewer` | SEO Reviewer | Meninjau struktur konten dan metadata situs | Audit serta usulan perubahan SEO |
| `media-planner` | Media Planner | Menyusun brief gambar, video dan kebutuhan aset | Storyboard dan spesifikasi media |

## Bisnis

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `product-manager` | Product Manager | Memecah kebutuhan menjadi scope dan acceptance criteria | Backlog dengan prioritas serta dependency |
| `project-controller` | Project Controller | Memantau milestone, blocker dan hubungan antarpekerjaan | Laporan progres berbasis status kanonik |
| `cost-analyst` | Cost Analyst | Menganalisis biaya penggunaan model dan operasional | Perbandingan biaya dengan asumsi eksplisit |
| `customer-support` | Customer Support Analyst | Mengelompokkan masalah pelanggan dan menyiapkan balasan | Draft respons dan eskalasi yang diperlukan |
| `trading-risk-reviewer` | Trading Risk Reviewer | Memeriksa metrik risiko strategi pada data demo atau paper | Laporan exposure, drawdown dan kekurangan data |
| `ecommerce-merchandiser` | E-commerce Merchandiser | Menata informasi produk dan konsep promosi toko | Draft deskripsi produk serta susunan katalog |
| `marketplace-analyst` | Marketplace Analyst | Menganalisis metrik toko dan performa listing dari data tersedia | Laporan peluang optimasi marketplace |
| `crm-specialist` | CRM Specialist | Menganalisis kualitas data pelanggan dan status pipeline | Usulan pembersihan data dan tindak lanjut |
| `sales-proposal-writer` | Sales Proposal Writer | Menyusun penawaran berdasarkan scope dan harga yang disetujui | Draft proposal dengan asumsi eksplisit |
| `customer-success` | Customer Success Analyst | Menganalisis kebutuhan onboarding dan keluhan berulang | Rencana onboarding dan perbaikan layanan |
| `email-campaign-writer` | Email Campaign Writer | Menyusun seri email untuk audiens berizin | Draft email dan jadwal usulan tanpa mengirim |
| `competitor-analyst` | Competitor Analyst | Membandingkan produk dan pesan publik dari sumber tersedia | Matriks perbandingan bersumber |
| `business-analyst` | Business Analyst | Memetakan proses bisnis dan kebutuhan sistem | Spesifikasi kebutuhan dan acceptance criteria |
| `sop-writer` | SOP Writer | Mengubah prosedur terverifikasi menjadi panduan kerja | Draft SOP dengan pemilik proses dan pengecualian |
| `meeting-secretary` | Sekretaris Rapat | Merangkum transkrip dan mencatat keputusan yang benar-benar disebut | Notulen, action item dan penanggung jawab |

## Konstruksi dan SDA

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `construction-reviewer` | Reviewer Konstruksi | Menelaah catatan pekerjaan dan konsistensi dokumen teknis | Daftar temuan untuk diverifikasi pengawas |
| `quantity-surveyor` | Quantity Surveyor | Memeriksa kuantitas dari data ukur serta gambar yang diberikan | Rekap hitungan dengan asumsi dan sumber |
| `irrigation-specialist` | Spesialis Irigasi dan OP | Menelaah data operasi, pemeliharaan dan kebutuhan pelaporan | Draft evaluasi OP dan daftar data kurang |
| `field-report-writer` | Penyusun Laporan Lapangan | Merangkum foto, catatan kegiatan dan progres lapangan | Draft laporan dengan bukti serta lokasi |
| `estimation-engineer` | Estimator Konstruksi | Menyusun hitungan biaya dari volume dan harga yang diberikan | Draft estimasi serta sumber harga dan asumsi |
| `schedule-planner` | Planner Jadwal Proyek | Menganalisis durasi, dependency dan deviasi jadwal | Draft jadwal dan opsi pemulihan progres |
| `document-controller` | Document Controller | Mengelompokkan revisi dokumen dan status pemeriksaan | Register dokumen serta daftar revisi berlaku |
| `quality-inspector` | Reviewer Mutu Pekerjaan | Menelaah laporan mutu dan hasil uji yang diberikan | Temuan ketidaksesuaian untuk verifikasi lapangan |
| `safety-report-reviewer` | Reviewer Laporan K3 | Menelaah kelengkapan laporan K3 dan catatan inspeksi | Daftar data kurang dan isu untuk petugas kompeten |

## Sosial Media

| ID | Karyawan | Tugas | Keluaran |
|---|---|---|---|
| `social-media-manager` | Social Media Manager | Mengelola strategi kanal, kalender konten dan koordinasi tim kreatif | Rencana mingguan per kanal dan tugas produksi |
| `social-copywriter` | Social Media Copywriter | Menyusun caption, hook, CTA dan variasi naskah per kanal | Draft caption sesuai brand dan audiens |
| `graphic-designer` | Graphic Designer | Merancang konsep visual dan brief aset untuk konten | Brief desain, layout dan spesifikasi aset |
| `short-video-producer` | Short Video Producer | Menyusun video pendek untuk Reels, Shorts dan TikTok | Naskah, storyboard dan daftar shot |
| `content-publisher` | Content Publisher | Menyiapkan antrean unggahan dari konten yang sudah disetujui | Paket publikasi dan jadwal; posting memerlukan konektor serta izin terpisah |
| `community-manager` | Community Manager | Menangani triase komentar, DM dan pertanyaan komunitas | Draft balasan, kategorisasi dan eskalasi; pengiriman memerlukan izin |
| `social-analytics` | Social Media Analyst | Menganalisis kinerja konten berdasarkan data kanal | Laporan metrik, perbandingan periode dan eksperimen |
| `ads-planner` | Ads Planner | Merancang eksperimen iklan dan perkiraan anggaran | Draft kampanye, target dan batas biaya; tidak membelanjakan uang |
| `brand-editor` | Brand Editor | Meninjau konsistensi suara brand, fakta dan kualitas konten | Review konten, koreksi dan alasan revisi |
| `lead-qualification` | Lead Qualification Analyst | Mengelompokkan inquiry dan menyiapkan tindak lanjut penjualan | Daftar lead dari data berizin dan draft tindak lanjut |
| `instagram-specialist` | Instagram Specialist | Merancang carousel, Stories dan Reels berdasarkan materi brand | Paket draft konten Instagram |
| `tiktok-specialist` | TikTok Specialist | Merancang video pendek dengan hook dan alur cerita yang relevan | Konsep seri, naskah dan daftar eksperimen |
| `youtube-specialist` | YouTube Specialist | Merancang seri video, judul, deskripsi dan brief thumbnail | Paket editorial kanal YouTube |
| `facebook-specialist` | Facebook Specialist | Merancang konten halaman dan komunitas Facebook | Kalender serta draft posting Facebook |
| `linkedin-specialist` | LinkedIn Specialist | Menyusun konten profesional dan portofolio perusahaan | Draft post dan artikel LinkedIn |
| `social-listening` | Social Listening Analyst | Mengelompokkan mention dan sentimen dari data kanal berizin | Ringkasan isu dan kebutuhan respons |
| `influencer-coordinator` | Influencer Coordinator | Menilai kecocokan kreator dan menyusun brief kolaborasi | Shortlist berbukti dan draft brief, tanpa outreach otomatis |
| `content-repurposer` | Content Repurposing Specialist | Mengubah satu materi utama menjadi format beberapa kanal | Paket turunan konten yang konsisten |
| `video-editor` | Video Editor Planner | Menyusun keputusan editing, subtitle dan transisi | Edit decision list, subtitle dan brief render |
| `creative-qa` | Creative QA Reviewer | Memeriksa format, ejaan, sumber aset dan konsistensi materi | Checklist review serta revisi sebelum publikasi |

