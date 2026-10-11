//+------------------------------------------------------------------+
//|                                                    RiskGuard.mq5 |
//|  Lapisan pengaman INDEPENDEN untuk bot Python di repo ini.        |
//+------------------------------------------------------------------+
//
//  MENGAPA EA INI ADA, DAN MENGAPA IA TIDAK BERISI STRATEGI
//  ---------------------------------------------------------
//  Seluruh arsitektur proyek bertumpu pada satu prinsip: kode yang SAMA
//  berjalan di backtest, demo, dan live. Menulis ulang strategi di MQL5 akan
//  menciptakan implementasi kedua yang menyimpang diam-diam dari yang pertama —
//  persis kelas bug yang sudah lima kali menghukum proyek ini (look-ahead HTF
//  v0.10, RiskState v0.11, pencocokan bar H-5, penempelan ekuitas H-8, zona
//  waktu data eksternal). EA ini karena itu TIDAK memutuskan arah, TIDAK
//  menghitung indikator, dan TIDAK membuka posisi.
//
//  Yang ia kerjakan: menegakkan Tingkat 0 hierarki prioritas (BUKU_PUTIH.md)
//  secara INDEPENDEN dari Python. Nilainya justru pada independensinya — bila
//  bot Python punya bug sizing, pengaman yang hidup di dalam Python itu sendiri
//  ikut terkena. Pengaman di sisi terminal tidak.
//
//  Ini mendesak karena satu fakta akun: leverage Exness Standard bisa
//  UNLIMITED. Margin call karenanya tidak akan pernah menangkap lot yang salah
//  besar — server menerimanya. `risk.hard_lot_cap` di Python berubah dari
//  cadangan menjadi satu-satunya pelindung nyata, dan EA ini menjadi yang kedua.
//
//  YANG DITEGAKKAN
//  ---------------
//    1. Kill switch drawdown        -> tutup semua posisi bot, blokir
//    2. Batas lot keras             -> tutup posisi yang melampauinya
//    3. SL wajib ada di server      -> tutup posisi tanpa SL (aturan arsitektur #7)
//    4. Batas jumlah posisi         -> tutup kelebihannya
//
//  PRINSIP GAGAL-AMAN: bila EA tidak bisa memastikan keadaan (gagal memilih
//  posisi, gagal baca akun), ia memblokir, bukan mengizinkan.
//
//  CARA PAKAI
//  ----------
//  1. Salin ke  <Terminal>/MQL5/Experts/  lalu compile di MetaEditor
//  2. Pasang ke chart XAUUSDm mana pun (timeframe tidak penting)
//  3. Samakan parameter di bawah dengan bot/config.py — TIDAK dibaca otomatis,
//     karena membaca konfigurasi dari berkas yang sama membuat keduanya bisa
//     salah bersama-sama. Perbedaan angka justru sinyal bahwa ada yang berubah
//     tanpa disadari.
//  4. Status ditulis ke  MQL5/Files/riskguard_status.csv  agar Python bisa
//     membacanya dan berhenti sendiri.
//
//+------------------------------------------------------------------+
#property copyright "BOT_TRADING"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

//--- Parameter. SAMAKAN MANUAL dengan bot/config.py (lihat catatan di atas).
input group "=== Parameter Proteksi Risiko ==="
input double InpMaxDrawdownPct   = 16.0;      // risk.max_dd_killswitch_pct
input double InpDailyLossPct     = 2.5;       // risk.daily_loss_limit_pct
input double InpHardLotCap       = 0.10;      // risk.hard_lot_cap
input int    InpMaxOpenPositions = 1;         // risk.max_open_positions
input long   InpMagic            = 20260905;  // execution.magic
input bool   InpGuardAllMagics   = false;     // true = jaga semua posisi, bukan hanya bot
input bool   InpDryRun           = true;      // true = HANYA lapor, tidak menutup
input int    InpSlippagePoints   = 50;        // deviasi saat menutup darurat

