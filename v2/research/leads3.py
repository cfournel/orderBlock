"""Leads 47-54 (intraday, new markets) and the diagnosis of lead 30: same rule before costs, and against random days in the same uptrend."""
import sys,numpy as np,pandas as pd,leads2 as L
from obgen import ROOT
hh=lambda h,m=0:h*3600+m*60
def ix(T,t,tol=900):
    i=np.minimum(np.searchsorted(T,t),len(T)-1); return np.where((T[i]>=t)&(T[i]-t<=tol),i,-1)
def deal(s,ti,to,d):
    m=L.m1(s); T,O=m.time.to_numpy(),m.open.to_numpy(); pt=L.SP.loc[s,'point']; S=np.maximum(m.spread.to_numpy(),max(m.spread.median(),1))*pt; cm=L.cost(s)[1]
    ti,to,d=map(np.asarray,(ti,to,d)); a,b=ix(T,ti),ix(T,to,3*86400); ok=(a>=0)&(b>a)&(d!=0); a,b,d=a[ok],b[ok],d[ok]
    e=O[a]+np.where(d>0,S[a],0); x=O[b]+np.where(d>0,0,S[b]); r=d*(x/e-1)-cm-(T[b]//86400-T[a]//86400)*-np.array([L.swap(s,q,p) for q,p in zip(d,e)]); return pd.DataFrame(dict(s=s,t=T[a],tx=T[b],dir=d,ret=r,risk=.01))
def mv(s,h0,h1,ds):
    """return between two clock times on each day"""
    m=L.m1(s); T,O=m.time.to_numpy(),m.open.to_numpy(); a,b=ix(T,ds+h0),ix(T,ds+h1); return np.where((a>=0)&(b>=0),O[b]/O[a]-1,0)
def days(s): d=np.unique(L.m1(s).time.to_numpy()//86400); return d[(d+3)%7<5]*86400
def follow(lead,h0,h1,tg,a,b,sign,nxt):
    R=[]
    for s in tg:
        d=days(lead); n=np.r_[d[1:],d[-1]] if nxt else d; g=mv(lead,h0,h1,d); k=np.abs(g)>.003; R.append(deal(s,n[k]+a,n[k]+b,sign*np.sign(g[k])))
    return pd.concat(R)
def night(S,h0,h1,out):
    R=[]
    for s in S:
        m=L.m1(s); q=m.groupby(m.time//900).close.last(); t=(q.index.to_numpy()+1)*900; z=((q-q.rolling(20).mean())/q.rolling(20).std()).to_numpy(); h=t%86400; k=(np.abs(z)>2)&(h>=h0)&(h<h1); a=t[k]; keep=[];last=0
        for i,x in enumerate(a):
            if x>=last: keep.append(i); last=x+7200
        R.append(deal(s,a[keep],a[keep]+7200,-np.sign(z[k][keep])))
    return pd.concat(R)
def close_dip(S,h):
    """dip known just before the close: buy at h, sell at the same hour next day or later when the running IBS is high"""
    R=[]
    for s in S:
        m=L.m1(s); m=m[m.time%86400<h]; g=m.groupby(m.time//86400); q=g.agg(h=('high','max'),l=('low','min'),c=('close','last')); q=q[(q.index.to_numpy()+3)%7<5]; i=((q.c-q.l)/(q.h-q.l)).to_numpy(); up=(q.c>q.c.rolling(200).mean()).to_numpy(); d=q.index.to_numpy()*86400; a=[];b=[];k=0
        while k<len(d)-2:
            if not(i[k]<.2 and up[k]): k+=1; continue
            j=k+1
            while j<len(d)-1 and i[j]<=.8 and j-k<10: j+=1
            a.append(d[k]+h); b.append(d[j]+h); k=j+1
        R.append(deal(s,np.array(a),np.array(b),np.ones(len(a))))
    return pd.concat(R)
US=['US500','NAS100','US30']; EU=['GER40','FRA40','EUSTX50','UK100']; AS=['JPN225','AUS200','HK50']
Q={'47 US cash session followed in Asia next day':lambda:follow('US500',hh(16,30),hh(22,50),AS,hh(4),hh(8),1,1),
'48 US late session followed in Europe next day':lambda:follow('US500',hh(18,30),hh(22,50),EU,hh(10),hh(18,25),1,1),
'49 Europe morning followed in US cash session':lambda:follow('GER40',hh(10),hh(16),US,hh(16,30),hh(22,50),1,0),
'50 Asia session faded in Europe':lambda:follow('JPN225',hh(2),hh(8),EU,hh(10),hh(18,25),-1,0),
'51 night z-score fade 2 h, crosses 01-05h':lambda:night(L.XX,hh(1),hh(5),0),
'52 index z-score fade 2 h, cash hours':lambda:night(US+['GER40'],hh(17),hh(20),0),
'53 dip bought at 22:50, US indices + US2000':lambda:close_dip(US+['US2000'],hh(22,50)),
'54 dip bought at 18:20, European indices':lambda:close_dip(EU+['E35','NETH25'],hh(18,20))}
if __name__=='__main__':
    if sys.argv[1]=='diag':
        cs,sw=L.cost,L.swap; rng=np.random.default_rng(1)
        for nm,S in(('US indices',US),('GER40',['GER40']),('11 new',L.NEW),('7 stocks',L.STK)):
            net=L.A(S,L.dip,L.out); L.cost=lambda s:(0,0); L.swap=lambda s,d,p:0; g=L.A(S,L.dip,L.out)
            rd=[]
            for k in range(20):
                T=L.A(S,lambda q:q.up&pd.Series(rng.random(len(q))<.12,index=q.index),L.out); T=T[T.t<1767225600]; rd.append((T.ret.mean()*1e4,(T.ret>0).mean()))
            L.cost,L.swap=cs,sw; g=g[g.t<1767225600]; net=net[net.t<1767225600]; rd=np.array(rd); print(f"{nm:12s} n={len(g)} before costs {g.ret.mean()*1e4:+.1f}bp WR {(g.ret>0).mean():.2f} | after costs {net.ret.mean()*1e4:+.1f}bp | random days in uptrend, before costs {rd[:,0].mean():+.1f}bp (sd {rd[:,0].std():.1f}) WR {rd[:,1].mean():.2f}",flush=True)
        for s in L.IDX: T=L.run(s,L.dip,L.out); print(s,L.stat(T[T.t<1767225600]))
        for s in L.XX: print(s,'cost bp',round(L.cost(s)[0]/L.m1(s).close.median()*1e4,2),end=' ')
    else:
        for n,f in Q.items():
            if n[:2] not in sys.argv[1:]: continue
            T=f(); T.to_parquet(ROOT/f'data/lead_{n[:2]}.parquet'); y=pd.to_datetime(T.t,unit='s').dt.year; print(f"{n:46s}| 21-23 {L.stat(T[y<2024])} | 24-25 {L.stat(T[(y>=2024)&(y<2026)])}",flush=True)
