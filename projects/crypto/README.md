# SolQuant | Autonomous Solana LP & Memecoin Trading Engine

Autonomous high-frequency trading bot & concentrated liquidity manager on Solana, powered by **LLMQuant** fundamental research, microstructure quant signals, and real-time Web Dashboard.

---

## Fitur Utama

1. **Solana Concentrated LP Bot (Meteora DLMM & Raydium CLMM)**
   - **Automated Rebalancing**: Mendeteksi saat harga keluar dari rentang bin aktif atau mendekati batas toleransi.
   - **Impermanent Loss (IL) Monitor**: Menghitung secara matematis rasio kerugian impermanent vs perolehan fee yield secara real-time.
   - **Auto-Compounding**: Otomatis menggabungkan fee yang terkumpul kembali ke pokok likuiditas.
   - **Emergency Withdrawal**: Otomatis menarik likuiditas jika kerugian IL melampaui batas toleransi (default: 8%).

2. **Solana Memecoin Screener & RugCheck Audit**
   - **Real-Time Stream**: Memindai token baru & trending dari Pump.fun, Raydium, dan Meteora via DexScreener API.
   - **Safety Audit**:
     - Memeriksa RugCheck API untuk skor bahaya (<500 aman).
     - Memverifikasi *Mint Authority* dan *Freeze Authority* telah direvoke (anti-honeypot & anti-inflasi).
     - Mendeteksi konsentrasi Top 10 Holders (<25% untuk mencegah dev sybil dump).
     - Memverifikasi likuiditas terkunci atau terbakar (burned/locked >85%).

3. **Fundamental Quant & LLM Narrative Intelligence (LLMQuant)**
   - **Order Flow Imbalance (OFI)**: Menganalisa dominasi volume beli vs jual dalam rentang 5 menit.
   - **Volume Acceleration**: Mengukur lonjakan volume saat ini dibandingkan rata-rata volume per jam.
   - **LLMQuant Reasoning Engine**: Mengintegrasikan framework `llmquant-crypto` untuk klasifikasi narasi (AI Agents, Memecoin Kultus Solana, Utilitas), sentimen, dan skor konfidensi.

4. **Automated Execution Engine (Entry & Exit)**
   - **Jupiter Swap API v6 & Jito MEV**: Eksekusi instan dengan rute swap terbaik dan perlindungan anti-sandwiching / front-run via Jito MEV bundle tips.
   - **Take Profit (TP) Ladder**:
     - TP 1: Jual 35% pada keuntungan **+50%**
     - TP 2: Jual 35% pada keuntungan **+100% (2x)**
     - TP 3: Jual 20% pada keuntungan **+250% (3.5x)**
     - Sisa 10% disimpan sebagai *Moonbag*.
   - **Dynamic Trailing Stop Loss**:
     - Hard Stop awal: **-15%**.
     - Otomatis aktif setelah profit mencapai **+25%**.
     - Melakukan auto-sell jika harga mengalami koreksi **12%** dari titik tertinggi (peak high-water mark).
   - **Emergency Liquidity Drain Exit**:
     - Jika dev / pool menguras likuiditas >30% dalam waktu singkat, bot otomatis melakukan panic-sell instan untuk menyelamatkan modal.

5. **Web Dashboard Interaktif**
   - Tampilan visual dark-mode bergaya terminal kuantitatif.
   - Grafik rentang harga LP aktif, status perolehan fee & IL.
   - Stream memecoin screener real-time dengan skor quant dan audit keselamatan.
   - Tabel posisi aktif, PnL real-time, dan status trailing stop.
   - Tombol kontrol manual: Scan instan, Auto-Trade ON/OFF, Rebalance LP manual.

---

## Cara Menjalankan

### 1. Menjalankan Web Dashboard & Autonomous Bot
Cukup jalankan perintah berikut di terminal:
```bash
python run.py
```
Buka bot dari Office melalui **Pekerjaan → Crypto** setelah login Commander. Port `8080` dicadangkan dan tidak digunakan. Jalankan service bot di loopback agar hanya relay Office pada host yang sama dapat mencapainya:
```bash
python run.py --host 127.0.0.1 --port 12803
```

Office meneruskan dashboard melalui `/crypto/` pada origin yang sama; browser tidak menghubungi port `12803` langsung. Jalankan Office dan Crypto pada host yang sama. Bot tidak memiliki login terpisah; autentikasi Commander, TOTP, CSRF, dan pemeriksaan paper mode diterapkan oleh Office. Relay menghapus RPC/wallet fields dari state browser dan membatasi POST ke endpoint paper yang diizinkan; koneksi wallet, deposit, GMGN execution, copy trading, dan mutasi lain ditolak. Jangan bind ke `0.0.0.0`, jangan buka port bot di tunnel/firewall publik.

### 2. Membuka Dashboard Standalone (HTML)
Anda juga dapat langsung membuka file:
`D:\coding\BOT_CYRPTO\dashboard_artifact.html` di browser apa pun.

### 3. Mode wallet
Bot selalu berjalan dalam **Paper Trading** dengan saldo virtual 5.0 SOL pada snapshot ini.

`WALLET_PRIVATE_KEY` diabaikan oleh paper mode. Flag `--live` sengaja gagal-closed karena backend signer, approval Commander, TOTP, rekonsiliasi, dan adapter transaksi belum tersedia. Jangan memasukkan seed phrase atau private key ke dashboard, issue, log, atau prompt AI.

Safeguard paper memblokir event yang net-negative setelah biaya, melewati batas slippage/price impact/IL/exposure, memakai data harga stale/divergen, atau gagal simulasi. Keputusan dan alasan terbaru tampil di panel **Safeguard**; ledger saat ini hanya tersimpan di memori proses.

---

## Struktur Proyek

```
BOT_CYRPTO/
├── .claude/
│   └── skills/           # 18 skill LLMQuant (llmquant-crypto, llmquant-risk, dll)
├── .mcp.json             # Konfigurasi @llmquant/data-mcp
├── config/
│   └── config.yaml       # Konfigurasi aturan LP, screener, TP/SL, dan quant
├── src/
│   ├── core/             # Solana RPC client, wallet manager, config loader
│   ├── lp_bot/           # Meteora DLMM / Raydium CLMM LP manager & IL calculator
│   ├── screener/         # DexScreener & Pump.fun scanner, RugCheck safety filter
│   ├── quant/            # OFI metrics, LLM narrative analyzer, risk sizing
│   ├── execution/        # Jupiter Swap v6, position tracker, TP/SL exit engine, paper trader
│   ├── web/              # Server dashboard async & antarmuka HTML
│   └── bot.py            # Orchestrator bot otonom terpadu
├── dashboard_artifact.html # Web dashboard standalone
├── run.py                # Entrypoint CLI & Web Server
├── requirements.txt
└── README.md
```
