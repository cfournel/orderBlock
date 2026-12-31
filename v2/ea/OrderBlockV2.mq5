//+------------------------------------------------------------------+
//| OrderBlockV2 - two independent modules on US indices              |
//| A. Daily dip buying (below).  B. 30-minute opening range breakout,|
//|    flat every evening, off by default (v2/research/orb.py).       |
//| Signal on the closed D1 bar, orders at the next D1 open.          |
//| Entry : close in the bottom part of the day's range (IBS), above  |
//|         the 200-day average. Exit: close in the top part of the   |
//|         range, or time limit. Protective stop: N x ATR(14, D1).   |
//| Mirrors v2/research/leads2.py run(..., stop=3); with              |
//| InpExitProfit the exit is the first daily close in profit.        |
//+------------------------------------------------------------------+
#property copyright "cfournel"
#property version   "2.10"
#include <Trade/Trade.mqh>

input bool   InpDip         = true;   // Module A: daily dip buying
input string InpSymbols     = "US500,NAS100,US30,US2000"; // Symbols to trade
input bool   InpExitProfit  = true;   // Exit at the first daily close in profit (false = IBS exit)
input double InpIbsBuy      = 0.20;   // Buy when IBS is below
input double InpIbsExit     = 0.80;   // Exit when IBS is above
input int    InpTrendDays   = 200;    // Trend average (days)
input int    InpMaxDays     = 10;     // Time limit (daily bars)
input double InpStopAtr     = 3.0;    // Stop distance (ATR)
input int    InpEntryHours  = 3;      // No new entry later than this many hours after midnight, server time
input double InpRiskPct     = 0.50;   // Risk per trade (% of equity)
input double InpMaxOpenRisk = 2.0;    // Total open risk cap (%)
input int    InpMaxSpreadPt = 0;      // Skip entry above this spread in points (0 = off)
input bool   InpOrb         = false;  // Module B: opening range breakout
input string InpOrbSymbols  = "US500,NAS100,US30"; // Symbols of module B
input int    InpOrbOpen     = 990;    // Cash open, minutes after midnight, server time (16:30)
input int    InpOrbRange    = 30;     // Opening range (minutes)
input int    InpOrbClose    = 1375;   // Flat at, minutes after midnight (22:55)
input double InpOrbRiskPct  = 0.25;   // Risk per trade of module B (% of equity)
input long   InpMagic       = 26123101; // Magic of module A (module B uses +1)
input bool   InpAllowLive   = false;  // Allow orders outside the Strategy Tester (demo accounts only)
input bool   InpAllowReal   = false;  // Also allow a REAL account
input long   InpAccount     = 0;      // Only trade on this account number (0 = any)

string   g_sym[];
datetime g_done[];
string   g_orb[];
datetime g_bar[];
CTrade   g_trade;

// Checked before every order: the terminal can switch account while the EA runs
bool CanTrade()
  {
   if(MQLInfoInteger(MQL_TESTER)) return true;
   if(!InpAllowLive) return false;
   if(InpAccount != 0 && AccountInfoInteger(ACCOUNT_LOGIN) != InpAccount) return false;
   return InpAllowReal || AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO;
  }

