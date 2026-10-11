//+------------------------------------------------------------------------+
//|                                                    ExportCalendar.mq5   |
//| Ekspor riwayat kalender ekonomi MT5 ke CSV yang dipahami                |
//| bot/news/calendar_feed.py. Paket Python MetaTrader5 TIDAK mengekspos    |
//| economic calendar -- fungsi CalendarValueHistory() hanya ada di MQL5,  |
//| jadi ini SATU-SATUNYA cara mendapatkan datanya (BUKU_PUTIH.md bagian 4).|
//|                                                                          |
//| CATATAN JUJUR: skrip ini ditulis berdasarkan dokumentasi resmi MQL5     |
//| Calendar API, tapi TIDAK BISA dikompilasi/dijalankan dari lingkungan    |
//| Claude Code -- MetaEditor adalah aplikasi GUI Windows. Jalankan &       |
//| laporkan error kompilasi/output CSV-nya bila ada yang meleset.         |
//|                                                                          |
//| Kolom output (koma, header di baris pertama, released_at format ISO    |
//| "YYYY-MM-DD HH:MM:SS" agar pandas.to_datetime mem-parsingnya tanpa      |
//| ambigu):                                                                |
//|   released_at,event_id,event_name,currency,impact,actual,forecast,     |
//|   previous                                                              |
//|                                                                          |
//| Event tanpa actual ATAU forecast dilewati -- bot/news/event_study.py    |
//| butuh keduanya untuk menghitung surprise, baris tanpa itu hanya sampah. |
//|                                                                          |
//| CARA PAKAI:                                                             |
//|   1. Salin file ini ke <data folder terminal>/MQL5/Scripts/            |
//|      (buka lewat File > Open Data Folder di terminal MT5)              |
//|   2. Kompilasi di MetaEditor (F7), atau biarkan compile-on-run.         |
//|   3. Drag skrip dari Navigator > Scripts ke chart mana pun (simbol/TF   |
//|      tidak berpengaruh -- kalender tidak spesifik per simbol).         |
//|   4. Isi InpFrom/InpTo/InpCurrency di dialog input, klik OK.            |
//|   5. Hasil ada di <data folder>/MQL5/Files/<InpOutputFile>.             |
//|      Salin ke D:\coding\BOT_TRADING\data\calendar.csv                   |
//+------------------------------------------------------------------------+
#property script_show_inputs
#property strict

input datetime InpFrom       = D'2020.01.01 00:00:00';  // Mulai riwayat (waktu server, umumnya UTC)
input datetime InpTo         = D'2030.01.01 00:00:00';  // Akhir riwayat
input string   InpCurrency   = "USD";                   // Kosongkan ("") untuk semua mata uang
input string   InpOutputFile = "calendar_export.csv";   // Relatif ke MQL5/Files/

//+------------------------------------------------------------------------+
string ImportanceToString(const ENUM_CALENDAR_EVENT_IMPORTANCE imp)
  {
   switch(imp)
     {
      case CALENDAR_IMPORTANCE_HIGH:     return "high";
      case CALENDAR_IMPORTANCE_MODERATE: return "moderate";
      case CALENDAR_IMPORTANCE_LOW:      return "low";
      default:                           return "none";
     }
  }

//+------------------------------------------------------------------------+
string EscapeCsv(string s)
  {
   // Nama event kadang mengandung koma (mis. "Retail Sales, m/m") -- bungkus
   // dengan tanda kutip dan escape kutip ganda sesuai konvensi CSV standar,
   // supaya tidak merusak kolom saat dibaca pandas.read_csv().
   if(StringFind(s, ",") >= 0 || StringFind(s, "\"") >= 0)
     {
      StringReplace(s, "\"", "\"\"");
      return "\"" + s + "\"";
     }
   return s;
  }