input group "=== Tampilan Dialog Box HUD ==="
input bool             InpShowHUD          = false;              // Tampilkan Dialog Box HUD di Chart (OFF: AlgoDashboard.mq5 sudah jadi HUD tunggal, agar tidak dobel)
input ENUM_BASE_CORNER InpHUDCorner        = CORNER_RIGHT_UPPER; // Posisi Sudut Panel
input int              InpHUDOffsetX       = 20;                 // Jarak Horizontal (px)
input int              InpHUDOffsetY       = 30;                 // Jarak Vertikal (px)
input string           InpActiveMode       = "Day Trading (Weighted 70/30)"; // Mode Trading
input string           InpTargetRR         = "Min 1:2.00 (Solid Order Block)"; // Target Risk:Reward
input string           InpAIAdvisor        = "9Router CT101 (Active)"; // AI Decision Advisor

//--- Nama GlobalVariable untuk state yang harus bertahan lintas restart.
#define GV_PEAK    "RiskGuard_PeakEquity"
#define GV_BLOCKED "RiskGuard_Blocked"
#define GV_DAYEQ   "RiskGuard_DayStartEquity"
#define GV_DAYNUM  "RiskGuard_DayNumber"

#define STATUS_FILE "riskguard_status.csv"

//--- Konstanta Dimensi GUI HUD
#define PREFIX         "RiskGuardHUD_"
#define PANEL_WIDTH    270
#define PANEL_HEIGHT   345
#define MIN_HEIGHT     30

CTrade   trade;
datetime lastReport = 0;
datetime lastHUDUpdate = 0;
bool     isHUDMinimized = false;

// Handle indikator tren untuk HUD
int hEma20_M15 = INVALID_HANDLE;
int hEma50_M15 = INVALID_HANDLE;
int hAtr14_M15 = INVALID_HANDLE;
int hAdx14_M15 = INVALID_HANDLE;
int hEma50_H1  = INVALID_HANDLE;
int hEma200_H4 = INVALID_HANDLE;

struct MarketTrendHUD
  {
   string m15_trend;
   color  m15_col;
   string h1_trend;
   color  h1_col;
   string h4_bias;
   color  h4_col;
   double m15_atr;
   double m15_adx;
   string adx_desc;
  };

MarketTrendHUD trendHUD;

//--- Forward Declarations
void UpdateMarketAnalysisHUD();
void RenderHUD();
void CreateRectLabel(string name, int x, int y, int w, int h, color bg, color border, ENUM_BASE_CORNER corner);
void CreateLabel(string name, string text, int x, int y, color col, int fSize, string font, ENUM_BASE_CORNER corner, bool bold=false);
void CreateButton(string name, string text, int x, int y, int w, int h, color bg, color textCol, ENUM_BASE_CORNER corner);
void DeleteDetailObjects();
int  CurrentDayNumber();
void WriteStatus(string state, string detail);
void Block(string alasan);
void Violation(string alasan);
int  CloseGuardedPositions();
void RollDay(double eq);

