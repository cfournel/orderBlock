"""Lead 12 (30-minute opening range breakout, frozen) on data it has never seen: US indices April-December 2026, US2000, and leads 73-74: European indices, crosses of the same idea.
Same rule as leads.py: first M1 close outside the 16:30-17:00 range, stop on the other side, out at 22:55. Cost = bar spread, no swap (flat at night)."""
import sys,numpy as np,pandas as pd,leads2 as L
from obgen import ROOT
hh=lambda h,m=0:h*3600+m*60
def orb(s,op,cl,rng=1800,tgt=None,extra=0.):
    m=L.m1(s); T,O,H,Lo,C=(m[c].to_numpy() for c in('time','open','high','low','close')); pt=L.SP.loc[s,'point']; S=np.maximum(m.spread.to_numpy(),max(m.spread.median(),1))*pt+extra; R=[]
    d=np.unique(T//86400); d=d[(d+3)%7<5]*86400
    for x0 in d:
        a,b,z=np.searchsorted(T,[x0+op,x0+op+rng,x0+cl])
        if b-a<rng/60-5 or z-b<120 or z>=len(T): continue
        hi,lo=H[a:b].max(),Lo[a:b].min(); u=C[b:z-1]>hi; v=C[b:z-1]<lo; w=u|v
        if not w.any(): continue
        k=int(np.argmax(w)); x=1 if u[k] else -1; i=b+k+1; e=O[i]+(S[i] if x>0 else 0); sl=lo if x>0 else hi; rk=abs(e-sl); A=0 if x>0 else S[i:z]
        adv=(Lo[i:z] if x>0 else H[i:z]+A); fav=(H[i:z] if x>0 else Lo[i:z]+A); hs=x*(adv-sl)<=0; n=z-i; ks=int(np.argmax(hs)) if hs.any() else n; kt=n
        if tgt: ht=x*(fav-(e+x*tgt*rk))>=0; kt=int(np.argmax(ht)) if ht.any() else n
        if ks<=kt and ks<n: g=O[i+ks]+(0 if x>0 else S[i+ks]); xp=min(sl,g) if x>0 else max(sl,g); j=i+ks
        elif kt<n: xp=e+x*tgt*rk; j=i+kt
        else: j=z; xp=O[z]+(0 if x>0 else S[z])
        R.append((s,T[i],T[j],x,x*(xp/e-1),rk/e))
    return pd.DataFrame(R,columns=['s','t','tx','dir','ret','risk'])
ts=lambda s:pd.Timestamp(s).timestamp()
PER=(('2021-01-01','2024-01-01'),('2024-01-01','2026-01-01'),('2026-01-01','2026-04-01'),('2026-04-01','2027-01-01'))
def show(n,T,per=PER): print(f'{n:34s}',' | '.join(a[2:7]+' '+L.stat(T[(T.t>=ts(a))&(T.t<ts(b))]) for a,b in per),flush=True)
US=['US500','NAS100','US30']; EU=['GER40','FRA40','EUSTX50','UK100','NETH25','E35']
if __name__=='__main__':
    T=pd.concat([orb(s,hh(16,30),hh(22,55)) for s in US]); T.to_parquet(ROOT/'data/orb_us.parquet'); show('12 US (frozen)',T)
    for s in US: show('   '+s,T[T.s==s])
    show('12 US2000 (new market)',orb('US2000',hh(16,30),hh(22,55)))
    E=pd.concat([orb(s,hh(10),hh(18,25)) for s in EU]); E.to_parquet(ROOT/'data/lead_73.parquet'); show('73 Europe, 10:00 open',E)
    for s in EU: show('   '+s,E[E.s==s])
    G=pd.concat([orb(s,hh(16,30),hh(22,55)) for s in('XAUUSD','XAGUSD')]); G.to_parquet(ROOT/'data/lead_74.parquet'); show('74 gold silver, US open',G)
    q=T.groupby(pd.to_datetime(T.t,unit='s').dt.to_period('Q')); print('US by quarter, R:',{str(k):round((g.ret/g.risk).sum(),1) for k,g in q})
