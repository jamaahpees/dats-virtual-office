//+------------------------------------------------------------------+
//|                                                AlgoDashboard.mq5 |
//|  On-Chart HUD / Dialog Box: Status Tren & Parameter Penting Algo |
//|  Hak Cipta 2026, BOT_TRADING (HANZ QUANT ALGO)                   |
//+------------------------------------------------------------------+
#property copyright   "BOT_TRADING"
#property link        "https://github.com/hanz/bot_trading"
#property version     "1.00"
#property description "HUD On-Chart: Visual Dialog Box Status Tren Pasar & Parameter Kunci Algo"
#property indicator_chart_window
#property indicator_plots 0

//--- Input Parameters
input group "=== Tampilan Panel HUD ==="
input ENUM_BASE_CORNER InpCorner        = CORNER_LEFT_UPPER;  // Sudut Posisi Panel
input int              InpOffsetX       = 10;                 // Jarak Horizontal dari Kiri (px)
input int              InpOffsetY       = 38;                 // Jarak Vertikal dari Atas (px, beri ruang toolbar)
input color            InpBgColor       = C'14, 18, 26';      // Warna Latar Panel
input color            InpBorderColor   = C'40, 52, 72';      // Warna Garis Tepi
input color            InpHeaderColor   = C'22, 28, 42';      // Warna Latar Header
input color            InpAccentColor   = C'0, 215, 180';     // Warna Aksen Teal
input bool             InpStartMinimized= false;              // Mulai dalam Kondisi Minimized

input group "=== Parameter Algo (Referensi Bot Python) ==="
input string           InpActiveMode    = "Day Trading (Weighted 70/30)"; // Mode Trading Aktif
input double           InpRiskPerTrade  = 0.50;               // Risiko Modal per Trade (%)
input double           InpHardLotCap    = 0.10;               // Batas Maksimal Lot (Hard Cap)
input double           InpMaxDDKill     = 16.0;               // Kill Switch Max Drawdown (%)
input double           InpDailyLossLim  = 2.5;                // Limit Kerugian Harian (%)
input string           InpTargetRR      = "Min 1:2.00 (Solid Order Block)"; // Target Risk:Reward
input string           InpAIAdvisor     = "9Router CT101 (Active)"; // AI Decision Advisor URL/Engine
input long             InpBotMagic      = 20260203;           // Magic Number Bot

input group "=== Panel SMC (Konteks, Bukan Sinyal) ==="
input bool             InpShowSMC       = true;              // Tampilkan Panel SMC di HUD
input int              InpSwingSMC      = 2;                 // Swing Lookback (n=2, spec kanonik structure.py:144)
input int              InpSMCMaxBars    = 400;               // Riwayat Maksimum yang Dianalisis

//--- Global Handles Indikator
int hEma20_M15 = INVALID_HANDLE;
int hEma50_M15 = INVALID_HANDLE;
int hAtr14_M15 = INVALID_HANDLE;
int hAdx14_M15 = INVALID_HANDLE;
int hEma50_H1  = INVALID_HANDLE;
int hEma200_H4 = INVALID_HANDLE;

//--- Konstanta Dimensi GUI
#define PREFIX         "HanzHUD_"
#define PANEL_WIDTH    270
#define PANEL_HEIGHT   480
#define MIN_HEIGHT     30

bool isMinimized = false;
datetime lastCalcTime = 0;

// Struct untuk menampung metrik pasar
struct MarketTrendInfo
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

MarketTrendInfo trendInfo;

// Struct status SMC (konteks) — H-9 GAGAL (trial 83), panel ini murni
// konteks visual, BUKAN sinyal arah. Logika sama dgn SMC_Analytics.mq5.
struct SMCInfo
  {
   bool   valid;
   string market_phase;      // BULLISH ▲ / BEARISH ▼ / NEUTRAL ■
   color  phase_col;
   int    bos_bull, bos_bear;   // hitungan BOS (100 bar terakhir)
   int    choch_bull, choch_bear;
   int    ob_bull, ob_bear;     // Order Block aktif (tak-termitigasi)
   int    fvg_bull, fvg_bear;   // Fair Value Gap
   int    eqh_cnt, eql_cnt;     // pool liquiditas EQH / EQL
   double pct_from_eq;          // % posisi harga vs Equilibrium (premium/discount)
   string premium_side;         // "PREMIUM ▲" / "DISCOUNT ▼" / "DI EQ"
  };