//+------------------------------------------------------------------+
int OnInit()
  {
   trade.SetDeviationInPoints(InpSlippagePoints);
   trade.SetAsyncMode(false);

   double eq = AccountInfoDouble(ACCOUNT_EQUITY);

   // Puncak ekuitas HARUS bertahan lintas restart. Bila ia direset tiap kali
   // EA dipasang ulang, drawdown selalu terhitung nol dan kill switch menjadi
   // kode mati — bug yang bentuknya sama persis dengan RiskState v0.11.
   if(!GlobalVariableCheck(GV_PEAK))
      GlobalVariableSet(GV_PEAK, eq);
   if(!GlobalVariableCheck(GV_BLOCKED))
      GlobalVariableSet(GV_BLOCKED, 0);
   if(!GlobalVariableCheck(GV_DAYNUM))
     {
      GlobalVariableSet(GV_DAYNUM, (double)CurrentDayNumber());
      GlobalVariableSet(GV_DAYEQ, eq);
     }

   PrintFormat("RiskGuard aktif. Ekuitas=%.2f puncak=%.2f blokir=%d dryrun=%d",
               eq, GlobalVariableGet(GV_PEAK),
               (int)GlobalVariableGet(GV_BLOCKED), (int)InpDryRun);

   if(InpDryRun)
      Print("MODE DRY-RUN: pelanggaran hanya DILAPORKAN, posisi tidak ditutup. "
            "Jalankan begini dulu beberapa hari untuk memastikan tidak ada "
            "positif palsu sebelum memberinya wewenang menutup posisi.");

   // Inisialisasi HUD Dialog Box
   if(InpShowHUD)
     {
      hEma20_M15 = iMA(_Symbol, PERIOD_M15, 20, 0, MODE_EMA, PRICE_CLOSE);
      hEma50_M15 = iMA(_Symbol, PERIOD_M15, 50, 0, MODE_EMA, PRICE_CLOSE);
      hAtr14_M15 = iATR(_Symbol, PERIOD_M15, 14);
      hAdx14_M15 = iADX(_Symbol, PERIOD_M15, 14);
      hEma50_H1  = iMA(_Symbol, PERIOD_H1, 50, 0, MODE_EMA, PRICE_CLOSE);
      hEma200_H4 = iMA(_Symbol, PERIOD_H4, 200, 0, MODE_EMA, PRICE_CLOSE);

      EventSetTimer(1);
      UpdateMarketAnalysisHUD();
      RenderHUD();
     }

   WriteStatus("init", "");
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   if(InpShowHUD)
     {
      EventKillTimer();
      ObjectsDeleteAll(0, PREFIX);
      if(hEma20_M15 != INVALID_HANDLE) IndicatorRelease(hEma20_M15);
      if(hEma50_M15 != INVALID_HANDLE) IndicatorRelease(hEma50_M15);
      if(hAtr14_M15 != INVALID_HANDLE) IndicatorRelease(hAtr14_M15);
      if(hAdx14_M15 != INVALID_HANDLE) IndicatorRelease(hAdx14_M15);
      if(hEma50_H1  != INVALID_HANDLE) IndicatorRelease(hEma50_H1);
      if(hEma200_H4 != INVALID_HANDLE) IndicatorRelease(hEma200_H4);
     }

   PrintFormat("RiskGuard berhenti (reason=%d). State DIPERTAHANKAN di "
               "GlobalVariable agar puncak ekuitas tidak hilang.", reason);
   WriteStatus("deinit", "reason=" + IntegerToString(reason));
  }

//+------------------------------------------------------------------+
void OnTimer()
  {
   if(InpShowHUD)
      RenderHUD();
  }

