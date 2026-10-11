//+------------------------------------------------------------------+
//|                          SMC_Analytics.mq5                       |
//|  Indicator Smart Money Concepts — VIZUALISASI, BUKAN JALUR LIVE.  |
//+------------------------------------------------------------------+
//
//  ADAPTASI "SMC Analytics MT5" (Sumber lengkap diberikan pemilik)
//  ---------------------------------------------------------------
//  Fitur: Market Structure (BOS/CHoCH), Order Blocks, Fair Value Gaps,
//  Liquiditas (EQH/EQL), Premium/Discount. Ditulis ulang agar JUHUR thd
//  arsitektur proyek (RiskGuard.mq5:2-19): strategi hidup di Python
//  (backtest = live); indicator MQL5 TIDAK membuka posisi & TIDAK
//  memutuskan arah — MENGGAMBAR LABEL atas apa yg bar TERTUTUP lakukan.
//
//  Hasil H-9 (trial 83, 2026-09-11) GAGAL: BOS bullish -> forward 20d
//  = -0,33% lawan drift. BOS/CHoCH/OB/FVG DI SINI hanyalah KONTEKS/
//  FILTER (BUKU_PUTIH.md HASIL H-9), bukan sinyal beli/jual.
//
//  KAUSALITAS & PERBAIKAN ATAS DRAF PERTAMA
//  ----------------------------------------
//  OnCalculate memberi array AS-SERIES (indeks 0 = bar berjalan). Semua
//  deteksi di bawah berjalan pada salinan E-SERIES (indeks 0 = tertua,
//  indeks bertambah = waktu maju), sehingga rumus persis mengikuti sumber
//  dan arah waktu jelas. Bar berjalan (as-series indeks 0) DIKECUALIKAN —
//  riwayat dihitung hanya dari bar tertutup (aturan #4). Nilai level
//  berasal dari bar tertutup; jangkar kanan hanya waktu "sekarang".
//
//  Konsekuensi hierarki pada objek: kotak/zona di belakang (BACK=true),
//  garis tren di depan.
//
//  CARA PAKAI
//  ----------
//  1. Salin ke  <Terminal>/MQL5/Indicators/  lalu compile di MetaEditor.
//  2. Pasang ke chart XAUUSDm.
//
//+------------------------------------------------------------------+
#property copyright "BOT_TRADING"
#property version   "1.00"
#property strict
#property indicator_chart_window
#property indicator_buffers 0
#property indicator_plots   0

//--- INPUT PARAMETERS
input group "=== Market Structure ==="
input int      InpSwingLength       = 2;           // Swing Pivot Lookback Bars (n_swing; spec kanonik = structure.py:144, n=2)
input bool     InpShowBOS           = true;        // Show Break of Structure (BOS)
input bool     InpShowCHoCH         = true;        // Show Change of Character (CHoCH)

input group "=== Order Blocks (OB) ==="
input bool     InpShowOB            = true;        // Enable Order Blocks
input color    InpBullOBColor       = C'10,80,60'; // Bullish OB Color
input color    InpBearOBColor       = C'40,40,90'; // Bearish OB Color
input bool     InpHideMitigatedOB   = true;        // Hide Mitigated OB Zones

input group "=== Fair Value Gaps (FVG) ==="
input bool     InpShowFVG           = true;        // Enable FVG Detection
input color    InpBullFVGColor      = C'0,150,100';// Bullish FVG Color
input color    InpBearFVGColor      = C'100,50,150';// Bearish FVG Color

input group "=== Liquidity & Ranges ==="
input bool     InpShowLiquidity     = true;        // Show EQH/EQL Pools
input double   InpEQHSensitivity    = 0.5;         // ATR Tolerance Multiplier
input bool     InpShowPremDisc      = true;        // Show Premium/Discount Zones
input color    InpPremiumColor      = C'30,30,80'; // Premium Zone Color
input color    InpDiscountColor     = C'20,60,30'; // Discount Zone Color

#define PREFIX "SMC_A_"

int gAtrHandle = INVALID_HANDLE;

