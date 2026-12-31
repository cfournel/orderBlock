"""Leads 55-66: night mean reversion on M15 (server 01-05h), the only lead 47-54 positive in both periods. Declared grid: z 2 / 2.5 / 3, exit at the mean
or after 2 h, crosses / majors. Exit at the mean carries a stop as far as 2 x the target distance and a 08h time exit. Bid bars; the ask side pays the bar spread."""
import sys,numpy as np,pandas as pd,leads2 as L
from numba import njit
from obgen import ROOT
MAJ=['EURUSD','GBPUSD','AUDUSD','NZDUSD','USDCAD','USDCHF']
@njit(cache=True)
def walk(O,H,Lo,S,T,i,x,sl,tp,te):
    ent=O[i]+(S[i] if x>0 else 0)
    j=i
    while j<len(O)-1 and T[j]<te:
        a=0 if x>0 else S[j]
        if x*((Lo[j] if x>0 else H[j]+a)-sl)<=0: return ent,(min(sl,O[j]) if x>0 else max(sl,O[j]+a)),j
        if x*((H[j] if x>0 else Lo[j]+a)-tp)>=0: return ent,tp,j
        j+=1
    return ent,O[j]+(0 if x>0 else S[j]),j
def run(s,zz,mean,h0=1,h1=5,extra=0,k=2):
    m=L.m1(s); T,O,H,Lo=(m[c].to_numpy() for c in('time','open','high','low')); pt=L.SP.loc[s,'point']; S=(np.maximum(m.spread.to_numpy(),1)+extra)*pt
    q=m.groupby(m.time//900).close.last(); t=(q.index.to_numpy()+1)*900; mu=q.rolling(20).mean().to_numpy(); sd=q.rolling(20).std().to_numpy(); c=q.to_numpy(); z=(c-mu)/sd; h=t%86400; R=[]; busy=0
    for e in np.flatnonzero((np.abs(z)>zz)&(h>=h0*3600)&(h<h1*3600)):
        if t[e]<busy: continue
        i=np.searchsorted(T,t[e]); x=-np.sign(z[e])
        if i>=len(T)-1 or T[i]-t[e]>300: continue
        g=abs(c[e]-mu[e]); sl,tp,te=(c[e]-x*k*g,mu[e],t[e]//86400*86400+8*3600) if mean else (c[e]-x*1e9,c[e]+x*1e9,t[e]+7200)
        a,b,j=walk(O,H,Lo,S,T,i,x,sl,tp,te); R.append((s,T[i],T[j],x,x*(b/a-1)-.000045,k*g/a if mean else .001)); busy=T[j]+60
    return pd.DataFrame(R,columns=['s','t','tx','dir','ret','risk'])
if __name__=='__main__':
    n=55
    for gn,S in(('crosses',L.XX),('majors',MAJ)):
        for mean in(0,1):
            for zz in(2,2.5,3):
                T=pd.concat([run(s,zz,mean) for s in S]); T.to_parquet(ROOT/f'data/lead_{n}.parquet'); y=pd.to_datetime(T.t,unit='s').dt.year; U=T[y<2026]
                x=pd.concat([run(s,zz,mean,extra=5) for s in S]); x=x[x.t<1767225600]
                print(f"{n} night {gn} z{zz} {'exit mean' if mean else 'exit 2 h'} | 21-23 {L.stat(T[y<2024])} | 24-25 {L.stat(T[(y>=2024)&(y<2026)])} | with +0.5 pip: {L.stat(x)}",flush=True); n+=1
