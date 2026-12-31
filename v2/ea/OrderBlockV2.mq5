//+------------------------------------------------------------------+
//| OrderBlockV2 - daily dip buying on indices                        |
//| Signal on the closed D1 bar, orders at the next D1 open.          |
//| Entry : close in the bottom part of the day's range (IBS), above  |
//|         the 200-day average. Exit: close in the top part of the   |
//|         range, or time limit. Protective stop: N x ATR(14, D1).   |
//| Mirrors v2/research/ibs.py (run(..., stop=3)).                    |
//+------------------------------------------------------------------+
#property copyright "cfournel"
#property version   "2.00"
#include <Trade/Trade.mqh>

input string InpSymbols     = "US500,NAS100,US30,GER40"; // Symbols to trade
input double InpIbsBuy      = 0.20;   // Buy when IBS is below
input double InpIbsExit     = 0.80;   // Exit when IBS is above
input int    InpTrendDays   = 200;    // Trend average (days)
input int    InpMaxDays     = 10;     // Time limit (daily bars)
input double InpStopAtr     = 3.0;    // Stop distance (ATR)
input double InpRiskPct     = 0.50;   // Risk per trade (% of equity)
input double InpMaxOpenRisk = 2.0;    // Total open risk cap (%)
input int    InpMaxSpreadPt = 0;      // Skip entry above this spread in points (0 = off)
input long   InpMagic       = 26123101;
input bool   InpAllowLive   = false;  // Allow orders outside the Strategy Tester

string   g_sym[];
datetime g_done[];
CTrade   g_trade;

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
   g_trade.SetExpertMagicNumber(InpMagic);
   g_trade.SetDeviationInPoints(50);
   EventSetTimer(30);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason) { EventKillTimer(); }
void OnTick()  { Scan(); }
void OnTimer() { Scan(); }

void Scan()
  {
   for(int i = 0; i < ArraySize(g_sym); i++)
     {
      datetime d0 = iTime(g_sym[i], PERIOD_D1, 0);
      if(d0 == 0 || d0 == g_done[i]) continue;
      // the new day must really have started trading on this symbol
      MqlTick tk;
      if(!SymbolInfoTick(g_sym[i], tk) || tk.time < d0) continue;
      if(Process(g_sym[i], d0, tk)) g_done[i] = d0;
     }
  }

bool FindPosition(const string s, ulong &ticket, datetime &opened)
  {
   for(int k = PositionsTotal() - 1; k >= 0; k--)
     {
      ulong t = PositionGetTicket(k);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != s || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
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
      if(PositionGetTicket(k) == 0 || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      double d = PositionGetDouble(POSITION_PRICE_OPEN) - PositionGetDouble(POSITION_SL);
      sum += LossPerLot(PositionGetString(POSITION_SYMBOL), MathMax(d, 0)) * PositionGetDouble(POSITION_VOLUME);
     }
   return 100.0 * sum / AccountInfoDouble(ACCOUNT_EQUITY);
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

   bool live = MQLInfoInteger(MQL_TESTER) || InpAllowLive;
   ulong ticket; datetime opened;
   if(FindPosition(s, ticket, opened))
     {
      int held = iBarShift(s, PERIOD_D1, opened) - 1;   // closed bars after the entry bar
      if(ibs <= InpIbsExit && held < InpMaxDays) return true;
      if(!live) { PrintFormat("%s EXIT ibs=%.2f", s, ibs); return true; }
      if(!g_trade.PositionClose(ticket)) { PrintFormat("%s close failed %d", s, g_trade.ResultRetcode()); return false; }
     }

   if(ibs >= InpIbsBuy || r[L].close <= sma) return true;
   double pt = SymbolInfoDouble(s, SYMBOL_POINT);
   if(InpMaxSpreadPt > 0 && (tk.ask - tk.bid) / pt > InpMaxSpreadPt) return false;    // retry on a later tick
   double sl  = NormalizeDouble(tk.ask - InpStopAtr * atr, (int)SymbolInfoInteger(s, SYMBOL_DIGITS));
   double lpl = LossPerLot(s, tk.ask - sl);
   if(lpl <= 0) return false;
   double risk = MathMin(InpRiskPct, InpMaxOpenRisk - OpenRiskPct());
   double step = SymbolInfoDouble(s, SYMBOL_VOLUME_STEP);
   double lots = MathFloor(AccountInfoDouble(ACCOUNT_EQUITY) * risk / 100.0 / lpl / step) * step;
   lots = MathMin(lots, SymbolInfoDouble(s, SYMBOL_VOLUME_MAX));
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
   if(f != INVALID_HANDLE) FileWrite(f, "position", "symbol", "time", "entry", "price", "volume", "profit", "swap", "commission", "reason");
   int w = 0, c = 0;
   for(int k = 0; k < HistoryDealsTotal(); k++)
     {
      ulong t = HistoryDealGetTicket(k);
      if(HistoryDealGetInteger(t, DEAL_MAGIC) != InpMagic && HistoryDealGetInteger(t, DEAL_ENTRY) == DEAL_ENTRY_IN) continue;
      if(HistoryDealGetString(t, DEAL_SYMBOL) == "") continue;
      double p = HistoryDealGetDouble(t, DEAL_PROFIT) + HistoryDealGetDouble(t, DEAL_SWAP) + HistoryDealGetDouble(t, DEAL_COMMISSION);
      if(HistoryDealGetInteger(t, DEAL_ENTRY) == DEAL_ENTRY_OUT) { c++; if(p > 0) w++; }
      if(f != INVALID_HANDLE)
         FileWrite(f, HistoryDealGetInteger(t, DEAL_POSITION_ID), HistoryDealGetString(t, DEAL_SYMBOL), TimeToString((datetime)HistoryDealGetInteger(t, DEAL_TIME)),
                   HistoryDealGetInteger(t, DEAL_ENTRY), HistoryDealGetDouble(t, DEAL_PRICE), HistoryDealGetDouble(t, DEAL_VOLUME), HistoryDealGetDouble(t, DEAL_PROFIT),
                   HistoryDealGetDouble(t, DEAL_SWAP), HistoryDealGetDouble(t, DEAL_COMMISSION), HistoryDealGetInteger(t, DEAL_REASON));
     }
   if(f != INVALID_HANDLE) FileClose(f);
   return (c > 0) ? 100.0 * w / c : 0;
  }