//+------------------------------------------------------------------+
//| primitif gambar (PREFIX seragam, HIDDEN, SELECTABLE=false)       |
//+------------------------------------------------------------------+
void SMCBox(string name, datetime t1, double p1, datetime t2, double p2, color col)
{
   string nm = PREFIX + name;
   ObjectDelete(0, nm);
   if(ObjectCreate(0, nm, OBJ_RECTANGLE, 0, t1, p1, t2, p2))
   {
      ObjectSetInteger(0, nm, OBJPROP_COLOR, col);
      ObjectSetInteger(0, nm, OBJPROP_STYLE, STYLE_SOLID);
      ObjectSetInteger(0, nm, OBJPROP_FILL, true);
      ObjectSetInteger(0, nm, OBJPROP_BACK, true);
      ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
   }
}

void SMCLine(string name, datetime t1, double p1, datetime t2, double p2, color col, ENUM_LINE_STYLE style)
{
   string nm = PREFIX + name;
   ObjectDelete(0, nm);
   if(ObjectCreate(0, nm, OBJ_TREND, 0, t1, p1, t2, p2))
   {
      ObjectSetInteger(0, nm, OBJPROP_COLOR, col);
      ObjectSetInteger(0, nm, OBJPROP_STYLE, style);
      ObjectSetInteger(0, nm, OBJPROP_WIDTH, 1);
      ObjectSetInteger(0, nm, OBJPROP_RAY_RIGHT, false);
      ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
      ObjectSetInteger(0, nm, OBJPROP_HIDDEN, true);
   }
}

void SMCLabel(string name, datetime t, double p, string text, color col)
{
   string nm = PREFIX + name;
   ObjectDelete(0, nm);
   if(ObjectCreate(0, nm, OBJ_TEXT, 0, t, p))
   {
      ObjectSetString(0, nm, OBJPROP_TEXT, text);
      ObjectSetInteger(0, nm, OBJPROP_COLOR, col);
      ObjectSetInteger(0, nm, OBJPROP_FONTSIZE, 8);
      ObjectSetInteger(0, nm, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
      ObjectSetInteger(0, nm, OBJPROP_SELECTABLE, false);
   }
}

//+------------------------------------------------------------------+
//| Salin array as-series OnCalculate ke E-SERIES (indeks 0 = tertua) |
//|   Eksklusif bar berjalan (as-series indeks 0).                    |
//+------------------------------------------------------------------+
void ToEseries(const int total,
               const datetime &time[], const double &open[],
               const double &high[], const double &low[],
               const double &close[],
               datetime &eT[], double &eO[], double &eH[], double &eL[], double &eC[])
{
   int n = total - 1;                     // jumlah bar TERTUTUP
   ArrayResize(eT, n); ArrayResize(eO, n); ArrayResize(eH, n); ArrayResize(eL, n); ArrayResize(eC, n);
   // as-series: indeks 1 = bar tertutup terbaru, makin besar = makin tua
   for(int s = 0; s < n; s++)
   {
      int a = n - s;
      eT[s] = time[a];
      eO[s] = open[a];
      eH[s] = high[a];
      eL[s] = low[a];
      eC[s] = close[a];
   }
}

//+------------------------------------------------------------------+
//| Market Structure (BOS / CHoCH) — label pada bar tertutup.        |
//|   swing = pivot InpSwingLength (butuh i±l = konfirmasi)          |
//|   BOS   = break thd level swing SEBELUMNYA (kausal, E-series)     |
//|   CHoCH = BOS yang MELAWAN tren yang sedang berjalan              |
//+------------------------------------------------------------------+
void ProcessStructure(const int n, const datetime &eT[],
                      const double &eH[], const double &eL[], const double &eC[],
                      const datetime rightT)
{
   int l = InpSwingLength;
   if(n < l * 2 + 1) return;

   int trend = 0;                         // 1 = Bullish, -1 = Bearish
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
         if(lastHigh != 0 && eC[i] > lastHigh)
         {
            if(InpShowBOS && trend == 1)
               SMCLine("BOS_H_" + IntegerToString(i), eT[i], lastHigh, rightT, lastHigh, clrGray, STYLE_DOT);
            else if(InpShowCHoCH && trend == -1)
               SMCLine("CHOCH_H_" + IntegerToString(i), eT[i], lastHigh, rightT, lastHigh, clrOrange, STYLE_SOLID);
            trend = 1;
         }
         lastHigh = eH[i];
      }

      if(isL)
      {
         if(lastLow != 0 && eC[i] < lastLow)
         {
            if(InpShowBOS && trend == -1)
               SMCLine("BOS_L_" + IntegerToString(i), eT[i], lastLow, rightT, lastLow, clrGray, STYLE_DOT);
            else if(InpShowCHoCH && trend == 1)
               SMCLine("CHOCH_L_" + IntegerToString(i), eT[i], lastLow, rightT, lastLow, clrOrange, STYLE_SOLID);
            trend = -1;
         }
         lastLow = eL[i];
      }
   }
}

