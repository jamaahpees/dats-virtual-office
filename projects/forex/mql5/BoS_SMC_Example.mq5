//+------------------------------------------------------------------+
//|                           BoS_SMC_Example.mq5                    |
//|  Contoh Break of Structure / SMC — VIZUALISASI, BUKAN JALUR LIVE. |
//+------------------------------------------------------------------+
//
//  ADAPTASI DARI "CONTOH_Break of Structure BoS SMC EA.ex5"
//  -----------------------------------------------------
//  Berkas sumber (.mq5) EA contoh TIDAK tersedia — repo ini hanya memuat
//  hasil kompilasinya (.ex5) yang dikunci MetaEditor dan tidak bisa dibalik.
//  EA di bawah adalah ADAPTASI BARU dari gagasan SMC/BOS itu, ditulis ulang
//  agar jujur terhadap arsitektur proyek (RiskGuard.mq5:2-19): seluruh
//  strategi hidup di Python (backtest = live); EA ini TIDAK membuka posisi
//  dan TIDAK memutuskan arah.
//
//  Yang EA ini lakukan: MENGGAMBAR di chart
//    - BOS bullish/bearish   (panah hijau/merah)
//    - CHoCH bullish/bearish (panah biru/oranye — BOS yang MELAWAN struktur)
//    - level swing terkonfirmasi n_swing bar  (garis putus)
//    - zona Supply/Demand rolling 50 bar TERTUTUP (kotak semi-transparan)
//
//  KAUSALITAS (aturan #4: sinyal selalu dari bar tertutup)
//  -------------------------------------------------------
//  Deteksi berjalan atas array yang hanya berisi bar TERTUTUP (CopyRates
//  bar ke-0 dimulai dari bar terakhir yang sudah tutup, bukan bar berjalan;
//  _Period dipilih otomatis). Konfirmasi swing memakai n bar di kanan,
//  sama persis dengan bot/quant/levels.py::swing_levels (n_swing = InpSwing).
//
//  **Yang penting: EA menggambar label atas apa yang sudah terjadi, bukan
//  memberi sinyal BELI/JUAL.** H-9 (trial 83) GAGAL → BOS bullish tidak
//  memprediksi forward 20d (mean -0,33% lawan drift). Label SMC ini hanya
//  KONTEKS / FILTER (BUKU_PUTIH.md HASIL H-9), tidak pernah rekomendasi.
//
//  CARA PAKAI
//  ----------
//  1. Salin ke  <Terminal>/MQL5/Experts/  lalu compile di MetaEditor.
//  2. Pasang ke chart XAUUSDm (timeframe mana pun).
//  3. Atur tampilan lewat input di bawah. EA tidak membuat posisi; kill
//     switch & SL tetap milik Python.
//
//+------------------------------------------------------------------+
#property copyright "BOT_TRADING"
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

input group "=== Pemicu & Tampilan ==="
input int    InpSwing     = 2;          // n_swing (fragmentasi swing, sama dgn structure.py)
input bool   InpShowSwing = true;       // garis level swing terkonfirmasi
input bool   InpShowBOS   = true;       // panah BOS bullish/bearish
input bool   InpShowChoCh = true;       // panah CHoCH (BOS yang melawan struktur)
input bool   InpShowZones = true;       // kotak zona Supply/Demand (50 bar)
input int    InpMaxBars   = 400;        // riwayat maksimum yang digambar

string gPrefix = "BOS_SMC_";            // identitas objek, unik per chart

//--- bars tertutup (as-series: indeks 0 = bar TERBARU)
MqlRates gRates[];

//--- hasil deteksi per bar (as-series)
bool gIsBOSBull[];
bool gIsBOSBear[];
bool gIsChochBull[];
bool gIsChochBear[];
bool gIsSwingHigh[];
bool gIsSwingLow[];

//--- status struktur yang berlaku di bar TERBARU (untuk terminologi)
bool gBullLast = false, gBearLast = false;

int gN = 0;

//+------------------------------------------------------------------+
//| muat bar tertutup ke buffer                                       |
//+------------------------------------------------------------------+
bool FillClosedBars()
{
   ArraySetAsSeries(gRates, true);
   int got = CopyRates(_Symbol, _Period, 0, InpMaxBars, gRates);
   if(got < InpMaxBars) return(false);
   gN = InpMaxBars;

   ArrayResize(gIsBOSBull,   gN); ArrayResize(gIsBOSBear,   gN);
   ArrayResize(gIsChochBull, gN); ArrayResize(gIsChochBear, gN);
   ArrayResize(gIsSwingHigh, gN); ArrayResize(gIsSwingLow,  gN);

   ArrayInitialize(gIsBOSBull,   false);
   ArrayInitialize(gIsBOSBear,   false);
   ArrayInitialize(gIsChochBull, false);
   ArrayInitialize(gIsChochBear, false);
   ArrayInitialize(gIsSwingHigh, false);
   ArrayInitialize(gIsSwingLow,  false);
   return(true);
}