// Every deal goes to MQL5/Files/ob2_journal.csv, so results survive a change of demo account.
// Rebuilt from the account history: a stop hit while this computer was off is added later.
void SyncJournal()
  {
   if(MQLInfoInteger(MQL_TESTER) || !TerminalInfoInteger(TERMINAL_CONNECTED) || !HistorySelect(0, TimeCurrent() + 86400)) return;
   int f = FileOpen("ob2_journal.csv", FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ);
   if(f == INVALID_HANDLE) return;
   long acc = AccountInfoInteger(ACCOUNT_LOGIN); string known = "|";
   if(FileSize(f) == 0) FileWriteString(f, "account,currency,deal,position,symbol,time,entry,type,price,volume,profit,swap,commission,magic\r\n");
   else while(!FileIsEnding(f))
     {
      string c[]; if(StringSplit(FileReadString(f), ',', c) > 2 && c[0] == IntegerToString(acc)) known += c[2] + "|";
     }
   FileSeek(f, 0, SEEK_END);
   for(int k = 0; k < HistoryDealsTotal(); k++)
     {
      ulong t = HistoryDealGetTicket(k);
      if(t == 0 || StringFind(known, "|" + IntegerToString((long)t) + "|") >= 0) continue;
      FileWriteString(f, StringFormat("%I64d,%s,%I64u,%I64d,%s,%s,%d,%d,%.5f,%.2f,%.2f,%.2f,%.2f,%I64d\r\n", acc, AccountInfoString(ACCOUNT_CURRENCY), t, HistoryDealGetInteger(t, DEAL_POSITION_ID),
                      HistoryDealGetString(t, DEAL_SYMBOL), TimeToString((datetime)HistoryDealGetInteger(t, DEAL_TIME), TIME_DATE | TIME_SECONDS), (int)HistoryDealGetInteger(t, DEAL_ENTRY),
                      (int)HistoryDealGetInteger(t, DEAL_TYPE), HistoryDealGetDouble(t, DEAL_PRICE), HistoryDealGetDouble(t, DEAL_VOLUME), HistoryDealGetDouble(t, DEAL_PROFIT),
                      HistoryDealGetDouble(t, DEAL_SWAP), HistoryDealGetDouble(t, DEAL_COMMISSION), HistoryDealGetInteger(t, DEAL_MAGIC)));
     }
   FileClose(f);
  }

void OnTradeTransaction(const MqlTradeTransaction &tr, const MqlTradeRequest &rq, const MqlTradeResult &rs)
  { if(tr.type == TRADE_TRANSACTION_DEAL_ADD) SyncJournal(); }

int OnInit()
  {
   if(!MQLInfoInteger(MQL_TESTER) && !InpAllowLive)
      Print("OrderBlockV2: InpAllowLive=false, signals are printed but no order is sent.");
   ushort sep = ',';
   int n = StringSplit(InpSymbols, sep, g_sym);
   if(n <= 0) return INIT_PARAMETERS_INCORRECT;
   ArrayResize(g_done, n);
   for(int i = 0; i < n; i++)
     {
      StringTrimLeft(g_sym[i]); StringTrimRight(g_sym[i]);
      if(!SymbolSelect(g_sym[i], true)) { Print("Unknown symbol ", g_sym[i]); return INIT_PARAMETERS_INCORRECT; }
      g_done[i] = 0;
     }
   int m = StringSplit(InpOrbSymbols, sep, g_orb);
   ArrayResize(g_bar, MathMax(m, 0));
   for(int i = 0; i < m; i++)
     {
      StringTrimLeft(g_orb[i]); StringTrimRight(g_orb[i]); g_bar[i] = 0;
      if(InpOrb && !SymbolSelect(g_orb[i], true)) { Print("Unknown symbol ", g_orb[i]); return INIT_PARAMETERS_INCORRECT; }
     }
   g_trade.SetDeviationInPoints(50);
   EventSetTimer(30);
   PrintFormat("OrderBlockV2 on account %I64d %s, %s, %s %.2f, leverage 1:%d, orders %s", AccountInfoInteger(ACCOUNT_LOGIN), AccountInfoString(ACCOUNT_SERVER),
               AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO ? "DEMO" : "NOT DEMO", AccountInfoString(ACCOUNT_CURRENCY), AccountInfoDouble(ACCOUNT_BALANCE),
               (int)AccountInfoInteger(ACCOUNT_LEVERAGE), CanTrade() && TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) && MQLInfoInteger(MQL_TRADE_ALLOWED) ? "ON" : "OFF");
   if(!MQLInfoInteger(MQL_TESTER)) for(int i = 0; i < n; i++)
     {
      string s = g_sym[i]; MqlRates r[]; int b = CopyRates(s, PERIOD_D1, 1, 205, r); double mn = SymbolInfoDouble(s, SYMBOL_VOLUME_MIN);
      double atr = 0; for(int k = MathMax(b - 14, 0); k < b; k++) atr += (r[k].high - r[k].low) / 14.0;
      PrintFormat("%s: %d daily bars, trade mode %d, min lot %.2f, risk of min lot %.2f %s", s, b, (int)SymbolInfoInteger(s, SYMBOL_TRADE_MODE), mn, LossPerLot(s, InpStopAtr * atr) * mn, AccountInfoString(ACCOUNT_CURRENCY));
     }
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason) { EventKillTimer(); }
void OnTick()  { Scan(); }
void OnTimer()
  {
   Scan();
   static datetime last = 0;
   if(TimeLocal() - last >= 600) { last = TimeLocal(); SyncJournal(); }
  }

