"""Second search: leads fixed in advance from published effects, one textbook setting each, no tuning.
Server clock = New York + 7 h, so 16:30 = NYSE open, 23:00 = NYSE close, all year.
Design 2021-2023, check 2024-2025, confirmation 2026. Every rule run is printed: the count is part of the result."""
import sys,numpy as np,pandas as pd
from functools import lru_cache
from obgen import COST,ROOT
US=['US500','NAS100','US30']; IDX=US+['GER40']; FX=['EURUSD','GBPUSD','AUDUSD','NZDUSD','USDCAD','USDCHF','USDJPY']
SWAP=lambda s,d:(.0002 if d>0 else 0) if s in IDX+['XAUUSD','XAGUSD'] else .0005 if s=='BTCUSD' else .00003
@lru_cache(None)
def m1(s):
    d=pd.read_parquet(ROOT/f'data/m1/{s}.parquet'); d=d[d.time>=1609459200]
    pt={'XAUUSD':.01,'XAGUSD':.001}.get(s,.01 if s in IDX+['BTCUSD'] else .001 if 'JPY' in s else .00001)
    return d.time.to_numpy(),d.open.to_numpy(),d.high.to_numpy(),d.low.to_numpy(),d.close.to_numpy(),np.maximum(d.spread.to_numpy()*pt,COST[s][0])