//+------------------------------------------------------------------+
//| konfirmasi swing n_swing bar (bar[i] butuh i+1..i+n)              |
//+------------------------------------------------------------------+
bool IsSwingHigh(int i)
{
   if(i + InpSwing >= gN) return(false);
   double h = gRates[i].high;
   for(int k = 1; k <= InpSwing; k++)
      if(gRates[i + k].high >= h) return(false);
   return(true);
}

bool IsSwingLow(int i)
{
   if(i + InpSwing >= gN) return(false);
   double l = gRates[i].low;
   for(int k = 1; k <= InpSwing; k++)
      if(gRates[i + k].low <= l) return(false);
   return(true);
}

//+------------------------------------------------------------------+
//| scan satu riwayat: isi array deteksi + status akhir               |
//+------------------------------------------------------------------+
void ScanStructure()
{
   double hCurr = 0, hPrev = 0, lCurr = 0, lPrev = 0;
   double lastHighConf = 0, lastLowConf = 0;

   // iterasi dari paling LAMA (gN-1) ke paling baru (0), as-series
   for(int i = gN - 1; i >= 0; i--)
   {
      bool isH = IsSwingHigh(i);
      bool isL = IsSwingLow(i);
      gIsSwingHigh[i] = isH;
      gIsSwingLow[i]  = isL;

      if(isH)
      {
         double hv = gRates[i].high;
         if(hCurr == 0)       hCurr = hv;
         else if(hv != hCurr) { hPrev = hCurr; hCurr = hv; }
      }
      if(isL)
      {
         double lv = gRates[i].low;
         if(lCurr == 0)       lCurr = lv;
         else if(lv != lCurr) { lPrev = lCurr; lCurr = lv; }
      }

      bool hh = (hCurr > hPrev);
      bool hl = (lCurr > lPrev);
      bool lh = (hCurr < hPrev);
      bool ll = (lCurr < lPrev);
      bool bull = (hh && hl);
      bool bear = (lh && ll);

      // level terkonfirmasi tersedia SEBELUM bar ini di-update (ffill)
      bool bosBull = (lastHighConf != 0) && (gRates[i].close > lastHighConf);
      bool bosBear = (lastLowConf  != 0) && (gRates[i].close < lastLowConf);

      gIsBOSBull[i]   = bosBull;
      gIsBOSBear[i]   = bosBear;
      gIsChochBull[i] = bosBull && !bull;
      gIsChochBear[i] = bosBear && !bear;

      if(i == 0)
      {
         gBullLast = bull;
         gBearLast = bear;
      }

      if(isH) lastHighConf = gRates[i].high;
      if(isL) lastLowConf  = gRates[i].low;
   }
}

//+------------------------------------------------------------------+
//| primitif gambar                                                   |
//+------------------------------------------------------------------+
void DrawArrow(string name, datetime t, double price, int code, color clr)
{
   string nm = gPrefix + name;
   ObjectDelete(0, nm);
   if(ObjectCreate(0, nm, OBJ_ARROW, 0, t, price))
   {
      ObjectSetInteger(0, nm, OBJPROP_ARROWCODE, code);
      ObjectSetInteger(0, nm, OBJPROP_COLOR, clr);
      ObjectSetInteger(0, nm, OBJPROP_WIDTH, 2);
      ObjectSetInteger(0, nm, OBJPROP_BACK, false);
   }
}

void DrawHLine(string name, double price, datetime t, color clr)
{
   string nm = gPrefix + name;
   ObjectDelete(0, nm);
   if(ObjectCreate(0, nm, OBJ_HLINE, 0, t, price))
   {
      ObjectSetInteger(0, nm, OBJPROP_COLOR, clr);
      ObjectSetInteger(0, nm, OBJPROP_STYLE, STYLE_DOT);
      ObjectSetInteger(0, nm, OBJPROP_BACK, true);
   }
}

void DrawRectZone(string name, datetime t1, double p1, datetime t2, double p2, color clr)
{
   string nm = gPrefix + name;
   ObjectDelete(0, nm);
   if(ObjectCreate(0, nm, OBJ_RECTANGLE, 0, t1, p1, t2, p2))
   {
      ObjectSetInteger(0, nm, OBJPROP_COLOR, clr);
      ObjectSetInteger(0, nm, OBJPROP_FILL, true);
      ObjectSetInteger(0, nm, OBJPROP_BACK, true);
      ObjectSetInteger(0, nm, OBJPROP_WIDTH, 1);
   }
}