SMCInfo smcInfo;
MqlRates smcRates[];              // buffer bar tertutup untuk UpdateSMC

//+------------------------------------------------------------------+
//| SMC — analisis Market Structure (KONTEKS)                        |
//+------------------------------------------------------------------+
void EseriesFromRates(const MqlRates &r[], int total,
                      datetime &eT[], double &eO[], double &eH[],
                      double &eL[], double &eC[])
  {
   int n = total - 1;                        // buang bar berjalan (r[0])
   ArrayResize(eT, n); ArrayResize(eO, n); ArrayResize(eH, n); ArrayResize(eL, n); ArrayResize(eC, n);
   for(int s = 0; s < n; s++)
     {
      int a = n - s;
      eT[s] = r[a].time;
      eO[s] = r[a].open;
      eH[s] = r[a].high;
      eL[s] = r[a].low;
      eC[s] = r[a].close;
     }
  }

void UpdateSMC()
  {
   smcInfo.valid = false;
   smcInfo.bos_bull = 0; smcInfo.bos_bear = 0;
   smcInfo.choch_bull = 0; smcInfo.choch_bear = 0;
   smcInfo.ob_bull = 0; smcInfo.ob_bear = 0;
   smcInfo.fvg_bull = 0; smcInfo.fvg_bear = 0;
   smcInfo.eqh_cnt = 0; smcInfo.eql_cnt = 0;

   // Bar TERTUTUP dari timeframe aktif (r[0]=bar berjalan, dibuang nanti)
   int total = CopyRates(_Symbol, _Period, 0, InpSMCMaxBars + 1, smcRates);
   if(total < InpSwingSMC * 2 + 3) return;  // data tak cukup

   datetime eT[]; double eO[], eH[], eL[], eC[];
   EseriesFromRates(smcRates, total, eT, eO, eH, eL, eC);
   int n = total - 1;
   int l = InpSwingSMC;
   if(n < l * 2 + 1) return;

   // ── A. Struktur (BOS/CHoCH) + phase ──────────────────────────────
   int trend = 0;                            // 1=Bullish, -1=Bearish
   double lastHigh = 0, lastLow = 0;

   for(int i = l; i < n - l; i++)
     {
      bool isH = true, isL = true;
      for(int j = 1; j <= l; j++)
        {
         if(eH[i] <= eH[i - j] || eH[i] <= eH[i + j]) isH = false;
         if(eL[i] >= eL[i - j] || eL[i] >= eL[i + j]) isL = false;
        }

      if(isH)
        {
         if(lastHigh != 0 && eC[i] > lastHigh)      // BOS bull / CHoCH bull
           {
            if(trend == 1) smcInfo.bos_bull++;
            else if(trend == -1) { smcInfo.choch_bull++; }
            trend = 1;
           }
         lastHigh = eH[i];
        }

      if(isL)
        {
         if(lastLow != 0 && eC[i] < lastLow)        // BOS bear / CHoCH bear
           {
            if(trend == -1) smcInfo.bos_bear++;
            else if(trend == 1) { smcInfo.choch_bear++; }
            trend = -1;
           }
         lastLow = eL[i];
        }
     }
   smcInfo.market_phase = (trend == 1) ? "BULLISH ▲" : ((trend == -1) ? "BEARISH ▼" : "NEUTRAL ■");
   smcInfo.phase_col = (trend == 1) ? C'0, 220, 120' : ((trend == -1) ? C'255, 85, 85' : C'235, 185, 55');

   // ── B. Order Block & FVG aktif (jendela 100 bar) ─────────────────
   int win = 100; if(win > n - 3) win = n - 3;
   for(int i = n - 3; i > n - win - 3; i--)
     {
      if(i < 2) break;
      if(i + 2 > n - 1) continue;
      if(eC[i] < eO[i] && eC[i + 1] > eO[i + 1] && eC[i + 2] > eH[i]) smcInfo.ob_bull++;
      if(eC[i] > eO[i] && eC[i + 1] < eO[i + 1] && eC[i + 2] < eL[i]) smcInfo.ob_bear++;
      if(eL[i] > eH[i - 2]) smcInfo.fvg_bull++;
      if(eH[i] < eL[i - 2]) smcInfo.fvg_bear++;
     }

   // ── C. Liquiditas EQH/EQL + Premium/Discount (100 bar) ───────────
   int lb = 100; if(lb >= n) lb = n - 1;
   int startIdx = n - lb;
   int hIdx = ArrayMaximum(eH, startIdx, lb);
   int lIdx = ArrayMinimum(eL, startIdx, lb);
   double eqh = eH[hIdx], eql = eL[lIdx];

   double atr = 0.0;
   int atrn = 14; if(atrn > n - 1) atrn = n - 1;
   int atrStart = n - 1 - atrn;
   for(int k = atrStart; k < n - 1; k++) atr += (eH[k] - eL[k]);
   if(atrn > 0) atr /= atrn;
   double tol = atr * 0.5;
   for(int k = startIdx; k < n; k++)
     {
      if(k != hIdx && MathAbs(eH[k] - eqh) <= tol) smcInfo.eqh_cnt++;
      if(k != lIdx && MathAbs(eL[k] - eql) <= tol) smcInfo.eql_cnt++;
     }

   double highest = eH[hIdx], lowest = eL[lIdx], eq = (highest + lowest) / 2.0;
   double lastClose = eC[n - 1];
   if(highest > lowest)
     {
      smcInfo.pct_from_eq = (lastClose - eq) / (highest - lowest) * 100.0;
      if(smcInfo.pct_from_eq > 0.0) smcInfo.premium_side = "PREMIUM ▲";
      else if(smcInfo.pct_from_eq < 0.0) smcInfo.premium_side = "DISCOUNT ▼";
      else smcInfo.premium_side = "DI EQ ■";
     }
   else
     {
      smcInfo.pct_from_eq = 0.0;
      smcInfo.premium_side = "DI EQ ■";
     }

   smcInfo.valid = true;
  }