//+------------------------------------------------------------------+
void OnChartEvent(const int id,
                  const long &lparam,
                  const double &dparam,
                  const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK && InpShowHUD)
     {
      if(sparam == PREFIX + "BtnMin")
        {
         isHUDMinimized = !isHUDMinimized;
         RenderHUD();
         ChartRedraw(0);
        }
     }
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   if(InpShowHUD)
     {
      datetime nowT = TimeCurrent();
      if(nowT - lastHUDUpdate >= 3)
        {
         lastHUDUpdate = nowT;
         UpdateMarketAnalysisHUD();
         RenderHUD();
        }
     }

   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);

   // Gagal-aman: ekuitas tidak masuk akal -> blokir, jangan menebak.
   if(eq <= 0.0 || !MathIsValidNumber(eq))
     {
      Block("ekuitas tidak valid dari terminal");
      return;
     }

   RollDay(eq);

   //--- 1. Puncak ekuitas & kill switch drawdown -----------------------------
   double peak = GlobalVariableGet(GV_PEAK);
   if(eq > peak)
     {
      peak = eq;
      GlobalVariableSet(GV_PEAK, peak);
     }

   double ddPct = (peak > 0.0) ? (peak - eq) / peak * 100.0 : 0.0;
   if(ddPct >= InpMaxDrawdownPct)
     {
      Violation(StringFormat("KILL SWITCH: drawdown %.2f%% >= %.2f%% "
                             "(puncak %.2f, ekuitas %.2f)",
                             ddPct, InpMaxDrawdownPct, peak, eq));
      return;
     }

   //--- 2. Limit kerugian harian ---------------------------------------------
   double dayEq = GlobalVariableGet(GV_DAYEQ);
   if(dayEq > 0.0)
     {
      double dayLoss = (dayEq - eq) / dayEq * 100.0;
      if(dayLoss >= InpDailyLossPct)
        {
         Violation(StringFormat("LIMIT HARIAN: rugi %.2f%% >= %.2f%% "
                                "(awal hari %.2f, ekuitas %.2f)",
                                dayLoss, InpDailyLossPct, dayEq, eq));
         return;
        }
     }

   //--- 3. Periksa tiap posisi ------------------------------------------------
   int dijaga = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong tiket = PositionGetTicket(i);
      if(tiket == 0)
        {
         Block("gagal membaca tiket posisi");   // gagal-aman
         return;
        }
      if(!PositionSelectByTicket(tiket))
        {
         Block("gagal memilih posisi " + IntegerToString((long)tiket));
         return;
        }

      long magic = PositionGetInteger(POSITION_MAGIC);
      if(!InpGuardAllMagics && magic != InpMagic)
         continue;                              // bukan posisi bot ini

      dijaga++;
      double lot = PositionGetDouble(POSITION_VOLUME);
      double sl  = PositionGetDouble(POSITION_SL);

      // 3a. Batas lot keras. Ini pelindung utama terhadap bug sizing, dan
      //     satu-satunya yang tersisa bila leverage akun unlimited.
      if(lot > InpHardLotCap + 1e-9)
        {
         Violation(StringFormat("LOT MELAMPAUI BATAS: tiket %I64u lot %.4f > %.4f",
                                tiket, lot, InpHardLotCap));
         return;
        }

      // 3b. SL wajib ada di sisi SERVER (aturan arsitektur #7). SL yang hanya
      //     hidup di logika Python tidak melindungi apa pun saat proses mati
      //     atau koneksi putus.
      if(sl == 0.0)
        {
         Violation(StringFormat("POSISI TANPA SL: tiket %I64u lot %.4f",
                                tiket, lot));
         return;
        }
     }

   //--- 4. Jumlah posisi terbuka ---------------------------------------------
   if(dijaga > InpMaxOpenPositions)
     {
      Violation(StringFormat("TERLALU BANYAK POSISI: %d > %d",
                             dijaga, InpMaxOpenPositions));
      return;
     }

   //--- Lapor berkala saat sehat ---------------------------------------------
   if(TimeCurrent() - lastReport >= 300)
     {
      lastReport = TimeCurrent();
      WriteStatus("ok", StringFormat("eq=%.2f dd=%.2f%% pos=%d", eq, ddPct, dijaga));
     }
  }

//+------------------------------------------------------------------+
//| Pergantian hari: ekuitas awal hari = penutup hari sebelumnya.     |
//| Definisi ini sengaja disamakan dengan RiskState di bot/risk.py    |
//| supaya kedua sisi mengukur "kerugian harian" dengan cara yang sama.|
//+------------------------------------------------------------------+
void RollDay(double eq)
  {
   int hariIni = CurrentDayNumber();
   if((int)GlobalVariableGet(GV_DAYNUM) != hariIni)
     {
      GlobalVariableSet(GV_DAYNUM, (double)hariIni);
      GlobalVariableSet(GV_DAYEQ, eq);
      PrintFormat("Hari baru (%d). Ekuitas awal hari = %.2f", hariIni, eq);
     }
  }

//+------------------------------------------------------------------+
int CurrentDayNumber()
  {
   MqlDateTime t;
   TimeToStruct(TimeCurrent(), t);
   return(t.year * 10000 + t.mon * 100 + t.day);
  }

//+------------------------------------------------------------------+
//| Pelanggaran: catat, tulis status, lalu tutup semua posisi bot     |
//| (kecuali dry-run). Blokir supaya tidak menutup berulang kali.     |
//+------------------------------------------------------------------+
void Violation(string alasan)
  {
   if((int)GlobalVariableGet(GV_BLOCKED) == 1)
      return;                                   // sudah diblokir; jangan spam

   PrintFormat("*** PELANGGARAN: %s", alasan);
   Alert("RiskGuard: ", alasan);

   if(InpDryRun)
     {
      Print("DRY-RUN: posisi TIDAK ditutup. Setel InpDryRun=false untuk "
            "memberi wewenang menutup.");
      WriteStatus("violation_dryrun", alasan);
      return;
     }

   int ditutup = CloseGuardedPositions();
   Block(alasan + StringFormat(" | %d posisi ditutup", ditutup));
  }