void Scan()
  {
   if(InpOrb) for(int i = 0; i < ArraySize(g_orb); i++) Orb(i);
   if(InpDip) for(int i = 0; i < ArraySize(g_sym); i++)
     {
      datetime d0 = iTime(g_sym[i], PERIOD_D1, 0);
      if(d0 == 0 || d0 == g_done[i]) continue;
      // the new day must really have started trading on this symbol
      MqlTick tk;
      if(!SymbolInfoTick(g_sym[i], tk) || tk.time < d0) continue;
      if(Process(g_sym[i], d0, tk)) g_done[i] = d0;
     }
  }

bool FindPosition(const string s, ulong &ticket, datetime &opened, const long magic)
  {
   for(int k = PositionsTotal() - 1; k >= 0; k--)
     {
      ulong t = PositionGetTicket(k);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != s || PositionGetInteger(POSITION_MAGIC) != magic) continue;
      ticket = t; opened = (datetime)PositionGetInteger(POSITION_TIME);
      return true;
     }
   return false;
  }

// Money lost per lot over a price distance
double LossPerLot(const string s, const double dist)
  {
   double ts = SymbolInfoDouble(s, SYMBOL_TRADE_TICK_SIZE), tv = SymbolInfoDouble(s, SYMBOL_TRADE_TICK_VALUE_LOSS);
   if(tv <= 0) tv = SymbolInfoDouble(s, SYMBOL_TRADE_TICK_VALUE);
   return (ts > 0) ? dist / ts * tv : 0;
  }

double OpenRiskPct()
  {
   double sum = 0;
   for(int k = PositionsTotal() - 1; k >= 0; k--)
     {
      if(PositionGetTicket(k) == 0 || (PositionGetInteger(POSITION_MAGIC) != InpMagic && PositionGetInteger(POSITION_MAGIC) != InpMagic + 1)) continue;
      double d = PositionGetDouble(POSITION_PRICE_OPEN) - PositionGetDouble(POSITION_SL);
      if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_SELL) d = -d;
      sum += LossPerLot(PositionGetString(POSITION_SYMBOL), MathMax(d, 0)) * PositionGetDouble(POSITION_VOLUME);
     }
   return 100.0 * sum / AccountInfoDouble(ACCOUNT_EQUITY);
  }

double Lots(const string s, const double lossPerLot, const double riskPct)
  {
   double risk = MathMin(riskPct, InpMaxOpenRisk - OpenRiskPct()), step = SymbolInfoDouble(s, SYMBOL_VOLUME_STEP);
   if(risk <= 0 || lossPerLot <= 0 || step <= 0) return 0;
   return MathMin(MathFloor(AccountInfoDouble(ACCOUNT_EQUITY) * risk / 100.0 / lossPerLot / step) * step, SymbolInfoDouble(s, SYMBOL_VOLUME_MAX));
  }