@lru_cache(None)
def day(s,skip=0):
    """D1 bars rebuilt from M1, weekdays only."""
    t,o,h,l,c,sp=m1(s); k=t//86400; f=np.r_[0,np.flatnonzero(np.diff(k))+1]
    D=pd.DataFrame(dict(d=k[f]*86400,o=o[f],h=np.maximum.reduceat(h,f),l=np.minimum.reduceat(l,f),c=c[np.r_[f[1:]-1,len(c)-1]])); w=(D.d//86400+3)%7; return D[w<5].reset_index(drop=True)
def at(s,t,tol=None):
    """index of the first minute at or after t (within tol), -1 if none"""
    T=m1(s)[0]; t=np.asarray(t); tol=np.where(t%86400==0,5*3600,900) if tol is None else tol  # indices and metals open at 01:00
    i=np.searchsorted(T,t); i=np.minimum(i,len(T)-1); return np.where((T[i]>=t)&(T[i]-t<=tol),i,-1)
def deal(s,ti,to,d,stop=None,target=None):
    """market in at ti, out at to; optional stop/target price arrays, stop first inside a minute."""
    T,O,Hh,Ll,C,S=m1(s); ti,to,d=map(np.asarray,(ti,to,d)); a,b=at(s,ti),at(s,to,4*86400); out=[]
    for q in range(len(ti)):
        i,j,x=a[q],b[q],d[q]
        if i<0 or j<=i or x==0: continue
        px=O[i]+(S[i] if x>0 else 0); xp=O[j]+(0 if x>0 else S[j])
        if stop is not None or target is not None:
            sp=0 if x>0 else S[i:j]
            adv=(Ll[i:j] if x>0 else Hh[i:j]+sp); fav=(Hh[i:j] if x>0 else Ll[i:j]+sp); n=j-i
            ks=n if stop is None else (lambda m:np.argmax(m) if m.any() else n)(x*(adv-stop[q])<=0)
            kt=n if target is None else (lambda m:np.argmax(m) if m.any() else n)(x*(fav-target[q])>=0)
            if ks<=kt and ks<n: g=O[i+ks]+(0 if x>0 else S[i+ks]); xp=min(stop[q],g) if x>0 else max(stop[q],g); j=i+ks
            elif kt<n: xp=target[q]; j=i+kt
        ni=T[j]//86400-T[i]//86400
        out.append((s,T[i],T[j],x,x*(xp/px-1)-COST[s][1]/px-ni*SWAP(s,x)))
    return pd.DataFrame(out,columns=['s','t','tx','dir','ret'])
hh=lambda h,m=0:h*3600+m*60
def clock(s,h0,h1,d,nxt=0):
    D=day(s).d.to_numpy(); k=np.r_[D[1:],D[-1]] if nxt else D; return deal(s,D+h0,k+h1,np.full(len(D),d))
def daily(s,sig,ex,maxd=10):
    """long at next open after sig on the closed day, out at next open after ex"""
    D=day(s); d=D.d.to_numpy(); n=len(D); i=0; a=[];b=[]
    while i<n-2:
        if not sig[i]: i+=1; continue
        j=i+1
        while j<n-2 and not ex[j] and j-i<maxd: j+=1
        a.append(d[i+1]); b.append(d[j+1]); i=j
    return deal(s,a,b,np.ones(len(a))) if a else pd.DataFrame(columns=['s','t','tx','dir','ret'])
def tail_sma(s):
    q=pd.read_parquet(ROOT/f'data/m1/{s}_D1.parquet'); m=pd.Series((q.close>q.close.rolling(200).mean()).to_numpy(),index=q.time); return m.reindex(day(s).d).fillna(False).to_numpy(bool)
L={}
def lead(n): return lambda f:L.setdefault(n,f)
cat=lambda S,f:pd.concat([f(s) for s in S])
lead('01 index overnight long 22:55-16:30')(lambda:cat(US,lambda s:clock(s,hh(22,55),hh(16,30),1,1)))
lead('02 index cash session long 16:30-22:55')(lambda:cat(US,lambda s:clock(s,hh(16,30),hh(22,55),1)))
lead('03 index drift at European open 09-10h')(lambda:cat(US,lambda s:clock(s,hh(9),hh(10),1)))
lead('04 EUR/GBP short in Europe 10-17h')(lambda:cat(['EURUSD','GBPUSD'],lambda s:clock(s,hh(10),hh(17),-1)))
lead('05 EUR/GBP long in US 17-23h')(lambda:cat(['EURUSD','GBPUSD'],lambda s:clock(s,hh(17),hh(23),1)))
lead('06 USDJPY long in Tokyo 02-10h')(lambda:clock('USDJPY',hh(2),hh(10),1))
lead('07 gold long Asia 01:05-10h')(lambda:clock('XAUUSD',hh(1,5),hh(10),1))
lead('08 gold short London 10-17h')(lambda:clock('XAUUSD',hh(10),hh(17),-1))
@lead('09 turn of month, last day to day+3')
def _():
    def f(s):
        D=day(s); m=pd.to_datetime(D.d,unit='s').dt.month.to_numpy(); e=np.flatnonzero(m[1:]!=m[:-1]); e=e[(e>0)&(e+4<len(D))]; d=D.d.to_numpy(); return deal(s,d[e],d[e+4],np.ones(len(e)))
    return cat(IDX,f)
@lead('10 turnaround Tuesday')
def _():
    def f(s):
        D=day(s); w=((D.d//86400+3)%7).to_numpy(); c=D.c.to_numpy(); d=D.d.to_numpy(); e=np.flatnonzero((w[1:-2]==0)&(c[1:-2]<c[:-3]))+1; return deal(s,d[e+1],d[e+2],np.ones(len(e)))
    return cat(IDX,f)
@lead('11 double seven (7-day low, trend)')
def _():
    def f(s): D=day(s); return daily(s,((D.c<=D.c.rolling(7).min())&tail_sma(s)).to_numpy(),(D.c>=D.c.rolling(7).max()).to_numpy(),20)
    return cat(IDX,f)
@lead('12 opening range breakout 30 min')
def _():
    def f(s):
        T,O,Hh,Ll,C,S=m1(s); R=[]
        for d in day(s).d.to_numpy():
            a,b,z=np.searchsorted(T,[d+hh(16,30),d+hh(17),d+hh(22,55)])
            if b-a<25 or z-b<200: continue
            hi,lo=Hh[a:b].max(),Ll[a:b].min(); u=C[b:z]>hi; v=C[b:z]<lo; k=np.argmax(u|v)
            if not (u|v).any(): continue
            x=1 if u[k] else -1; R.append((T[b+k]+60,d+hh(22,55),x,lo if x>0 else hi))
        R=np.array(R); return deal(s,R[:,0].astype(int),R[:,1].astype(int),R[:,2],stop=R[:,3])
    return cat(US,f)
@lead('13 fade the cash-open gap 0.2-1 %')
def _():
    def f(s):
        T,O,Hh,Ll,C,S=m1(s); D=day(s).d.to_numpy(); a=at(s,D+hh(16,30)); b=at(s,D+hh(22,59)); R=[]
        for k in range(1,len(D)):
            if a[k]<0 or b[k-1]<0: continue
            p,o=C[b[k-1]],O[a[k]]; g=o/p-1
            if .002<abs(g)<.01: R.append((D[k]+hh(16,30),D[k]+hh(22,55),-np.sign(g),o+(o-p),p))
        R=np.array(R); return deal(s,R[:,0].astype(int),R[:,1].astype(int),R[:,2],stop=R[:,3],target=R[:,4])
    return cat(US,f)
@lead('14 last half hour follows the day')
def _():
    def f(s):
        T,O,Hh,Ll,C,S=m1(s); D=day(s).d.to_numpy(); a=at(s,D+hh(17)); b=at(s,D+hh(22,59)); e=[k for k in range(1,len(D)) if a[k]>=0 and b[k-1]>=0]; x=[np.sign(O[a[k]]-C[b[k-1]]) for k in e]; return deal(s,D[e]+hh(22,30),D[e]+hh(22,58),x)
    return cat(US,f)
@lead('15 weekend gap fade, majors')
def _():
    def f(s):
        D=day(s); d=D.d.to_numpy(); w=(d//86400+3)%7; R=[]
        for k in range(1,len(D)-1):
            g=D.o[k]/D.c[k-1]-1
            if w[k]==0 and abs(g)>.001: R.append((d[k]+hh(1),d[k]+hh(23),-np.sign(g),D.c[k-1]))
        R=np.array(R); T,O,*_=m1(s); i=at(s,R[:,0].astype(int)); ok=(i>=0)&(R[:,2]*(R[:,3]-O[i])>0); R=R[ok]; return deal(s,R[:,0].astype(int),R[:,1].astype(int),R[:,2],target=R[:,3])
    return cat(FX,f)
@lead('16 night range reversion, quiet pairs')
def _():
    def f(s):
        T,O,Hh,Ll,C,S=m1(s); k=T//900; e=np.r_[np.flatnonzero(np.diff(k)),len(T)-1]; c=pd.Series(C[e]); t=(k[e]+1)*900; m=c.rolling(20).mean(); sd=c.rolling(20).std(); z=((c-m)/sd).to_numpy(); h=t%86400; R=[]; busy=0
        for q in np.flatnonzero((np.abs(z)>2)&(h>=hh(1))&(h<hh(5))):
            if t[q]<busy: continue
            x=-np.sign(z[q]); R.append((t[q],t[q]//86400*86400+hh(8),x,c[q]-x*4*sd[q],m[q])); busy=t[q]+7200
        R=np.array(R); return deal(s,R[:,0].astype(int),R[:,1].astype(int),R[:,2],stop=R[:,3],target=R[:,4])
    return cat(['EURGBP','EURUSD','GBPUSD','USDCHF','USDCAD','AUDUSD','NZDUSD'],f)
@lead('17 trend 60 days, weekly hold, all markets')
def _():
    def f(s): D=day(s); d=D.d.to_numpy(); c=D.c.to_numpy(); e=np.arange(60,len(D)-6,5); return deal(s,d[e+1],d[e+6],np.sign(c[e]-c[e-60]))
    return cat(IDX+FX+['XAUUSD','XAGUSD','BTCUSD'],f)
@lead('18 weekly reversal across USD pairs')
def _():
    P=pd.concat({s:day(s).set_index('d').c for s in FX},axis=1).dropna(); sg=np.array([1 if s.endswith('USD') else -1 for s in FX]); R=np.log(P).diff(5)*sg; d=P.index.to_numpy(); o=[]
    for k in range(5,len(P)-6,5):
        r=R.iloc[k].to_numpy(); r=np.argsort(r)
        for q,x in((r[0],1),(r[1],1),(r[-1],-1),(r[-2],-1)): o.append((FX[q],d[k+1],d[k+6],x*sg[q]))
    O=pd.DataFrame(o,columns=list('sabx')); return pd.concat([deal(s,g.a.to_numpy(),g.b.to_numpy(),g.x.to_numpy()) for s,g in O.groupby('s')])
PAIRS=[('US500','NAS100'),('US500','US30'),('GER40','US500'),('EURUSD','GBPUSD'),('AUDUSD','NZDUSD'),('XAUUSD','XAGUSD'),('EURUSD','USDCHF')]
def pairs(sec,w,mx):
    out=[]
    for a,b in PAIRS:
        f=lambda s:pd.Series(m1(s)[4],index=(m1(s)[0]//sec+1)*sec).groupby(level=0).last()
        P=np.log(pd.concat([f(a),f(b)],axis=1).dropna()); x,y=P.iloc[:,0],P.iloc[:,1]; be=(x.rolling(w).cov(y)/y.rolling(w).var()).clip(-3,3); sp=x-be*y; z=((sp-sp.rolling(w).mean())/sp.rolling(w).std()).to_numpy(); t=P.index.to_numpy(); be=be.to_numpy(); i=w
        while i<len(t)-2:
            if not 2<abs(z[i])<4: i+=1; continue
            d=-np.sign(z[i]); j=i+1
            while j<len(t)-1 and d*z[j]<0 and abs(z[j])<4 and j-i<mx: j+=1
            A=deal(a,[t[i]],[t[j]],[d]); B=deal(b,[t[i]],[t[j]],[-d*np.sign(be[i])])
            if len(A) and len(B): out.append((a+'/'+b,A.t[0],A.tx[0],d,(A.ret[0]+abs(be[i])*B.ret[0])/(1+abs(be[i]))))
            i=j+1
    return pd.DataFrame(out,columns=['s','t','tx','dir','ret'])
lead('19 pairs, daily z-score 60')(lambda:pairs(86400,60,40))
lead('20 pairs, hourly z-score 240')(lambda:pairs(3600,240,240))
def stat(T):
    if len(T)<8: return f'n={len(T):5d} '+' '*36
    r=T.ret; w=T.groupby(T.t//604800).ret.sum(); return f"n={len(r):5d} WR {(r>0).mean():.2f} {r.mean()*1e4:+6.1f}bp PF {r[r>0].sum()/max(-r[r<0].sum(),1e-9):4.2f} t{w.mean()/w.std()*len(w)**.5:+5.1f}"
Yr=lambda T:pd.to_datetime(T.t,unit='s').dt.year
if __name__=='__main__':
    for n in sorted(L):
        if len(sys.argv)>1 and not any(n.startswith(a) for a in sys.argv[1:]): continue
        T=L[n](); T.to_parquet(ROOT/f"data/lead_{n[:2]}.parquet"); y=Yr(T)
        print(f"{n:42s}| 21-23 {stat(T[y<2024])} | 24-25 {stat(T[(y>=2024)&(y<2026)])} | 26 {stat(T[y==2026])}",flush=True)
