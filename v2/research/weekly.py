"""Weekly report on the demo, reads files only. usage: weekly.py [YYYY-MM-DD, a day of the week to report, default today] [journal.csv shadow_log.csv, for tests]
Figures are closed trades from the EA's own journal. Times are server time (Paris + 1 h) unless said."""
import sys,json,re,subprocess,tempfile,shutil,numpy as np,pandas as pd,hcc
from pathlib import Path
from zoneinfo import ZoneInfo
R=Path(__file__).resolve().parent.parent; D=Path('/mnt/data/.mt5demo/drive_c/MT5Demo'); H=D/'bases/FusionMarkets-Demo/history'
NAME={26123101:'A daily dip',26123103:'C intraday'}; START=pd.Timestamp('2026-12-31 15:10',tz='Europe/Paris'); PA=ZoneInfo('Europe/Paris'); now=pd.Timestamp.now(PA)
ref=pd.Timestamp(sys.argv[1]) if len(sys.argv)>1 else now.tz_localize(None).normalize(); mon=ref-pd.Timedelta(days=ref.dayofweek); end=mon+pd.Timedelta(days=7); print(f'week {mon.date()} to {(end-pd.Timedelta(days=1)).date()}, written {now:%Y-%m-%d %H:%M} Paris')
sh=lambda *a:subprocess.run(a,capture_output=True,text=True).stdout
# 1. trades
J=pd.read_csv(sys.argv[2] if len(sys.argv)>2 else D/'MQL5/Files/ob2_journal.csv'); J['t']=pd.to_datetime(J.time,format='%Y.%m.%d %H:%M:%S'); J['net']=J.profit+J.swap+J.commission; T=J[J.type.isin([0,1])]
o=T[T.entry==0].drop_duplicates('position').set_index('position'); x=T[T.entry!=0].groupby('position').agg(tx=('t','max'),px=('price','last')); P=o[['symbol','t','type','price','volume','magic']].join(x).join(T.groupby('position').net.sum()); P['dir']=np.where(P.type==0,1,-1); P['rule']=P.magic.map(NAME).fillna('other'); C=P.dropna(subset=['tx'])
def line(n,c):
    if not len(c): return f'  {n:12s} no closed trade'
    w,l=c.net[c.net>0].sum(),-c.net[c.net<0].sum(); return f"  {n:12s} {len(c):3d} closed, {(c.net>0).mean()*100:3.0f} % winners, {c.net.sum():+9.2f} EUR, profit factor {w/l if l else float('nan'):.2f}"
for lab,c in(('THIS WEEK',C[(C.tx>=mon)&(C.tx<end)]),('SINCE THE START',C)):
    print(lab); [print(line(n,c[c.rule==n])) for n in NAME.values()]; print(line('all',c))
b0=J.net[J.type==2].sum(); e=b0+C.sort_values('tx').net.cumsum(); pk=np.maximum(e.cummax(),b0) if len(e) else e; print(f"balance {b0+C.net.sum():.2f} from {b0:.2f} | largest drop on closed trades {((1-e/pk).max()*100 if len(e) else 0):.2f} % (open losses not included) | open now: {[f'{r.symbol} {r.rule}' for r in P[P.tx.isna()].itertuples()] or 'none'}")
print('reference, tester: A 83 % winners PF 1.34-1.39; C 39 % winners PF 1.20, largest drop 10.2 %')
# 2. bars
B={}; last={}
for p in sorted(H.iterdir()):
    f=sorted(p.glob('*.hcc'))[-2:]
    if f:
        with tempfile.TemporaryDirectory() as t: (Path(t)/p.name).mkdir(); [shutil.copy(q,Path(t)/p.name) for q in f]; hcc.HIST=Path(t); d=hcc.load_symbol(p.name)[0]
        B[p.name]=d.set_index('time'); last[p.name]=str(pd.to_datetime(d.time.max(),unit='s'))
print('bars saved by the terminal up to',last)
# 3. fills against the bars and against the rebuilt rule
g=[]
for r in P.itertuples():
    k=int(r.t.timestamp())//60*60
    if r.symbol in B and k in B[r.symbol].index: g.append((r.rule,r.t>=mon and r.t<end,r.dir*(r.price/B[r.symbol].open[k]-1)*1e4))