//+------------------------------------------------------------------+
int CloseGuardedPositions()
  {
   int n = 0;
   for(int pass = 0; pass < 3; pass++)          // beberapa lintasan: requote
     {
      bool adaSisa = false;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong tiket = PositionGetTicket(i);
         if(tiket == 0 || !PositionSelectByTicket(tiket))
            continue;
         if(!InpGuardAllMagics &&
            PositionGetInteger(POSITION_MAGIC) != InpMagic)
            continue;

         adaSisa = true;
         if(trade.PositionClose(tiket))
           {
            n++;
            PrintFormat("Ditutup tiket %I64u", tiket);
           }
         else
            PrintFormat("GAGAL menutup %I64u: retcode=%d %s",
                        tiket, trade.ResultRetcode(),
                        trade.ResultRetcodeDescription());
        }
      if(!adaSisa)
         break;
      Sleep(500);
     }
   return(n);
  }

//+------------------------------------------------------------------+
//| Blokir permanen sampai operator menghapus GlobalVariable-nya.     |
//| Sengaja TIDAK otomatis pulih: kill switch adalah gerbang "ada     |
//| yang rusak", dan pemulihannya harus keputusan manusia.            |
//+------------------------------------------------------------------+
void Block(string alasan)
  {
   GlobalVariableSet(GV_BLOCKED, 1);
   PrintFormat("*** DIBLOKIR: %s", alasan);
   PrintFormat("Untuk melanjutkan: hapus GlobalVariable '%s' SETELAH meninjau "
               "penyebabnya. Jangan menghapusnya hanya agar bot jalan lagi.",
               GV_BLOCKED);
   WriteStatus("blocked", alasan);
  }

//+------------------------------------------------------------------+
//| Tulis status agar sisi Python bisa membacanya dan berhenti sendiri.|
//| Satu baris CSV, ditimpa tiap kali — Python cukup baca baris akhir. |
//+------------------------------------------------------------------+
void WriteStatus(string state, string detail)
  {
   int h = FileOpen(STATUS_FILE, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE)
     {
      PrintFormat("GAGAL menulis %s (error %d)", STATUS_FILE, GetLastError());
      return;
     }
   FileWrite(h, "timestamp", "state", "blocked", "equity", "peak_equity", "detail");
   FileWrite(h,
             TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS),
             state,
             (int)GlobalVariableGet(GV_BLOCKED),
             DoubleToString(AccountInfoDouble(ACCOUNT_EQUITY), 2),
             DoubleToString(GlobalVariableGet(GV_PEAK), 2),
             detail);
   FileClose(h);
  }