//+------------------------------------------------------------------------+
string FormatIso(const datetime t)
  {
   // ISO manual, BUKAN TimeToString() bawaan -- format defaultnya
   // "YYYY.MM.DD HH:MM:SS" (titik, bukan strip) yang gampang salah parse di
   // pandas.to_datetime kalau localenya tidak persis diduga.
   MqlDateTime dt;
   TimeToStruct(t, dt);
   return StringFormat("%04d-%02d-%02d %02d:%02d:%02d",
                        dt.year, dt.mon, dt.day, dt.hour, dt.min, dt.sec);
  }

//+------------------------------------------------------------------------+
void OnStart()
  {
   // KUIRK TERVERIFIKASI (2026-09-05): panggilan PERTAMA CalendarValueHistory()
   // di sesi mana pun gagal dengan "Too many events(1) queries in one requests"
   // (log MQL5.calendar) dan mengembalikan total=0, error=0 -- walau data
   // sesungguhnya ADA dan berlimpah (diverifikasi: 102.355 event tanpa filter
   // pada rentang yang SAMA, begitu jadi panggilan KEDUA). Panggilan pemanasan
   // kecil ini dibuang hasilnya -- tujuannya semata memicu sinkronisasi awal
   // layanan kalender sebelum panggilan sungguhan.
   MqlCalendarValue warmup[];
   CalendarValueHistory(warmup, TimeCurrent() - 86400, TimeCurrent(), "", "");

   MqlCalendarValue values[];
   int total = CalendarValueHistory(values, InpFrom, InpTo, "", InpCurrency);

   if(total <= 0)
     {
      PrintFormat("CalendarValueHistory kosong atau gagal (total=%d, error=%d) walau sudah "
                  "ada panggilan pemanasan. Cek izin, atau perkecil rentang InpFrom/InpTo.",
                  total, GetLastError());
      return;
     }

   int handle = FileOpen(InpOutputFile, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(handle == INVALID_HANDLE)
     {
      PrintFormat("Gagal membuka %s untuk ditulis (error=%d)", InpOutputFile, GetLastError());
      return;
     }

   FileWrite(handle, "released_at", "event_id", "event_name", "currency", "impact",
             "actual", "forecast", "previous");

   int written = 0, skipped_no_forecast = 0, skipped_no_event = 0;

   for(int i = 0; i < total; i++)
     {
      MqlCalendarEvent event;
      if(!CalendarEventById(values[i].event_id, event))
        {
         skipped_no_event++;
         continue;
        }

      // actual/forecast/previous disimpan sebagai long diskalakan 10^digits
      // (mis. digits=1 -> nilai asli 32 berarti 3.2). Sentinel MQL5 untuk
      // "tidak tersedia" adalah LONG_MIN.
      bool has_actual   = (values[i].actual_value   != LONG_MIN);
      bool has_forecast = (values[i].forecast_value != LONG_MIN);
      bool has_previous = (values[i].prev_value     != LONG_MIN);

      if(!has_actual || !has_forecast)
        {
         skipped_no_forecast++;
         continue;
        }

      string currency = "";
      MqlCalendarCountry country;
      if(CalendarCountryById(event.country_id, country))
         currency = country.currency;

      double scale = MathPow(10, event.digits);

      FileWrite(
         handle,
         FormatIso(values[i].time),
         (string)values[i].event_id,
         EscapeCsv(event.name),
         currency,
         ImportanceToString(event.importance),
         DoubleToString(values[i].actual_value / scale, (int)event.digits),
         DoubleToString(values[i].forecast_value / scale, (int)event.digits),
         has_previous ? DoubleToString(values[i].prev_value / scale, (int)event.digits) : ""
        );
      written++;
     }

   FileClose(handle);
   PrintFormat("Selesai: %d baris ditulis ke MQL5/Files/%s (dari %d entri mentah; "
               "%d dilewati krn tanpa actual/forecast, %d krn event_id tak ditemukan)",
               written, InpOutputFile, total, skipped_no_forecast, skipped_no_event);
  }
//+------------------------------------------------------------------------+
