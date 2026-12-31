"""Leads 93-97, fixed in advance: gains run inside the day and nothing is held at night, so no financing. US500, NAS100, US30 from 2021.
93 noise-area momentum (published rule: every 30 min, long/short outside the usual range of moves from the open, stop at the VWAP or the band, flat at the close),
sized to 10 % yearly volatility. 94 opening range 5 min, target 10 R. 95 opening range 60 min. 96 opening range 30 min in the direction of the 200-day trend.
97 portfolio of lead 12 (0.25 % risk) and the EA (0.5 % risk). Clean years for these rules do not exist, 2026 is shown apart."""
import sys,numpy as np,pandas as pd,leads2 as L,orb,trend
from obgen import ROOT
U=['US500','NAS100','US30']; hh=orb.hh; ts=lambda y:pd.Timestamp(str(y)).timestamp()
def noise(s,h0=hh(16,30),N=386,xs=1.):
    m=L.m1(s); m=m[(m.time%86400>=h0)&(m.time%86400<h0+N*60)]; d=m.time//86400; k=((m.time%86400-h0)//60).astype(int); idx=pd.Index(np.unique(d)); pv=lambda c:pd.DataFrame({'d':d,'k':k,'v':c}).pivot(index='d',columns='k',values='v').reindex(columns=range(N)).ffill(axis=1)
    c=pv(m.close); o=pv(m.open); vol=pd.read_parquet(ROOT/f'data/m1/{s}.parquet',columns=['time','tick_volume']).set_index('time').tick_volume.reindex(m.time).to_numpy()
    tp=(m.high+m.low+m.close)/3; pvv=pv(tp*vol).fillna(0).cumsum(axis=1); vw=(pvv/pv(vol).fillna(0).cumsum(axis=1)).to_numpy()
    op=o[0]; ok=m.groupby(d).size().reindex(idx)>N*.78; mv=(c.div(op,axis=0)-1).abs(); sg=mv.rolling(14).mean().shift(1).to_numpy(); C,O=c.to_numpy(),o.to_numpy(); op=op.to_numpy(); pc=np.r_[np.nan,C[:-1,N-1]]; dv=pd.Series(C[:,N-1]).pct_change().rolling(14).std().shift(1).to_numpy(); sp=xs*max(m.spread.median(),1)*L.SP.loc[s,'point']; R=[]
    for i in range(15,len(idx)):
        if not ok.iloc[i] or not np.isfinite(sg[i,200]) or not np.isfinite(op[i]): continue
        ub=max(op[i],pc[i])*(1+sg[i]); lb=min(op[i],pc[i])*(1-sg[i]); pos=0; ret=0; e=0; lev=min(3,.0063/dv[i]) if dv[i]>0 else 0
        for t in range(29,N,30):
            x=C[i,t]; want=pos
            if pos>0 and x<max(ub[t],vw[i,t]): want=0
            if pos<0 and x>min(lb[t],vw[i,t]): want=0
            if want==0: want=1 if x>ub[t] and x>vw[i,t] else -1 if x<lb[t] and x<vw[i,t] else 0
            if t>=N-27 and pos==0: want=0
            if want!=pos:
                f=O[i,min(t+1,N-1)]
                if pos: ret+=pos*(f/e-1)-0; R.append((s,idx[i]*86400,pos*(f/e-1)-sp/f,lev))
                pos=want; e=f
        if pos: f=C[i,N-1]; R.append((s,idx[i]*86400,pos*(f/e-1)-sp/f,lev))
    T=pd.DataFrame(R,columns=['s','t','ret','lev']); T['w']=T.lev/3; return T
def st(x,a,b):
    x=x[(x.index>=ts(a))&(x.index<ts(b))]; e=(1+x).cumprod(); y=(min(ts(b),ts('2026-12-31'))-ts(a))/86400/365.25; c=e.iloc[-1]**(1/y)-1; dd=(1-e/np.maximum(e.cummax(),1)).max(); return f'{c*100:6.1f} {dd*100:5.1f} {c/dd:5.2f}'
def day(T,f): return (T.ret/T.risk*f).groupby(T.t//86400*86400).sum()
if __name__=='__main__':
    N=pd.concat([noise(s) for s in U]); P={}; TT={}
    P['93 noise-area momentum']=(N.ret*N.w).groupby(N.t).sum(); TT['93 noise-area momentum']=N
    L12=pd.concat([orb.orb(s,hh(16,30),hh(22,55)) for s in U]); TT['12 opening range 30 min (reference)']=L12
    TT['94 opening range 5 min, target 10R']=pd.concat([orb.orb(s,hh(16,30),hh(22,55),300,10) for s in U]); TT['95 opening range 60 min']=pd.concat([orb.orb(s,hh(16,30),hh(22,55),3600) for s in U])
    G=[]
    for s,g in L12.groupby('s'): D=L.D(s); i=np.searchsorted(D.time.to_numpy(),g.t.to_numpy()//86400*86400)-1; G.append(g[(D.up.to_numpy()[i]&(g.dir>0))|(~D.up.to_numpy()[i]&(g.dir<0))])
    TT['96 opening range 30 min with the trend']=pd.concat(G)
    for k in TT:
        if k not in P: P[k]=day(TT[k],.0025)
    import filters as F
    B=F.sim(); B=B[B.t>=ts(2021)]; TT['EA as it is, 0.5 % risk']=B; b=(B.ret/B.risk*.005).groupby(B.tx).sum(); P['EA as it is, 0.5 % risk']=b; P['97 EA + opening range 30 min']=b.add(P['12 opening range 30 min (reference)'],fill_value=0)
    h=trend.hold('US500'); h.index=h.index.astype('datetime64[s]').astype('int64'); P['US500 held as CFD']=h; h2=trend.hold('US500',cfd=False); h2.index=h.index; P['US500 held, price only']=h2
    print(f"{'%/yr  maxDD ratio':38s}| 2021-23 | 2024-25 | 2026 | 2021-26 | trades WR PF")
    for k,x in P.items():
        T=TT.get(k); i='' if T is None else f"{len(T)} {(T.ret>0).mean():.2f} {(lambda r:r[r>0].sum()/-r[r<0].sum())(T.ret*T.w if 'w' in T else T.ret/T.risk):.2f}"; print(f"{k:38s}| {st(x,2021,2024)} | {st(x,2024,2026)} | {st(x,2026,2027)} | {st(x,2021,2027)} | {i}",flush=True)
        if k[:2].isdigit() and k[:2]!='12' and T is not None: T=T.copy(); T['risk']=T.get('risk',1/T.lev if 'lev' in T else 1); T.to_parquet(ROOT/f'data/lead_{k[:2]}.parquet')