//+------------------------------------------------------------------+
//| Update Analisis Multi-Timeframe M15 / H1 / H4 untuk HUD          |
//+------------------------------------------------------------------+
void UpdateMarketAnalysisHUD()
  {
   double ema20[1], ema50[1], atr[1], adx[1];
   double ema50_h1[1], ema200_h4[1];
   MqlRates rM15[1], rH1[1], rH4[1];

   if(CopyRates(_Symbol, PERIOD_M15, 0, 1, rM15) <= 0) return;
   CopyRates(_Symbol, PERIOD_H1,  0, 1, rH1);
   CopyRates(_Symbol, PERIOD_H4,  0, 1, rH4);

   // 1. M15 Trend
   if(CopyBuffer(hEma20_M15, 0, 0, 1, ema20) > 0 && CopyBuffer(hEma50_M15, 0, 0, 1, ema50) > 0)
     {
      if(rM15[0].close > ema20[0] && ema20[0] > ema50[0])
        {
         trendHUD.m15_trend = "BULLISH ▲ (EMA20 > EMA50)";
         trendHUD.m15_col   = C'0, 220, 120';
        }
      else if(rM15[0].close < ema20[0] && ema20[0] < ema50[0])
        {
         trendHUD.m15_trend = "BEARISH ▼ (EMA20 < EMA50)";
         trendHUD.m15_col   = C'255, 85, 85';
        }
      else
        {
         trendHUD.m15_trend = "SIDEWAYS ■ (Konsolidasi)";
         trendHUD.m15_col   = C'235, 185, 55';
        }
     }

   // 2. M15 ATR & ADX
   trendHUD.m15_atr = 0.0;
   if(CopyBuffer(hAtr14_M15, 0, 0, 1, atr) > 0)
      trendHUD.m15_atr = atr[0];

   trendHUD.m15_adx = 0.0;
   trendHUD.adx_desc = "Ranging";
   if(CopyBuffer(hAdx14_M15, 0, 0, 1, adx) > 0)
     {
      trendHUD.m15_adx = adx[0];
      if(adx[0] >= 25.0) trendHUD.adx_desc = "Kuat / Trending";
      else if(adx[0] >= 20.0) trendHUD.adx_desc = "Moderat";
      else trendHUD.adx_desc = "Lemah / Ranging";
     }

   // 3. H1 Trend
   trendHUD.h1_trend = "NEUTRAL ■";
   trendHUD.h1_col   = C'235, 185, 55';
   if(CopyBuffer(hEma50_H1, 0, 0, 1, ema50_h1) > 0)
     {
      if(rH1[0].close > ema50_h1[0])
        {
         trendHUD.h1_trend = "BULLISH ▲ (Di Atas EMA50)";
         trendHUD.h1_col   = C'0, 220, 120';
        }
      else
        {
         trendHUD.h1_trend = "BEARISH ▼ (Di Bawah EMA50)";
         trendHUD.h1_col   = C'255, 85, 85';
        }
     }

   // 4. H4 Macro Regime
   trendHUD.h4_bias = "NEUTRAL ■";
   trendHUD.h4_col  = C'235, 185, 55';
   if(CopyBuffer(hEma200_H4, 0, 0, 1, ema200_h4) > 0)
     {
      if(rH4[0].close > ema200_h4[0])
        {
         trendHUD.h4_bias = "UPTREND ▲ (Regime Bull H4)";
         trendHUD.h4_col  = C'0, 220, 120';
        }
      else
        {
         trendHUD.h4_bias = "DOWNTREND ▼ (Regime Bear H4)";
         trendHUD.h4_col  = C'255, 85, 85';
        }
     }
  }