//+------------------------------------------------------------------+
//| gambar semua hasil scan ke chart                                  |
//+------------------------------------------------------------------+
void Redraw()
{
   // --- level swing terkonfirmasi terakhir (garis putus) ---
   double lh = 0, ll = 0;
   for(int i = 0; i < gN; i++)
   {
      if(gIsSwingHigh[i]) lh = gRates[i].high;
      if(gIsSwingLow[i] ) ll = gRates[i].low;
   }

   datetime tStart = iTime(_Symbol, _Period, gN - 1);
   if(InpShowSwing)
   {
      if(lh != 0) DrawHLine("Swing.High", lh, tStart, clrAqua);
      if(ll != 0) DrawHLine("Swing.Low",  ll, tStart, clrDodgerBlue);
   }

   // --- BOS & CHoCH per bar tertutup (panah) ---
   for(int i = gN - 1; i >= InpSwing; i--)
   {
      datetime bt = iTime(_Symbol, _Period, i);
      // bar yang masih butuh konfirmasi tidak digambar
      if(i + InpSwing >= gN) continue;

      if(gIsChochBull[i] && InpShowChoCh)
         DrawArrow("Choch.Bull" + IntegerToString(i), bt,
                   gRates[i].low  - 3 * _Point * 10, 233, clrDodgerBlue);
      else if(gIsBOSBull[i] && InpShowBOS)
         DrawArrow("BOS.Bull"   + IntegerToString(i), bt,
                   gRates[i].low  - 3 * _Point * 10, 233, clrForestGreen);

      if(gIsChochBear[i] && InpShowChoCh)
         DrawArrow("Choch.Bear" + IntegerToString(i), bt,
                   gRates[i].high + 3 * _Point * 10, 234, clrOrange);
      else if(gIsBOSBear[i] && InpShowBOS)
         DrawArrow("BOS.Bear"   + IntegerToString(i), bt,
                   gRates[i].high + 3 * _Point * 10, 234, clrIndianRed);
   }

   // --- zona Supply/Demand rolling 50 bar tertutup ---
   if(InpShowZones) DrawZones();
}

//+------------------------------------------------------------------+
//| zona supply/demand rolling 50 (sama dgn quant.supply_demand_zones)|
//+------------------------------------------------------------------+
void DrawZones()
{
   int w = 50;
   if(w >= gN) w = gN - 1;
   if(w < 2) return;

   double hArr[], lArr[];
   ArrayResize(hArr, w);
   ArrayResize(lArr, w);
   for(int i = 0; i < w; i++)
   {
      hArr[i] = gRates[i].high;
      lArr[i] = gRates[i].low;
   }
   ArraySort(hArr);
   ArraySort(lArr);

   double hmax = hArr[w - 1];
   double lmin = lArr[0];
   double hmed, lmed;
   if(w % 2 == 0) { hmed = (hArr[w/2 - 1] + hArr[w/2]) / 2.0; lmed = (lArr[w/2 - 1] + lArr[w/2]) / 2.0; }
   else           { hmed = hArr[w/2]; lmed = lArr[w/2]; }

   datetime t1 = iTime(_Symbol, _Period, w - 1);
   datetime t0 = iTime(_Symbol, _Period, 0);

   DrawRectZone("Zone.Supply", t1, hmax, t0, hmed, clrRed);
   DrawRectZone("Zone.Demand", t1, lmed, t0, lmin, clrForestGreen);
}

//+------------------------------------------------------------------+
//| hapus objek EA dari chart (agar tak menumpuk saat ganti TF)       |
//+------------------------------------------------------------------+
void ClearObjects()
{
   for(int i = ObjectsTotal(0) - 1; i >= 0; i--)
   {
      string nm = ObjectName(0, i);
      if(StringFind(nm, gPrefix) == 0)
         ObjectDelete(0, nm);
   }
}

//+------------------------------------------------------------------+
//| EA entry points                                                   |
//+------------------------------------------------------------------+
int OnInit()
{
   if(!FillClosedBars())
   {
      Print("BoS_SMC_Example: gagal membaca ", InpMaxBars, " bar tertutup");
      return(INIT_FAILED);
   }
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int) { ClearObjects(); }

void OnTick()
{
   if(!FillClosedBars()) return;
   ScanStructure();
   ClearObjects();
   Redraw();
}
//+------------------------------------------------------------------+