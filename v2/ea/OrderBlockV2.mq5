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
input int    InpMaxTogether = 0;      // Most indices held together, lowest IBS first (0 = no limit)
input bool   InpSkipNews    = false;  // No entry on the day of a Fed decision, US CPI or jobs report
input double InpRiskPct     = 0.50;   // Risk per trade (% of equity)
input double InpMaxOpenRisk = 2.0;    // Total open risk cap (%)
input int    InpMaxSpreadPt = 0;      // Skip entry above this spread in points (0 = off)
input bool   InpOrb         = false;  // Module B: opening range breakout
input string InpOrbSymbols  = "US500,NAS100,US30"; // Symbols of module B
input int    InpOrbOpen     = 990;    // Cash open, minutes after midnight, server time (16:30)
input int    InpOrbRange    = 30;     // Opening range (minutes)
input int    InpOrbClose    = 1375;   // Flat at, minutes after midnight (22:55)
input double InpOrbRiskPct  = 0.25;   // Risk per trade of module B (% of equity)
input bool   InpNoise       = false;  // Module C: intraday momentum, lets the gain run until the close (v2/research/intra.py, lead 93)
input string InpNoiseSymbols= "US500,NAS100,US30"; // Symbols of module C
input double InpNoiseVol    = 1.26;   // Module C: daily volatility aimed at, % of equity, shared between its symbols
input double InpCapital     = 0;      // Own capital of each module: sized on this + its own results (0 = account equity)
input long   InpMagic       = 26123101; // Magic of module A (module B uses +1, module C +2)
input bool   InpAllowLive   = false;  // Allow orders outside the Strategy Tester (demo accounts only)
input bool   InpAllowReal   = false;  // Also allow a REAL account
input long   InpAccount     = 0;      // Only trade on this account number (0 = any)

