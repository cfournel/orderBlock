// Research helper: writes the broker's symbol list with costs, and loads M1 history of the requested symbols.
#property version "1.00"
input string InpPull = "";
string g[]; int g_n=0; bool g_done=false;
int OnInit()
  {
   int f=FileOpen("ob2_symbols.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   FileWrite(f,"name","path","digits","point","spread","contract","ticksize","tickvalue","swapmode","swaplong","swapshort","swap3","volmin","volstep","profitcur","trademode");
   // specs only for the requested symbols: asking for every symbol makes the tester download them all
   if(InpPull!="") g_n=StringSplit(InpPull,StringGetCharacter("+",0),g);
   for(int i=0;i<g_n;i++)
     {
      string s=g[i]; SymbolSelect(s,true);
      FileWrite(f,s,SymbolInfoString(s,SYMBOL_PATH),SymbolInfoInteger(s,SYMBOL_DIGITS),DoubleToString(SymbolInfoDouble(s,SYMBOL_POINT),8),SymbolInfoInteger(s,SYMBOL_SPREAD),
                SymbolInfoDouble(s,SYMBOL_TRADE_CONTRACT_SIZE),DoubleToString(SymbolInfoDouble(s,SYMBOL_TRADE_TICK_SIZE),8),SymbolInfoDouble(s,SYMBOL_TRADE_TICK_VALUE),SymbolInfoInteger(s,SYMBOL_SWAP_MODE),
                SymbolInfoDouble(s,SYMBOL_SWAP_LONG),SymbolInfoDouble(s,SYMBOL_SWAP_SHORT),SymbolInfoInteger(s,SYMBOL_SWAP_ROLLOVER3DAYS),SymbolInfoDouble(s,SYMBOL_VOLUME_MIN),SymbolInfoDouble(s,SYMBOL_VOLUME_STEP),
                SymbolInfoString(s,SYMBOL_CURRENCY_PROFIT),SymbolInfoInteger(s,SYMBOL_TRADE_MODE));
     }
   FileClose(f);
   f=FileOpen("ob2_names.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
   for(int i=0;i<SymbolsTotal(false);i++) FileWrite(f,SymbolName(i,false));
   FileClose(f);
   return INIT_SUCCEEDED;
  }
void OnTick()
  {
   if(g_done) return; g_done=true;
   MqlRates r[];
   for(int i=0;i<g_n;i++) PrintFormat("PULL %s %d",g[i],CopyRates(g[i],PERIOD_M1,0,100,r));
  }