//+------------------------------------------------------------------+
//| Custom indicator initialization function                         |
//+------------------------------------------------------------------+
int OnInit()
  {
   isMinimized = InpStartMinimized;

   // 1. Buat handle indikator teknikal multi-timeframe
   hEma20_M15 = iMA(_Symbol, PERIOD_M15, 20, 0, MODE_EMA, PRICE_CLOSE);
   hEma50_M15 = iMA(_Symbol, PERIOD_M15, 50, 0, MODE_EMA, PRICE_CLOSE);
   hAtr14_M15 = iATR(_Symbol, PERIOD_M15, 14);
   hAdx14_M15 = iADX(_Symbol, PERIOD_M15, 14);

   hEma50_H1  = iMA(_Symbol, PERIOD_H1, 50, 0, MODE_EMA, PRICE_CLOSE);
   hEma200_H4 = iMA(_Symbol, PERIOD_H4, 200, 0, MODE_EMA, PRICE_CLOSE);

   // 2. Timer untuk refresh data akun dan grafik tiap 1 detik
   EventSetTimer(1);

   // 3. Render Panel pertama kali
   UpdateMarketAnalysis();
   UpdateSMC();
   RenderHUD();

   ChartRedraw(0);
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
//| Custom indicator deinitialization function                       |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   EventKillTimer();

   // Hapus semua object grafis HUD
   ObjectsDeleteAll(0, PREFIX);

   // Release handle indikator
   if(hEma20_M15 != INVALID_HANDLE) IndicatorRelease(hEma20_M15);
   if(hEma50_M15 != INVALID_HANDLE) IndicatorRelease(hEma50_M15);
   if(hAtr14_M15 != INVALID_HANDLE) IndicatorRelease(hAtr14_M15);
   if(hAdx14_M15 != INVALID_HANDLE) IndicatorRelease(hAdx14_M15);
   if(hEma50_H1  != INVALID_HANDLE) IndicatorRelease(hEma50_H1);
   if(hEma200_H4 != INVALID_HANDLE) IndicatorRelease(hEma200_H4);

   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
//| Custom indicator iteration function                              |
//+------------------------------------------------------------------+
int OnCalculate(const int rates_total,
                const int prev_calculated,
                const datetime &time[],
                const double &open[],
                const double &high[],
                const double &low[],
                const double &close[],
                const long &tick_volume[],
                const long &volume[],
                const int &spread[])
  {
   // Perbarui analisis saat ada bar baru atau interval 3 detik
   datetime now = TimeCurrent();
   if(now - lastCalcTime >= 3)
     {
      lastCalcTime = now;
      UpdateMarketAnalysis();
      UpdateSMC();
      RenderHUD();
     }
   return(rates_total);
  }

//+------------------------------------------------------------------+
//| Timer event handler                                              |
//+------------------------------------------------------------------+
void OnTimer()
  {
   RenderHUD();
  }

//+------------------------------------------------------------------+
//| ChartEvent function: Menangani klik tombol minimize/maximize    |
//+------------------------------------------------------------------+
void OnChartEvent(const int id,
                  const long &lparam,
                  const double &dparam,
                  const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      if(sparam == PREFIX + "BtnMin")
        {
         isMinimized = !isMinimized;
         RenderHUD();
         ChartRedraw(0);
        }
     }
  }