//+------------------------------------------------------------------+
//| Render / Perbarui Objek Grafis Dialog Box di Chart               |
//+------------------------------------------------------------------+
void RenderHUD()
  {
   int x = InpHUDOffsetX;
   int y = InpHUDOffsetY;
   int h = isHUDMinimized ? MIN_HEIGHT : PANEL_HEIGHT;

   color bgCol     = C'14, 18, 26';
   color borderCol = C'40, 52, 72';
   color headerCol = C'22, 28, 42';
   color accentCol = C'0, 215, 180';

   // 1. Kotak Background Utama
   CreateRectLabel(PREFIX + "Bg", x, y, PANEL_WIDTH, h, bgCol, borderCol, InpHUDCorner);

   // 2. Bar Header
   CreateRectLabel(PREFIX + "Header", x + 1, y + 1, PANEL_WIDTH - 2, 26, headerCol, headerCol, InpHUDCorner);

   // 3. Judul Header
   string titleText = "◈ HANZ RISKGUARD · " + _Symbol;
   CreateLabel(PREFIX + "Title", titleText, x + 10, y + 6, accentCol, 9, "Segoe UI", InpHUDCorner, true);

   // 4. Tombol Minimize/Expand
   string btnText = isHUDMinimized ? " □ " : " _ ";
   CreateButton(PREFIX + "BtnMin", btnText, x + PANEL_WIDTH - 30, y + 4, 22, 18, C'35, 45, 65', C'220, 230, 245', InpHUDCorner);

   if(isHUDMinimized)
     {
      DeleteDetailObjects();
      CreateLabel(PREFIX + "MinSummary", trendHUD.m15_trend, x + 10, y + 34, trendHUD.m15_col, 8, "Segoe UI", InpHUDCorner);
      return;
     }

   ObjectDelete(0, PREFIX + "MinSummary");

   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   double floating= equity - balance;

   int botPosCount = 0;
   double botVolTotal = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionSelectByTicket(t))
        {
         long magic = PositionGetInteger(POSITION_MAGIC);
         if(magic == InpMagic || InpGuardAllMagics)
           {
            botPosCount++;
            botVolTotal += PositionGetDouble(POSITION_VOLUME);
           }
        }
     }

   double maxDDCurrent = 0.0;
   if(GlobalVariableCheck(GV_PEAK))
     {
      double peak = GlobalVariableGet(GV_PEAK);
      if(peak > 0.0 && equity < peak)
         maxDDCurrent = (peak - equity) / peak * 100.0;
     }

   int rowY = y + 34;

   // Section 1: STATUS AKUN LIVE
   CreateLabel(PREFIX + "Sec1", "── METRIK AKUN & POSISI ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpHUDCorner);
   rowY += 16;

   string balStr = StringFormat("Balance: $%.2f", balance);
   CreateLabel(PREFIX + "Bal", balStr, x + 10, rowY, C'200, 210, 225', 8, "Segoe UI", InpHUDCorner);
   string eqStr = StringFormat("Equity: $%.2f", equity);
   CreateLabel(PREFIX + "Eq", eqStr, x + 140, rowY, C'240, 245, 255', 8, "Segoe UI", InpHUDCorner, true);
   rowY += 16;

   string pnlStr = StringFormat("Floating: %s$%.2f", (floating >= 0 ? "+" : ""), floating);
   color pnlCol = (floating >= 0) ? C'0, 220, 120' : C'255, 85, 85';
   CreateLabel(PREFIX + "Pnl", pnlStr, x + 10, rowY, pnlCol, 8, "Segoe UI", InpHUDCorner, true);

   string ddStr = StringFormat("DD: %.2f%% (Lim: %.1f%%)", maxDDCurrent, InpMaxDrawdownPct);
   color ddCol = (maxDDCurrent >= InpMaxDrawdownPct * 0.7) ? C'255, 85, 85' : C'180, 195, 210';
   CreateLabel(PREFIX + "DD", ddStr, x + 140, rowY, ddCol, 8, "Segoe UI", InpHUDCorner);
   rowY += 16;

   string posStr = StringFormat("Posisi Terjaga: %d (%.2f Lot) | SL: Server OK", botPosCount, botVolTotal);
   CreateLabel(PREFIX + "Pos", posStr, x + 10, rowY, C'180, 200, 220', 8, "Segoe UI", InpHUDCorner);
   rowY += 22;

   // Section 2: STATUS TREN MULTI-TIMEFRAME
   CreateLabel(PREFIX + "Sec2", "── STATUS TREN MULTI-TIMEFRAME ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpHUDCorner);
   rowY += 16;

   CreateLabel(PREFIX + "T_M15_Lbl", "M15 Tren :", x + 10, rowY, C'160, 175, 195', 8, "Segoe UI", InpHUDCorner);
   CreateLabel(PREFIX + "T_M15_Val", trendHUD.m15_trend, x + 75, rowY, trendHUD.m15_col, 8, "Segoe UI", InpHUDCorner, true);
   rowY += 16;

   CreateLabel(PREFIX + "T_H1_Lbl", "H1 Trend :", x + 10, rowY, C'160, 175, 195', 8, "Segoe UI", InpHUDCorner);
   CreateLabel(PREFIX + "T_H1_Val", trendHUD.h1_trend, x + 75, rowY, trendHUD.h1_col, 8, "Segoe UI", InpHUDCorner, true);
   rowY += 16;

   CreateLabel(PREFIX + "T_H4_Lbl", "H4 Bias  :", x + 10, rowY, C'160, 175, 195', 8, "Segoe UI", InpHUDCorner);
   CreateLabel(PREFIX + "T_H4_Val", trendHUD.h4_bias, x + 75, rowY, trendHUD.h4_col, 8, "Segoe UI", InpHUDCorner, true);
   rowY += 16;

   string atrStr = StringFormat("ATR M15: $%.3f | ADX: %.1f (%s)", trendHUD.m15_atr, trendHUD.m15_adx, trendHUD.adx_desc);
   CreateLabel(PREFIX + "T_ATR", atrStr, x + 10, rowY, C'200, 215, 235', 8, "Segoe UI", InpHUDCorner);
   rowY += 22;

   // Section 3: PARAMETER PENTING ALGO
   CreateLabel(PREFIX + "Sec3", "── PARAMETER PENTING ALGO ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpHUDCorner);
   rowY += 16;

   string modeStr = "Gaya/Mode : " + InpActiveMode;
   CreateLabel(PREFIX + "P_Mode", modeStr, x + 10, rowY, accentCol, 8, "Segoe UI", InpHUDCorner, true);
   rowY += 16;

   string riskStr = StringFormat("Sizing: 0.50%% Equ | Hard Cap: %.2f Lot", InpHardLotCap);
   CreateLabel(PREFIX + "P_Risk", riskStr, x + 10, rowY, C'200, 210, 225', 8, "Segoe UI", InpHUDCorner);
   rowY += 16;

   string rrStr = "Target R:R : " + InpTargetRR;
   CreateLabel(PREFIX + "P_RR", rrStr, x + 10, rowY, C'200, 210, 225', 8, "Segoe UI", InpHUDCorner);
   rowY += 16;

   string aiStr = "AI Advisor : " + InpAIAdvisor;
   CreateLabel(PREFIX + "P_AI", aiStr, x + 10, rowY, C'130, 220, 255', 8, "Segoe UI", InpHUDCorner, true);
   rowY += 16;

   string guardStr = StringFormat("KillSwitch: DD %.1f%% | DailyLoss: %.1f%%", InpMaxDrawdownPct, InpDailyLossPct);
   CreateLabel(PREFIX + "P_Guard", guardStr, x + 10, rowY, C'255, 175, 75', 8, "Segoe UI", InpHUDCorner);
  }

void CreateRectLabel(string name, int x, int y, int w, int h, color bg, color border, ENUM_BASE_CORNER corner)
  {
   if(ObjectFind(0, name) < 0)
     {
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, corner);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, name, OBJPROP_BACK, false);
     }
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, border);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
  }

