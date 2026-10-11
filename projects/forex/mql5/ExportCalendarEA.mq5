//+------------------------------------------------------------------------+
//|                                                ExportCalendarEA.mq5     |
//| Versi Expert Advisor dari ExportCalendar.mq5 -- dipasang OTOMATIS lewat  |
//| file konfigurasi startup terminal (/config:...ini dengan [StartUp]     |
//| Expert=ExportCalendarEA), TANPA drag-and-drop manual ke chart.          |
//|                                                                          |
//| Logika ekspornya identik dengan ExportCalendar.mq5 (lihat file itu      |
//| untuk penjelasan lengkap format CSV & pencegahan look-ahead bias).      |
//| Bedanya hanya di mana logika dijalankan: OnInit() alih-alih OnStart(),  |
//| karena EA bisa dipasang lewat config, Script tidak bisa.                |
//|                                                                          |
//| OnInit() berjalan TERLEPAS dari status tombol AutoTrading -- tombol itu |
//| hanya menahan pengiriman order (OnTick), bukan eksekusi kode saat EA    |
//| dipasang. EA ini tidak pernah mengirim order sama sekali.               |
//|                                                                          |
//| Setelah selesai menulis CSV, EA melepas dirinya sendiri dari chart      |
//| (ExpertRemove) -- tidak perlu berjalan terus-menerus untuk tugas sekali |
//| jalan seperti ini.                                                      |
//+------------------------------------------------------------------------+
#property strict

input datetime InpFrom       = D'2020.01.01 00:00:00';
input datetime InpTo         = D'2030.01.01 00:00:00';
input string   InpCurrency   = "USD";
input string   InpOutputFile = "calendar_export.csv";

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

string EscapeCsv(string s)
  {
   if(StringFind(s, ",") >= 0 || StringFind(s, "\"") >= 0)
     {
      StringReplace(s, "\"", "\"\"");
      return "\"" + s + "\"";
     }
   return s;
  }

string FormatIso(const datetime t)
  {
   MqlDateTime dt;
   TimeToStruct(t, dt);
   return StringFormat("%04d-%02d-%02d %02d:%02d:%02d",
                        dt.year, dt.mon, dt.day, dt.hour, dt.min, dt.sec);
  }

void RunExport()
  {
   // POLA DARI LOG (2026-09-05):
   // EA dipasang ~2 detik setelah terminal start, tapi layanan kalender MQL5
   // baru siap ~10-20 detik kemudian. Semua panggilan CalendarValueHistory()
   // sebelum layanan siap mengembalikan total=0 (bukan error, hanya kosong).
   // Solusi: tunggu 25 detik setelah EA dimuat, lalu retry hingga berhasil.
   //
   // Filter currency_code ("USD") JUGA selalu gagal di broker ini -- diverifikasi
   // bahwa tanpa filter berhasil (102.355 event), dengan filter selalu gagal.
   // Ekspor semua mata uang; Python yang menyaring.
   Sleep(25000);

   int max_tries = 6;
   MqlCalendarValue values[];
   int total = 0;
   for(int attempt = 1; attempt <= max_tries; attempt++)
     {
      ArrayFree(values);
      total = CalendarValueHistory(values, InpFrom, InpTo, "", "");
      PrintFormat("EXPORTCALENDAR_EA: percobaan %d/%d -> total=%d, error=%d",
                  attempt, max_tries, total, GetLastError());
      if(total > 0)
         break;
      if(attempt < max_tries)
         Sleep(10000);
     }

   if(total <= 0)
     {
      PrintFormat("EXPORTCALENDAR_EA: GAGAL setelah %d percobaan -- layanan kalender "
                  "tidak tersedia di sesi ini (total=%d, error=%d).",
                  max_tries, total, GetLastError());
      return;
     }

   int handle = FileOpen(InpOutputFile, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(handle == INVALID_HANDLE)
     {
      PrintFormat("EXPORTCALENDAR_EA: gagal membuka %s (error=%d)", InpOutputFile, GetLastError());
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
   PrintFormat("EXPORTCALENDAR_EA SELESAI: %d baris -> MQL5/Files/%s (dari %d entri; "
               "%d dilewati tanpa actual/forecast, %d event_id tak ditemukan)",
               written, InpOutputFile, total, skipped_no_forecast, skipped_no_event);
  }

int OnInit()
  {
   RunExport();
   ExpertRemove();  // tugas sekali jalan -- lepas diri sendiri setelah selesai
   return(INIT_SUCCEEDED);
  }

void OnTick() {}