// Module B: first M1 close outside the opening range, stop on the other side, flat before the close.
// Reads the day again from the bars each minute, so a restart cannot take a late or second entry.
void Orb(const int i)
  {
   string s = g_orb[i];
   datetime b0 = iTime(s, PERIOD_M1, 0);
   MqlTick tk;
   if(b0 == 0 || b0 == g_bar[i] || !SymbolInfoTick(s, tk) || tk.time < b0) return;
   datetime day = b0 - b0 % 86400;
   int now = (int)((b0 - day) / 60);
   bool live = CanTrade();
   ulong ticket; datetime opened;
   g_trade.SetExpertMagicNumber(InpMagic + 1);
   if(FindPosition(s, ticket, opened, InpMagic + 1))
     {
      if((now >= InpOrbClose || opened < day) && live && !g_trade.PositionClose(ticket)) { PrintFormat("%s ORB close failed %d", s, g_trade.ResultRetcode()); return; }
      g_bar[i] = b0; return;
     }
   g_bar[i] = b0;
   if(now <= InpOrbOpen + InpOrbRange || now >= InpOrbClose) return;
   MqlRates r[]; ArraySetAsSeries(r, false);
   int n = CopyRates(s, PERIOD_M1, day + InpOrbOpen * 60, b0 - 1, r);       // closed bars since the open
   datetime end = day + (InpOrbOpen + InpOrbRange) * 60;
   double hi = 0, lo = DBL_MAX; int k = 0;
   for(; k < n && r[k].time < end; k++) { hi = MathMax(hi, r[k].high); lo = MathMin(lo, r[k].low); }
   if(k < InpOrbRange - 5) return;
   for(int q = k; q < n - 1; q++) if(r[q].close > hi || r[q].close < lo) return;    // the first break is already behind us
   if(k >= n) return;
   int x = r[n-1].close > hi ? 1 : r[n-1].close < lo ? -1 : 0;
   if(x == 0) return;
   double px = x > 0 ? tk.ask : tk.bid, sl = NormalizeDouble(x > 0 ? lo : hi, (int)SymbolInfoInteger(s, SYMBOL_DIGITS)), lots = Lots(s, LossPerLot(s, x * (px - sl)), InpOrbRiskPct);
   if(x * (px - sl) <= 0 || lots < SymbolInfoDouble(s, SYMBOL_VOLUME_MIN)) return;
   if(!live) { PrintFormat("%s ORB %s lots=%.2f sl=%.2f", s, x > 0 ? "BUY" : "SELL", lots, sl); return; }
   if(!(x > 0 ? g_trade.Buy(lots, s, 0, sl, 0, "OB2 orb") : g_trade.Sell(lots, s, 0, sl, 0, "OB2 orb"))) PrintFormat("%s ORB order failed %d", s, g_trade.ResultRetcode());
  }