string   g_sym[];
datetime g_done[];
string   g_orb[];
datetime g_bar[];
string   g_noi[];
int      g_slot[];                       // last half hour handled
datetime g_day[];                        // day the bands were computed for
struct Bands { double sg[12], prev, dv; bool ok; };
Bands    g_band[];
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
   int c = StringSplit(InpNoiseSymbols, sep, g_noi);
   ArrayResize(g_slot, MathMax(c, 0)); ArrayResize(g_day, MathMax(c, 0)); ArrayResize(g_band, MathMax(c, 0));
   for(int i = 0; i < c; i++)
     {
      StringTrimLeft(g_noi[i]); StringTrimRight(g_noi[i]); g_slot[i] = -1; g_day[i] = 0;
      if(InpNoise && !SymbolSelect(g_noi[i], true)) { Print("Unknown symbol ", g_noi[i]); return INIT_PARAMETERS_INCORRECT; }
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
      double mg = 0; if(!OrderCalcMargin(ORDER_TYPE_BUY, s, 1.0, SymbolInfoDouble(s, SYMBOL_ASK), mg)) mg = 0;
      Bands bd; bd.dv = 0; bool ready = InpNoise && NoiseBands(s, TimeCurrent() - TimeCurrent() % 86400, bd);
      if(InpNoise) PrintFormat("%s: module C bands %s, daily volatility %.2f %%, margin of 1 lot %.2f, value of 1 lot %.2f", s, ready ? "ready" : "MISSING", bd.dv * 100, mg, LossPerLot(s, SymbolInfoDouble(s, SYMBOL_ASK)));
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
   for(int i = 0; i < ArraySize(g_noi); i++) Noise(i);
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

// What a module trades on. With InpCapital the gains and losses of one module never change the size of another.
double Equity(const long magic)
  {
   if(InpCapital <= 0) return AccountInfoDouble(ACCOUNT_EQUITY);
   double e = InpCapital; string mine = "|";
   for(int k = PositionsTotal() - 1; k >= 0; k--)
      if(PositionGetTicket(k) > 0 && PositionGetInteger(POSITION_MAGIC) == magic) e += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
   HistorySelect(0, TimeCurrent() + 86400);
   for(int k = 0; k < HistoryDealsTotal(); k++)
     {
      ulong t = HistoryDealGetTicket(k); string id = IntegerToString(HistoryDealGetInteger(t, DEAL_POSITION_ID)) + "|";
      if(HistoryDealGetInteger(t, DEAL_ENTRY) == DEAL_ENTRY_IN && HistoryDealGetInteger(t, DEAL_MAGIC) == magic) mine += id;   // a stop may not carry the magic: follow the position
      if(StringFind(mine, "|" + id) >= 0) e += HistoryDealGetDouble(t, DEAL_PROFIT) + HistoryDealGetDouble(t, DEAL_SWAP) + HistoryDealGetDouble(t, DEAL_COMMISSION);
     }
   return MathMax(e, 0);
  }

double OpenRiskPct(const long magic)
  {
   double sum = 0;
   for(int k = PositionsTotal() - 1; k >= 0; k--)
     {
      if(PositionGetTicket(k) == 0 || PositionGetInteger(POSITION_MAGIC) != magic) continue;
      double d = PositionGetDouble(POSITION_PRICE_OPEN) - PositionGetDouble(POSITION_SL);
      if(PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_SELL) d = -d;
      sum += LossPerLot(PositionGetString(POSITION_SYMBOL), MathMax(d, 0)) * PositionGetDouble(POSITION_VOLUME);
     }
   double e = Equity(magic); return e > 0 ? 100.0 * sum / e : 100;
  }

double Lots(const string s, const double lossPerLot, const double riskPct, const long magic)
  {
   double risk = MathMin(riskPct, InpMaxOpenRisk - OpenRiskPct(magic)), step = SymbolInfoDouble(s, SYMBOL_VOLUME_STEP);
   if(risk <= 0 || lossPerLot <= 0 || step <= 0) return 0;
   return MathMin(MathFloor(Equity(magic) * risk / 100.0 / lossPerLot / step) * step, SymbolInfoDouble(s, SYMBOL_VOLUME_MAX));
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
   double px = x > 0 ? tk.ask : tk.bid, sl = NormalizeDouble(x > 0 ? lo : hi, (int)SymbolInfoInteger(s, SYMBOL_DIGITS)), lots = Lots(s, LossPerLot(s, x * (px - sl)), InpOrbRiskPct, InpMagic + 1);
   if(x * (px - sl) <= 0 || lots < SymbolInfoDouble(s, SYMBOL_VOLUME_MIN)) return;
   if(!live) { PrintFormat("%s ORB %s lots=%.2f sl=%.2f", s, x > 0 ? "BUY" : "SELL", lots, sl); return; }
   if(!(x > 0 ? g_trade.Buy(lots, s, 0, sl, 0, "OB2 orb") : g_trade.Sell(lots, s, 0, sl, 0, "OB2 orb"))) PrintFormat("%s ORB order failed %d", s, g_trade.ResultRetcode());
  }

bool Signal(const string s, double &ibs)
  {
   MqlRates r[]; ArraySetAsSeries(r, false);
   int n = CopyRates(s, PERIOD_D1, 1, InpTrendDays, r);
   if(n < InpTrendDays || r[n-1].high <= r[n-1].low) return false;
   double sma = 0; for(int k = 0; k < n; k++) sma += r[k].close; sma /= n;
   ibs = (r[n-1].close - r[n-1].low) / (r[n-1].high - r[n-1].low);
   return ibs < InpIbsBuy && r[n-1].close > sma;
  }

// 1 = room for this entry, 0 = no room, -1 = another symbol has not been handled yet today, ask again
int Room(const string s, const double ibs, const datetime d0, const datetime now)
  {
   int ahead = 0;
   for(int j = 0; j < ArraySize(g_sym); j++)
     {
      if(g_sym[j] == s) continue;
      ulong t; datetime o; double x;
      bool held = FindPosition(g_sym[j], t, o, InpMagic), done = g_done[j] == d0;
      if(done) { if(held) ahead++; continue; }
      if(held) { if(now - d0 < 4200) return -1; ahead++; }
      else if(iTime(g_sym[j], PERIOD_D1, 0) == d0 && Signal(g_sym[j], x) && x < ibs) ahead++;
     }
   return ahead < InpMaxTogether ? 1 : 0;
  }

// Release days: the terminal calendar live, a file made from it (Common/Files/ob2_news.csv, one date per line) in the tester
bool NewsDay(const datetime d0)
  {
   if(MQLInfoInteger(MQL_TESTER))
     {
      static string days = "";
      if(days == "")
        {
         int f = FileOpen("ob2_news.csv", FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
         if(f == INVALID_HANDLE) { Print("ob2_news.csv missing"); days = "none"; }
         else { while(!FileIsEnding(f)) days += FileReadString(f) + "|"; FileClose(f); }
        }
      return StringFind(days, TimeToString(d0, TIME_DATE)) >= 0;
     }
   MqlCalendarValue v[]; int n = CalendarValueHistory(v, d0, d0 + 86399, "US");
   for(int k = 0; k < n; k++)
     {
      MqlCalendarEvent e;
      if(CalendarEventById(v[k].event_id, e) && (e.event_code == "fed-interest-rate-decision" || e.event_code == "nonfarm-payrolls" || e.event_code == "consumer-price-index-mm")) return true;
     }
   return false;
  }

// Module C. Every 30 minutes from 17:00 to 22:30: long when the price is above the usual range of moves from the 16:30 open and above the VWAP,
// short in the mirror case, out when it falls back inside, flat at 22:55. The usual range is the 14-day average move at the same time of day.
#define NOISE_OPEN 990
#define NOISE_MIN  386
bool NoiseBands(const string s, const datetime day, Bands &b)
  {
   double mv[14][12], cl[15]; int got = 0;
   for(datetime d = day - 86400; got < 15 && d > day - 40 * 86400; d -= 86400)
     {
      MqlRates r[]; ArraySetAsSeries(r, false);
      int n = CopyRates(s, PERIOD_M1, d + NOISE_OPEN * 60, d + (NOISE_OPEN + NOISE_MIN) * 60 - 1, r);
      if(n < 1 || r[0].time >= d + (NOISE_OPEN + 1) * 60) continue;
      cl[got] = r[n-1].close;
      if(got < 14) for(int h = 0, k = 0; h < 12; h++)
        {
         datetime lim = d + (NOISE_OPEN + 30 * (h + 1)) * 60;
         while(k < n - 1 && r[k+1].time < lim) k++;
         mv[got][h] = MathAbs(r[k].close / r[0].open - 1);
        }
      got++;
     }
   if(got < 15) return false;
   for(int h = 0; h < 12; h++) { b.sg[h] = 0; for(int j = 0; j < 14; j++) b.sg[h] += mv[j][h] / 14; }
   double m = 0, v = 0; for(int j = 0; j < 14; j++) m += (cl[j] / cl[j+1] - 1) / 14;
   for(int j = 0; j < 14; j++) v += MathPow(cl[j] / cl[j+1] - 1 - m, 2) / 13;
   b.prev = cl[0]; b.dv = MathSqrt(v);
   return b.dv > 0;
  }

void Noise(const int i)
  {
   string s = g_noi[i]; MqlTick tk; datetime b0 = iTime(s, PERIOD_M1, 0);
   if(b0 == 0 || !SymbolInfoTick(s, tk) || tk.time < b0) return;
   datetime day = b0 - b0 % 86400; int now = (int)((b0 - day) / 60) - NOISE_OPEN;
   ulong ticket; datetime opened; bool live = CanTrade();
   bool held = FindPosition(s, ticket, opened, InpMagic + 2); int pos = !held ? 0 : PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
   g_trade.SetExpertMagicNumber(InpMagic + 2);
   if(held && (!InpNoise || opened < day || now >= NOISE_MIN - 1 || now < 0)) { if(live) g_trade.PositionClose(ticket); return; }
   if(!InpNoise) return;
   int slot = now / 30 - 1;
   if(now < 30 || slot > 11) return;
   if(g_day[i] != day) { g_band[i].ok = NoiseBands(s, day, g_band[i]); g_day[i] = day; g_slot[i] = -1; }
   if(g_slot[i] >= slot || !g_band[i].ok) return;
   g_slot[i] = slot;
   if(now % 30 > 5 && pos == 0) return;                                      // started late: wait for the next half hour
   MqlRates r[]; ArraySetAsSeries(r, false);
   int n = CopyRates(s, PERIOD_M1, day + NOISE_OPEN * 60, b0 - 1, r);
   if(n < 20 || r[0].time >= day + (NOISE_OPEN + 1) * 60) return;
   double pv = 0, vv = 0; for(int k = 0; k < n; k++) { pv += (r[k].high + r[k].low + r[k].close) / 3 * (double)r[k].tick_volume; vv += (double)r[k].tick_volume; }
   double vw = pv / vv, x = r[n-1].close, op = r[0].open, ub = MathMax(op, g_band[i].prev) * (1 + g_band[i].sg[slot]), lb = MathMin(op, g_band[i].prev) * (1 - g_band[i].sg[slot]);
   int want = pos;
   if((pos > 0 && x < MathMax(ub, vw)) || (pos < 0 && x > MathMin(lb, vw))) want = 0;
   if(want == 0) want = x > ub && x > vw ? 1 : x < lb && x < vw ? -1 : 0;
   if(slot == 11 && want != pos) want = 0;                                   // no new entry at 22:30
   if(want == pos) return;
   if(!live) { PrintFormat("%s NOISE wants %d", s, want); return; }
   if(held && !g_trade.PositionClose(ticket)) { PrintFormat("%s NOISE close failed %d", s, g_trade.ResultRetcode()); return; }
   if(want == 0) return;
   double px = want > 0 ? tk.ask : tk.bid, w = MathMin(6.0, InpNoiseVol / 100.0 / g_band[i].dv) / ArraySize(g_noi), one = LossPerLot(s, px), step = SymbolInfoDouble(s, SYMBOL_VOLUME_STEP);
   double lots = one > 0 && step > 0 ? MathMin(MathFloor(Equity(InpMagic + 2) * w / one / step) * step, SymbolInfoDouble(s, SYMBOL_VOLUME_MAX)) : 0;
   if(lots < SymbolInfoDouble(s, SYMBOL_VOLUME_MIN)) return;
   double sl = NormalizeDouble(px * (1 - want * 3 * g_band[i].dv), (int)SymbolInfoInteger(s, SYMBOL_DIGITS));     // emergency stop only, the rule exits first
   if(!(want > 0 ? g_trade.Buy(lots, s, 0, sl, 0, "OB2 noise") : g_trade.Sell(lots, s, 0, sl, 0, "OB2 noise"))) PrintFormat("%s NOISE order failed %d", s, g_trade.ResultRetcode());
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
   if(InpSkipNews && NewsDay(d0)) return true;
   if(InpMaxTogether > 0) { int room = Room(s, ibs, d0, tk.time); if(room < 1) return room == 0; }
   double pt = SymbolInfoDouble(s, SYMBOL_POINT);
   if(InpMaxSpreadPt > 0 && (tk.ask - tk.bid) / pt > InpMaxSpreadPt) return false;    // retry on a later tick
   double sl  = NormalizeDouble(tk.ask - InpStopAtr * atr, (int)SymbolInfoInteger(s, SYMBOL_DIGITS));
   double lpl = LossPerLot(s, tk.ask - sl);
   if(lpl <= 0) return false;
   double lots = Lots(s, lpl, InpRiskPct, InpMagic);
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
      if(mg != InpMagic && mg != InpMagic + 1 && mg != InpMagic + 2 && HistoryDealGetInteger(t, DEAL_ENTRY) == DEAL_ENTRY_IN) continue;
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