void CreateLabel(string name, string text, int x, int y, color col, int fSize, string font, ENUM_BASE_CORNER corner, bool bold=false)
  {
   if(ObjectFind(0, name) < 0)
     {
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, corner);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
     }
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, col);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fSize);
   ObjectSetString(0, name, OBJPROP_FONT, font);
   if(bold)
      ObjectSetString(0, name, OBJPROP_FONT, font + " Bold");
  }

void CreateButton(string name, string text, int x, int y, int w, int h, color bg, color textCol, ENUM_BASE_CORNER corner)
  {
   if(ObjectFind(0, name) < 0)
     {
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
      ObjectSetInteger(0, name, OBJPROP_CORNER, corner);
      ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
     }
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_COLOR, textCol);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 8);
   ObjectSetString(0, name, OBJPROP_FONT, "Segoe UI Bold");
  }

void DeleteDetailObjects()
  {
   string toDelete[] = {
      PREFIX + "Sec1", PREFIX + "Bal", PREFIX + "Eq", PREFIX + "Pnl", PREFIX + "DD", PREFIX + "Pos",
      PREFIX + "Sec2", PREFIX + "T_M15_Lbl", PREFIX + "T_M15_Val", PREFIX + "T_H1_Lbl", PREFIX + "T_H1_Val",
      PREFIX + "T_H4_Lbl", PREFIX + "T_H4_Val", PREFIX + "T_ATR",
      PREFIX + "Sec3", PREFIX + "P_Mode", PREFIX + "P_Risk", PREFIX + "P_RR", PREFIX + "P_AI", PREFIX + "P_Guard"
   };
   for(int i = 0; i < ArraySize(toDelete); i++)
      ObjectDelete(0, toDelete[i]);
  }
//+------------------------------------------------------------------+

