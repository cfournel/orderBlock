"""Textbook dip-buying on daily closes, no tuning: long only, trend filter, exit on first strength.
Costs: spread + financing 0.02%/night (0.05% BTC). Decision on the D1 close, fill at next D1 open."""
import pandas as pd,numpy as np,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from obgen import COST
def rsi(c,n):
    d=c.diff(); u=d.clip(lower=0).ewm(alpha=1/n,adjust=False).mean(); w=(-d).clip(lower=0).ewm(alpha=1/n,adjust=False).mean(); return 100*u/(u+w)
def run(s,rule,side=1,trend=True,last=2025):
    q=pd.read_parquet(f'data/m1/{s}_D1.parquet'); q['t']=pd.to_datetime(q.time,unit='s'); q=q[q.t.dt.day_of_week<5].reset_index(drop=True)
    o,h,l,c=(q[k].astype(float) for k in('open','high','low','close')); sma=c.rolling(200).mean(); m5=c.rolling(5).mean()
    r2=rsi(c,2); ibs=(c-l)/(h-l).replace(0,np.nan)
    sig={'rsi2<10':r2<10,'ibs<0.2':ibs<.2,'3down':(c<c.shift())&(c.shift()<c.shift(2))&(c.shift(2)<c.shift(3)),'always':c>0}[rule]
    ex={'rsi2<10':c>m5,'ibs<0.2':ibs>.8,'3down':c>m5,'always':c>m5}[rule]
    if trend: sig=sig&(c>sma)
    out=[]; i=200; n=len(q); fin=.0005 if s=='BTCUSD' else .0002
    while i<n-2:
        if not sig[i]: i+=1; continue
        e=i+1; j=e
        while j<n-2 and not ex[j] and j-e<10: j+=1
        nights=(q.time[j+1]-q.time[e])//86400
        ret=o[j+1]/o[e]-1-COST[s][0]/o[e]-COST[s][1]/o[e]-fin*nights
        out.append((s,q.t[e],ret,nights,l[e:j+1].min()/o[e]-1)); i=j+1
    return pd.DataFrame(out,columns=['s','t','ret','nights','mae'])
if __name__=='__main__':
    for rule in('rsi2<10','ibs<0.2','3down','always'):
        for g in(['US500','NAS100','GER40','US30'],['XAUUSD'],['BTCUSD'],['EURUSD','GBPUSD','USDJPY','AUDUSD','USDCAD','EURJPY']):
            T=pd.concat([run(s,rule) for s in g]); T=T[T.t.dt.year<2026]; r=T.ret
            print(f"{rule:8s} {'+'.join(g)[:28]:28s} n={len(T):4d} {T.t.min().year}+ WR {(r>0).mean():.3f} avg {r.mean()*100:+.3f}% PF {r[r>0].sum()/-r[r<0].sum():.2f} t={r.mean()/r.std()*len(r)**.5:+.1f} worst {r.min()*100:.1f}% | yr",(r.groupby(T.t.dt.year).sum()*100).round(1).to_dict())