g=pd.DataFrame(g,columns=['rule','week','bp']); print('entry price worse than the open of its minute, bp (spread included for buys):',{n:(len(q),round(q.bp.mean(),2),round(q.bp.max(),2)) for n,q in g.groupby('rule')} or 'no fill to compare yet')
s=Path(sys.argv[3]) if len(sys.argv)>3 else R/'data/shadow_log.csv'
if s.exists():
    S=pd.read_csv(s); S['d']=pd.to_datetime(S.day); S=S[S.symbol!='none']; P2=P.assign(bp=P.dir*(P.px/P.price-1)*1e4); S['bp']=S.position.map(P2.bp)
    for lab,q in(('week',S[(S.d>=mon)&(S.d<end)]),('since the start',S)):
        m=q[q.position.notna()&q.score.notna()]; z=q[q.score.notna()]; dr=m[m.would_drop==1]; ke=m[m.would_drop==0]
        print(f"rule C, {lab}: rebuilt trades {len(z)}, found on the demo {len(m)}, on the demo only {int(q.score.isna().sum())} | real {m.bp.mean():+.1f} bp a trade, rebuilt {m.rebuilt_bp.mean():+.1f} bp")
        print(f"network, {lab}: would have dropped {len(dr)} of {len(m)} real trades: they made {dr.real_eur.sum():+.2f} EUR, the kept ones {ke.real_eur.sum():+.2f} EUR | dropped among all rebuilt {int(z.would_drop.sum())}")
    print('days in the side log:',sorted(set(pd.read_csv(s).day))[-7:])
else: print('side log: no finished day yet')
# 4. time off: no boot, sleep, or the demo service not running
ts=lambda v:pd.Timestamp(int(v),unit='us',tz='UTC'); boots=[(ts(b['first_entry']),ts(b['last_entry'])) for b in json.loads(sh('journalctl','--list-boots','-o','json') or '[]')]; off=[(a[1],b[0],'computer off') for a,b in zip(boots,boots[1:])]
def events(args,down,up,why):
    t0=None
    for l in sh('journalctl',*args,'-o','json','--output-fields=MESSAGE','--since',f'{START:%Y-%m-%d %H:%M:%S}').splitlines():
        j=json.loads(l); m=str(j.get('MESSAGE')); t=ts(j['__REALTIME_TIMESTAMP'])
        if re.search(down,m) and t0 is None: t0=t
        elif re.search(up,m) and t0 is not None: off.append((t0,t,why)); t0=None
    if t0 is not None: off.append((t0,now.tz_convert('UTC'),why))
events(['-k'],'PM: suspend entry','PM: suspend exit','computer asleep'); events(['--user','-u','ob2-demo.service'],'^Stopp|Main process exited|Failed with','^Started','demo stopped')
NY=ZoneInfo('America/New_York'); miss=[]
for d in pd.date_range(max(mon,START.tz_localize(None).normalize()),end-pd.Timedelta(days=3)):
    for n,a,b in(('A entries',1,4),('C session',16.5,22.95)):
        u,v=[(pd.Timestamp(d)+pd.Timedelta(hours=h-7)).tz_localize(NY).tz_convert('UTC') for h in(a,b)]; u,v=max(u,START.tz_convert('UTC')),min(v,now.tz_convert('UTC'))
        if v<=u: continue
        for y0,y1,why in off:
            m=(min(v,y1)-max(u,y0)).total_seconds()/60
            if m>1: miss.append(f'{d.date()} {n}: {why}, {m:.0f} of {(v-u).total_seconds()/60:.0f} min')
print('time off during the rules\' hours:',miss or 'none'); print('demo service now:',sh('systemctl','--user','is-active','ob2-demo.service').strip())
f=sorted((D/'logs').glob('2*.log'))
if f: l=[z for z in f[-1].read_bytes().decode('utf-16','ignore').splitlines() if 'authorized on' in z or 'connection to' in z or 'trading has been' in z]; print('last terminal log',f[-1].stem,'|',l[-1:] )