//+------------------------------------------------------------------+
//| Update Analisis Multi-Timeframe M15 / H1 / H4                   |
//+------------------------------------------------------------------+
void UpdateMarketAnalysis()
  {
   double ema20[1], ema50[1], atr[1], adx[1];
   double ema50_h1[1], ema200_h4[1];
   MqlRates rM15[1], rH1[1], rH4[1];

   // Salin bar terakhir
   if(CopyRates(_Symbol, PERIOD_M15, 0, 1, rM15) <= 0) return;
   CopyRates(_Symbol, PERIOD_H1,  0, 1, rH1);
   CopyRates(_Symbol, PERIOD_H4,  0, 1, rH4);

   // 1. M15 Trend
   if(CopyBuffer(hEma20_M15, 0, 0, 1, ema20) > 0 && CopyBuffer(hEma50_M15, 0, 0, 1, ema50) > 0)
     {
      if(rM15[0].close > ema20[0] && ema20[0] > ema50[0])
        {
         trendInfo.m15_trend = "BULLISH ▲ (EMA20 > EMA50)";
         trendInfo.m15_col   = C'0, 220, 120';
        }
      else if(rM15[0].close < ema20[0] && ema20[0] < ema50[0])
        {
         trendInfo.m15_trend = "BEARISH ▼ (EMA20 < EMA50)";
         trendInfo.m15_col   = C'255, 85, 85';
        }
      else
        {
         trendInfo.m15_trend = "SIDEWAYS ■ (Konsolidasi)";
         trendInfo.m15_col   = C'235, 185, 55';
        }
     }

   // 2. M15 ATR & ADX
   trendInfo.m15_atr = 0.0;
   if(CopyBuffer(hAtr14_M15, 0, 0, 1, atr) > 0)
      trendInfo.m15_atr = atr[0];

   trendInfo.m15_adx = 0.0;
   trendInfo.adx_desc = "Ranging";
   if(CopyBuffer(hAdx14_M15, 0, 0, 1, adx) > 0)
     {
      trendInfo.m15_adx = adx[0];
      if(adx[0] >= 25.0) trendInfo.adx_desc = "Kuat / Trending";
      else if(adx[0] >= 20.0) trendInfo.adx_desc = "Moderat";
      else trendInfo.adx_desc = "Lemah / Ranging";
     }

   // 3. H1 Trend
   trendInfo.h1_trend = "NEUTRAL ■";
   trendInfo.h1_col   = C'235, 185, 55';
   if(CopyBuffer(hEma50_H1, 0, 0, 1, ema50_h1) > 0)
     {
      if(rH1[0].close > ema50_h1[0])
        {
         trendInfo.h1_trend = "BULLISH ▲ (Di Atas EMA50)";
         trendInfo.h1_col   = C'0, 220, 120';
        }
      else
        {
         trendInfo.h1_trend = "BEARISH ▼ (Di Bawah EMA50)";
         trendInfo.h1_col   = C'255, 85, 85';
        }
     }

   // 4. H4 Macro Regime
   trendInfo.h4_bias = "NEUTRAL ■";
   trendInfo.h4_col  = C'235, 185, 55';
   if(CopyBuffer(hEma200_H4, 0, 0, 1, ema200_h4) > 0)
     {
      if(rH4[0].close > ema200_h4[0])
        {
         trendInfo.h4_bias = "UPTREND ▲ (Regime Bull H4)";
         trendInfo.h4_col  = C'0, 220, 120';
        }
      else
        {
         trendInfo.h4_bias = "DOWNTREND ▼ (Regime Bear H4)";
         trendInfo.h4_col  = C'255, 85, 85';
        }
     }
  }

