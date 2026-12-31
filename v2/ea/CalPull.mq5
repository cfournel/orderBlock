// Research script: writes the dates of the major US releases (Fed decision, CPI, jobs report) from the MetaTrader calendar. Sends no order.
#property version "1.00"
void OnStart()
  {
   for(int w = 0; w < 60 && !TerminalInfoInteger(TERMINAL_CONNECTED); w++) Sleep(1000);
   Sleep(5000);
   int f = FileOpen("ob2_events.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   FileWrite(f, "time", "code", "name", "importance");
   MqlCalendarEvent e[]; int n = CalendarEventByCountry("US", e);
   for(int i = 0; i < n; i++)
     {
      if(e[i].importance != CALENDAR_IMPORTANCE_HIGH) continue;
      for(int y = 2017; y <= 2027; y++)
        {
         MqlCalendarValue v[]; int m = CalendarValueHistoryByEvent(e[i].id, v, StringToTime(IntegerToString(y) + ".01.01"), StringToTime(IntegerToString(y + 1) + ".01.01") - 1);
         for(int k = 0; k < m; k++) FileWrite(f, TimeToString(v[k].time), e[i].event_code, e[i].name, (int)e[i].importance);
        }
     }
   FileClose(f); Print("CALPULL ", n);
   TerminalClose(0);
  }