// Returns true once the day has been fully handled for this symbol
bool Process(const string s, const datetime d0, const MqlTick &tk)
  {
   int need = MathMax(InpTrendDays, 150) + 5;
   MqlRates r[]; ArraySetAsSeries(r, false);
   int n = CopyRates(s, PERIOD_D1, 1, need, r);      // closed bars only
   if(n < InpTrendDays + 1) { return false; }
   int L = n - 1;
   double rng = r[L].high - r[L].low;
   if(rng <= 0) return true;
   double ibs = (r[L].close - r[L].low) / rng;
   double sma = 0; for(int k = L; k > L - InpTrendDays; k--) sma += r[k].close; sma /= InpTrendDays;
   double atr = r[0].high - r[0].low;                // Wilder, long warm-up
   for(int k = 1; k <= L; k++)
     {
      double tr = MathMax(r[k].high, r[k-1].close) - MathMin(r[k].low, r[k-1].close);
      atr += (tr - atr) / 14.0;
     }

   bool live = CanTrade();
   ulong ticket; datetime opened;
   g_trade.SetExpertMagicNumber(InpMagic);
   if(FindPosition(s, ticket, opened, InpMagic))
     {
      double entry = PositionGetDouble(POSITION_PRICE_OPEN);
      int held = iBarShift(s, PERIOD_D1, opened) - 1;   // closed bars after the entry bar
      bool leave = InpExitProfit ? (held >= 0 && r[L].close > entry) : ibs > InpIbsExit;
      if(!leave && held < InpMaxDays) return true;
      if(!live) { PrintFormat("%s EXIT ibs=%.2f", s, ibs); return true; }
      if(!g_trade.PositionClose(ticket)) { PrintFormat("%s close failed %d", s, g_trade.ResultRetcode()); return false; }
     }

   if(ibs >= InpIbsBuy || r[L].close <= sma) return true;
   if(tk.time - d0 > InpEntryHours * 3600) return true;     // started in the middle of the day: too late for this signal
   double pt = SymbolInfoDouble(s, SYMBOL_POINT);
   if(InpMaxSpreadPt > 0 && (tk.ask - tk.bid) / pt > InpMaxSpreadPt) return false;    // retry on a later tick
   double sl  = NormalizeDouble(tk.ask - InpStopAtr * atr, (int)SymbolInfoInteger(s, SYMBOL_DIGITS));
   double lpl = LossPerLot(s, tk.ask - sl);
   if(lpl <= 0) return false;
   double lots = Lots(s, lpl, InpRiskPct);
   if(lots < SymbolInfoDouble(s, SYMBOL_VOLUME_MIN)) { PrintFormat("%s signal skipped, size below minimum", s); return true; }
   if(!live) { PrintFormat("%s BUY ibs=%.2f lots=%.2f sl=%.2f", s, ibs, lots, sl); return true; }
   if(!g_trade.Buy(lots, s, 0, sl, 0, StringFormat("OB2 ibs=%.2f", ibs)))
     { PrintFormat("%s buy failed %d", s, g_trade.ResultRetcode()); return false; }
   return true;
  }

// One line per closed trade, to compare with the Python research
double OnTester()
  {
   HistorySelect(0, TimeCurrent());
   int f = FileOpen("ob2_trades.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(f != INVALID_HANDLE) FileWrite(f, "position", "symbol", "time", "entry", "price", "volume", "profit", "swap", "commission", "reason", "magic");
   int w = 0, c = 0;
   for(int k = 0; k < HistoryDealsTotal(); k++)
     {
      ulong t = HistoryDealGetTicket(k);
      long mg = HistoryDealGetInteger(t, DEAL_MAGIC);
      if(mg != InpMagic && mg != InpMagic + 1 && HistoryDealGetInteger(t, DEAL_ENTRY) == DEAL_ENTRY_IN) continue;
      if(HistoryDealGetString(t, DEAL_SYMBOL) == "") continue;
      double p = HistoryDealGetDouble(t, DEAL_PROFIT) + HistoryDealGetDouble(t, DEAL_SWAP) + HistoryDealGetDouble(t, DEAL_COMMISSION);
      if(HistoryDealGetInteger(t, DEAL_ENTRY) == DEAL_ENTRY_OUT) { c++; if(p > 0) w++; }
      if(f != INVALID_HANDLE)
         FileWrite(f, HistoryDealGetInteger(t, DEAL_POSITION_ID), HistoryDealGetString(t, DEAL_SYMBOL), TimeToString((datetime)HistoryDealGetInteger(t, DEAL_TIME)),
                   HistoryDealGetInteger(t, DEAL_ENTRY), HistoryDealGetDouble(t, DEAL_PRICE), HistoryDealGetDouble(t, DEAL_VOLUME), HistoryDealGetDouble(t, DEAL_PROFIT),
                   HistoryDealGetDouble(t, DEAL_SWAP), HistoryDealGetDouble(t, DEAL_COMMISSION), HistoryDealGetInteger(t, DEAL_REASON), mg);
     }
   if(f != INVALID_HANDLE) FileClose(f);
   return (c > 0) ? 100.0 * w / c : 0;
  }