//+------------------------------------------------------------------+
//| Order Blocks: lilin agresif yang menembus OB setelahnya (retro). |
//|   Zona = rentang lilin terakhir SEBELUM displacement.            |
//|   Mitigasi: ada lilin setelahnya yg menembus zona.               |
//+------------------------------------------------------------------+
void ProcessOrderBlocks(const int n, const datetime &eT[],
                        const double &eO[], const double &eH[],
                        const double &eL[], const double &eC[],
                        const datetime rightT)
{
   int obWin = 300;
   if(obWin > n - 3) obWin = n - 3;

   int obCount = 0;
   for(int i = n - 3; i > n - obWin - 3; i--)
   {
      if(i < 2) break;
      if(i + 2 > n - 1) continue;
      if(obCount >= 6) break;

      if(eC[i] < eO[i] && eC[i + 1] > eO[i + 1] && eC[i + 2] > eH[i])   // Bullish OB
      {
         bool mitigated = false;
         for(int k = i + 1; k < n; k++)
            if(eL[k] <= eL[i]) { mitigated = true; break; }
         if(!mitigated || !InpHideMitigatedOB)
         {
            SMCBox("BULL_OB_" + IntegerToString(i), eT[i], eH[i], rightT, eL[i], InpBullOBColor);
            obCount++;
         }
      }

      if(eC[i] > eO[i] && eC[i + 1] < eO[i + 1] && eC[i + 2] < eL[i])   // Bearish OB
      {
         bool mitigated = false;
         for(int k = i + 1; k < n; k++)
            if(eH[k] >= eH[i]) { mitigated = true; break; }
         if(!mitigated || !InpHideMitigatedOB)
         {
            SMCBox("BEAR_OB_" + IntegerToString(i), eT[i], eL[i], rightT, eH[i], InpBearOBColor);
            obCount++;
         }
      }
   }
}

//+------------------------------------------------------------------+
//| Fair Value Gaps (FVG) — celah antara 3 lilin berurutan.          |
//+------------------------------------------------------------------+
void ProcessFVG(const int n, const datetime &eT[],
                const double &eH[], const double &eL[],
                const datetime rightT)
{
   int fw = 150;
   if(fw > n - 2) fw = n - 2;

   int fvgCount = 0;
   for(int i = n - 2; i > n - fw - 2; i--)
   {
      if(i < 2) break;
      if(fvgCount >= 5) break;

      if(eL[i] > eH[i - 2])                     // Bullish FVG
      {
         SMCBox("BULL_FVG_" + IntegerToString(i), eT[i - 2], eL[i], rightT, eH[i - 2], InpBullFVGColor);
         fvgCount++;
      }
      else if(eH[i] < eL[i - 2])                // Bearish FVG
      {
         SMCBox("BEAR_FVG_" + IntegerToString(i), eT[i - 2], eL[i - 2], rightT, eH[i], InpBearFVGColor);
         fvgCount++;
      }
   }
}