//+------------------------------------------------------------------+
//| Render / Perbarui Objek Grafis Dialog Box di Chart               |
//+------------------------------------------------------------------+
void RenderHUD()
  {
   int x = InpOffsetX;
   int y = InpOffsetY;
   int h = isMinimized ? MIN_HEIGHT : PANEL_HEIGHT;

   // 1. Kotak Background Utama
   CreateRectLabel(PREFIX + "Bg", x, y, PANEL_WIDTH, h, InpBgColor, InpBorderColor, InpCorner);

   // 2. Bar Header
   CreateRectLabel(PREFIX + "Header", x + 1, y + 1, PANEL_WIDTH - 2, 26, InpHeaderColor, InpHeaderColor, InpCorner);

   // 3. Judul Header
   string titleText = "◈ HANZ QUANT ALGO · " + _Symbol;
   CreateLabel(PREFIX + "Title", titleText, x + 10, y + 6, InpAccentColor, 9, "Segoe UI", InpCorner, true);

   // 4. Tombol Minimize/Expand
   string btnText = isMinimized ? " □ " : " _ ";
   CreateButton(PREFIX + "BtnMin", btnText, x + PANEL_WIDTH - 30, y + 4, 22, 18, C'35, 45, 65', C'220, 230, 245', InpCorner);

   // Jika kondisi minimized, sembunyikan baris-baris detail
   if(isMinimized)
     {
      DeleteDetailObjects();
      CreateLabel(PREFIX + "MinSummary", trendInfo.m15_trend, x + 10, y + 34, trendInfo.m15_col, 8, "Segoe UI", InpCorner);
      return;
     }

   // Jika kondisi terbuka penuh, hapus label summary minimized
   ObjectDelete(0, PREFIX + "MinSummary");

   // --- DATA AKUN & POSISI LIVE ---
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   double floating= equity - balance;

   // Hitung posisi bot aktif
   int botPosCount = 0;
   double botVolTotal = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t > 0 && PositionSelectByTicket(t))
        {
         long magic = PositionGetInteger(POSITION_MAGIC);
         if(magic == InpBotMagic || InpBotMagic == 0)
           {
            botPosCount++;
            botVolTotal += PositionGetDouble(POSITION_VOLUME);
           }
        }
     }

   // Drawdown dari GlobalVariable RiskGuard jika ada
   double maxDDCurrent = 0.0;
   if(GlobalVariableCheck("RiskGuard_PeakEquity"))
     {
      double peak = GlobalVariableGet("RiskGuard_PeakEquity");
      if(peak > 0.0 && equity < peak)
         maxDDCurrent = (peak - equity) / peak * 100.0;
     }

   int rowY = y + 34;

   // Section 1: STATUS AKUN LIVE
   CreateLabel(PREFIX + "Sec1", "── METRIK AKUN & POSISI ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpCorner);
   rowY += 16;

   string balStr = StringFormat("Balance: $%.2f", balance);
   CreateLabel(PREFIX + "Bal", balStr, x + 10, rowY, C'200, 210, 225', 8, "Segoe UI", InpCorner);
   string eqStr = StringFormat("Equity: $%.2f", equity);
   CreateLabel(PREFIX + "Eq", eqStr, x + 140, rowY, C'240, 245, 255', 8, "Segoe UI", InpCorner, true);
   rowY += 16;

   string pnlStr = StringFormat("Floating: %s$%.2f", (floating >= 0 ? "+" : ""), floating);
   color pnlCol = (floating >= 0) ? C'0, 220, 120' : C'255, 85, 85';
   CreateLabel(PREFIX + "Pnl", pnlStr, x + 10, rowY, pnlCol, 8, "Segoe UI", InpCorner, true);

   string ddStr = StringFormat("DD: %.2f%% (Lim: %.1f%%)", maxDDCurrent, InpMaxDDKill);
   color ddCol = (maxDDCurrent >= InpMaxDDKill * 0.7) ? C'255, 85, 85' : C'180, 195, 210';
   CreateLabel(PREFIX + "DD", ddStr, x + 140, rowY, ddCol, 8, "Segoe UI", InpCorner);
   rowY += 16;

   string posStr = StringFormat("Posisi Bot: %d open (%.2f Lot) | SL: Server OK", botPosCount, botVolTotal);
   CreateLabel(PREFIX + "Pos", posStr, x + 10, rowY, C'180, 200, 220', 8, "Segoe UI", InpCorner);
   rowY += 22;

   // Section 2: STATUS TREN MULTI-TIMEFRAME
   CreateLabel(PREFIX + "Sec2", "── STATUS TREN MULTI-TIMEFRAME ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpCorner);
   rowY += 16;

   CreateLabel(PREFIX + "T_M15_Lbl", "M15 Tren :", x + 10, rowY, C'160, 175, 195', 8, "Segoe UI", InpCorner);
   CreateLabel(PREFIX + "T_M15_Val", trendInfo.m15_trend, x + 75, rowY, trendInfo.m15_col, 8, "Segoe UI", InpCorner, true);
   rowY += 16;

   CreateLabel(PREFIX + "T_H1_Lbl", "H1 Trend :", x + 10, rowY, C'160, 175, 195', 8, "Segoe UI", InpCorner);
   CreateLabel(PREFIX + "T_H1_Val", trendInfo.h1_trend, x + 75, rowY, trendInfo.h1_col, 8, "Segoe UI", InpCorner, true);
   rowY += 16;

   CreateLabel(PREFIX + "T_H4_Lbl", "H4 Bias  :", x + 10, rowY, C'160, 175, 195', 8, "Segoe UI", InpCorner);
   CreateLabel(PREFIX + "T_H4_Val", trendInfo.h4_bias, x + 75, rowY, trendInfo.h4_col, 8, "Segoe UI", InpCorner, true);
   rowY += 16;

   string atrStr = StringFormat("ATR M15: $%.3f | ADX: %.1f (%s)", trendInfo.m15_atr, trendInfo.m15_adx, trendInfo.adx_desc);
   CreateLabel(PREFIX + "T_ATR", atrStr, x + 10, rowY, C'200, 215, 235', 8, "Segoe UI", InpCorner);
   rowY += 22;

   // Section 3: PARAMETER PENTING ALGO
   CreateLabel(PREFIX + "Sec3", "── PARAMETER PENTING ALGO ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpCorner);
   rowY += 16;

   string modeStr = "Gaya/Mode : " + InpActiveMode;
   CreateLabel(PREFIX + "P_Mode", modeStr, x + 10, rowY, InpAccentColor, 8, "Segoe UI", InpCorner, true);
   rowY += 16;

   string riskStr = StringFormat("Sizing: %.2f%% Equ | Hard Cap: %.2f Lot", InpRiskPerTrade, InpHardLotCap);
   CreateLabel(PREFIX + "P_Risk", riskStr, x + 10, rowY, C'200, 210, 225', 8, "Segoe UI", InpCorner);
   rowY += 16;

   string rrStr = "Target R:R : " + InpTargetRR;
   CreateLabel(PREFIX + "P_RR", rrStr, x + 10, rowY, C'200, 210, 225', 8, "Segoe UI", InpCorner);
   rowY += 16;

   string aiStr = "AI Advisor : " + InpAIAdvisor;
   CreateLabel(PREFIX + "P_AI", aiStr, x + 10, rowY, C'130, 220, 255', 8, "Segoe UI", InpCorner, true);
   rowY += 16;

   string guardStr = StringFormat("KillSwitch: DD %.1f%% | DailyLoss: %.1f%%", InpMaxDDKill, InpDailyLossLim);
   CreateLabel(PREFIX + "P_Guard", guardStr, x + 10, rowY, C'255, 175, 75', 8, "Segoe UI", InpCorner);
   rowY += 22;

   // Section 4: STATUS SMC (KONTEKS) — H-9 GAGAL, bukan sinyal arah
   if(InpShowSMC)
     {
      CreateLabel(PREFIX + "Sec4", "── STATUS SMC (KONTEKS, BUKAN SINYAL) ──", x + 10, rowY, C'100, 140, 180', 8, "Segoe UI", InpCorner);
      rowY += 16;

      if(!smcInfo.valid)
        {
         CreateLabel(PREFIX + "S_Empty", "Data SMC belum tersedia...", x + 10, rowY, C'150, 165, 185', 8, "Segoe UI", InpCorner);
         rowY += 16;
        }
      else
        {
         string phStr = "Phase : " + smcInfo.market_phase;
         CreateLabel(PREFIX + "S_Phase", phStr, x + 10, rowY, smcInfo.phase_col, 8, "Segoe UI", InpCorner, true);
         rowY += 16;

         string pzStr = StringFormat("Zone  : %s (%+.1f%% EQ)", smcInfo.premium_side, smcInfo.pct_from_eq);
         CreateLabel(PREFIX + "S_Zone", pzStr, x + 10, rowY,
                     (smcInfo.pct_from_eq >= 0.0) ? C'200, 170, 255' : C'135, 220, 180', 8, "Segoe UI", InpCorner, true);
         rowY += 16;

         string stStr = StringFormat("BOS/CHoCH : %d/%d B | %d/%d C",
                                     smcInfo.bos_bull, smcInfo.bos_bear, smcInfo.choch_bull, smcInfo.choch_bear);
         CreateLabel(PREFIX + "S_Struct", stStr, x + 10, rowY, C'190, 205, 220', 8, "Segoe UI", InpCorner, true);
         rowY += 16;

         string liquStr = StringFormat("OB %d/%d | FVG %d/%d | EQ %d/%d",
                                       smcInfo.ob_bull, smcInfo.ob_bear, smcInfo.fvg_bull,
                                       smcInfo.fvg_bear, smcInfo.eqh_cnt, smcInfo.eql_cnt);
         CreateLabel(PREFIX + "S_Liq", liquStr, x + 10, rowY, C'190, 205, 220', 8, "Segoe UI", InpCorner, true);
         rowY += 16;

         CreateLabel(PREFIX + "S_Note", "Konteks saja, tidak untuk sinyal.", x + 10, rowY, C'120, 140, 165', 7, "Segoe UI", InpCorner);
         rowY += 16;
        }
     }
  }

//+------------------------------------------------------------------+
//| Helper Pembuatan Objek Grafis                                    |
//+------------------------------------------------------------------+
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
      PREFIX + "Sec3", PREFIX + "P_Mode", PREFIX + "P_Risk", PREFIX + "P_RR", PREFIX + "P_AI", PREFIX + "P_Guard",
      PREFIX + "Sec4", PREFIX + "S_Empty", PREFIX + "S_Phase", PREFIX + "S_Zone", PREFIX + "S_Struct", PREFIX + "S_Liq", PREFIX + "S_Note"
   };
   for(int i = 0; i < ArraySize(toDelete); i++)
      ObjectDelete(0, toDelete[i]);
  }