//+------------------------------------------------------------------+
//| Liquiditas EQH/EQL — kumpulan high/low setara dlm toleransi ATR. |
//+------------------------------------------------------------------+
void ProcessLiquidity(const int n, const datetime &eT[],
                      const double &eH[], const double &eL[],
                      const datetime rightT)
{
   int lb = 100;
   if(lb >= n) lb = n - 1;
   int startIdx = n - lb;

   double atr = 0.0;
   if(gAtrHandle != INVALID_HANDLE)
   {
      double av[2];
      // av[0]=bar berjalan, av[1]=bar tertutup terakhir
      if(CopyBuffer(gAtrHandle, 0, 0, 2, av) == 2) atr = av[1];
   }
   double tol = (atr > 0.0) ? atr * InpEQHSensitivity : 0.0;

   int hIdx = ArrayMaximum(eH, startIdx, lb);
   int lIdx = ArrayMinimum(eL, startIdx, lb);
   double eqh = eH[hIdx];
   double eql = eL[lIdx];

   int countH = 0, countL = 0;
   for(int k = startIdx; k < n; k++)
   {
      if(k != hIdx && MathAbs(eH[k] - eqh) <= tol) countH++;
      if(k != lIdx && MathAbs(eL[k] - eql) <= tol) countL++;
   }

   double halfH = (eH[hIdx] - eL[hIdx]) * 0.5;
   double halfL = (eH[lIdx] - eL[lIdx]) * 0.5;

   if(InpShowLiquidity && countH > 0)
   {
      SMCBox("EQH_" + IntegerToString(hIdx), eT[startIdx], eqh + halfH, rightT, eqh - halfH, clrCrimson);
      SMCLabel("EQH_LBL", rightT, eqh + halfH, "EQH", clrCrimson);
   }
   if(InpShowLiquidity && countL > 0)
   {
      SMCBox("EQL_" + IntegerToString(lIdx), eT[startIdx], eql + halfL, rightT, eql - halfL, clrMediumBlue);
      SMCLabel("EQL_LBL", rightT, eql + halfL, "EQL", clrMediumBlue);
   }
}

//+------------------------------------------------------------------+
//| Premium / Discount pricing zones (100 bar terakhir)              |
//+------------------------------------------------------------------+
void DrawPremiumDiscount(const int n, const datetime &eT[],
                         const double &eH[], const double &eL[],
                         const datetime rightT)
{
   int lb = 100;
   if(lb >= n) lb = n - 1;
   int startIdx = n - lb;

   double highest = eH[ArrayMaximum(eH, startIdx, lb)];
   double lowest  = eL[ArrayMinimum(eL, startIdx, lb)];
   double eq      = (highest + lowest) / 2.0;

   SMCBox("PREMIUM",  eT[startIdx], highest, rightT, eq, InpPremiumColor);
   SMCBox("DISCOUNT", eT[startIdx], eq, rightT, lowest, InpDiscountColor);
   SMCLine("EQUILIBRIUM", eT[startIdx], eq, rightT, eq, clrYellow, STYLE_SOLID);
}

//+------------------------------------------------------------------+
//| EA / indicator entry points                                      |
//+------------------------------------------------------------------+
int OnInit()
{
   gAtrHandle = iATR(_Symbol, _Period, 14);
   if(gAtrHandle == INVALID_HANDLE)
   {
      Print("SMC_Analytics: gagal inisialisasi ATR.");
      return(INIT_FAILED);
   }
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   ObjectsDeleteAll(0, PREFIX);
   if(gAtrHandle != INVALID_HANDLE) IndicatorRelease(gAtrHandle);
   ChartRedraw(0);
}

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
   int n = rates_total - 1;                       // bar tertutup saja
   if(n < InpSwingLength * 2 + 1) return(0);

   datetime eT[]; double eO[], eH[], eL[], eC[];
   ToEseries(rates_total, time, open, high, low, close, eT, eO, eH, eL, eC);

   // Redraw penuh tiap perhitungan — objek lama dihapus.
   ObjectsDeleteAll(0, PREFIX);

   datetime rightT = time[0];                     // jangkar kanan = waktu "sekarang" (time, bukan harga)

   ProcessStructure(n, eT, eH, eL, eC, rightT);
   if(InpShowOB)         ProcessOrderBlocks(n, eT, eO, eH, eL, eC, rightT);
   if(InpShowFVG)        ProcessFVG(n, eT, eH, eL, rightT);
   if(InpShowLiquidity)  ProcessLiquidity(n, eT, eH, eL, rightT);
   if(InpShowPremDisc)   DrawPremiumDiscount(n, eT, eH, eL, rightT);

   ChartRedraw(0);
   return(rates_total);
}
//+------------------------------------------------------------------+