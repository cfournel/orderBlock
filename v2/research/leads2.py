"""Leads 30-49, fixed in advance: one textbook setting each, no tuning. Daily rules on 14 indices, 7 stocks, metals, crosses.
Fills at the D1 open, spread = median spread of the first 5 minutes of the day, today's broker swap on every night, commission on forex.
Periods: 17-20 (daily file only), 21-23 design, 24-25 check, 26 only with --final."""
import sys,numpy as np,pandas as pd
from functools import lru_cache
from obgen import ROOT
OLD=['US500','NAS100','US30','GER40']; NEW=['AUS200','CA60','E35','EUSTX50','FRA40','HK50','JPN225','UK100','NETH25','CHINAH','US2000']; IDX=OLD+NEW
STK=['Apple','Microsoft','Amazon','Alphabet-A','Meta','Tesla','Berkshire']; XX=['AUDCAD','AUDNZD','NZDCAD','EURCHF','EURGBP']
SP=pd.read_csv(ROOT/'data/specs.csv').set_index('name')
def swap(s,d,px):   # fraction of price per night
    r=SP.loc[s]; v=r.swaplong if d>0 else r.swapshort; return v/100/360 if r.swapmode==5 else v*r.point/px
@lru_cache(4)
def m1(s):
    d=pd.read_parquet(ROOT/f'data/m1/{s}.parquet',columns=['time','open','high','low','close','spread']); return d[d.time>=1609459200].reset_index(drop=True)
@lru_cache(None)
def cost(s):
    d=m1(s); k=d.time//86400; first=d.groupby(k).head(5).spread.median(); pt=SP.loc[s,'point']; c=d.close.median()
    return max(first,d.spread.median(),1)*pt, (.000045 if s in XX or len(s)==6 and SP.loc[s,'path'].startswith('Forex') else 0)
@lru_cache(None)
def D(s,sec=86400):
    if sec==86400: q=pd.read_parquet(ROOT/f'data/m1/{s}_D1.parquet')[['time','open','high','low','close']]
    else:
        d=m1(s); q=d.groupby(d.time//sec*sec).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last')).rename_axis('time').reset_index()
    q=q[(q.time//86400+3)%7<5].reset_index(drop=True).astype(float); c,h,l,o=q.close,q.high,q.low,q.open; p=c.shift()
    q['atr']=(np.maximum(h,p)-np.minimum(l,p)).ewm(alpha=1/14,adjust=False).mean(); q['ibs']=(c-l)/(h-l).replace(0,np.nan); q['sma']=c.rolling(200).mean(); q['m5']=c.rolling(5).mean()
    u=c.diff(); a=u.clip(lower=0).ewm(alpha=.5,adjust=False).mean(); b=(-u).clip(lower=0).ewm(alpha=.5,adjust=False).mean(); q['rsi']=100*a/(a+b); q['z']=(c-c.rolling(20).mean())/c.rolling(20).std(); q['lo7']=c<=c.rolling(7).min(); q['hi7']=c>=c.rolling(7).max()
    q['up']=c>q.sma
    if sec!=86400:
        E=D(s); i=np.searchsorted(E.time.to_numpy()+86400,q.time.to_numpy()+sec,side='right')-1; q['up']=E.up.to_numpy()[np.maximum(i,0)]
    q.loc[:200 if sec==86400 else 30,'up']=False; return q
def run(s,sig,ex,d=1,maxb=10,stop=3,limit=None,win=False,sec=86400):
    """signal on a closed bar, in at the next open (or a limit `limit` ATR away, that bar only); stop in ATR; win = also out at the first close in profit"""
    q=D(s,sec); S=sig(q).fillna(False).to_numpy(bool); X=ex(q).fillna(False).to_numpy(bool); t,o,h,l,c,a=(q[k].to_numpy() for k in('time','open','high','low','close','atr')); sp,cm=cost(s); n=len(q); i=30; R=[]
    while i<n-2:
        if not S[i]: i+=1; continue
        e=i+1; px=o[e]
        if limit:
            lv=c[i]-d*limit*a[i]
            if (l[e]+sp>lv if d>0 else h[e]<lv): i+=1; continue
            px=min(lv,o[e]+sp)-sp if d>0 else max(lv,o[e])
        ent=px+(sp if d>0 else 0); sl=ent-d*stop*a[i] if stop else None; j=e
        while True:
            if sl is not None and (l[j]<=sl if d>0 else h[j]+sp>=sl): f=o[j] if j>e else sl; xp=(min(sl,f) if d>0 else max(sl,f+sp)); tx=t[j]; break
            if X[j] or j-e+1>=maxb or j>=n-2 or (win and d*(c[j]+(0 if d>0 else sp)-ent)>0): xp=o[j+1]+(0 if d>0 else sp); tx=t[j+1]; break
            j+=1
        nt=tx//86400-t[e]//86400; R.append((s,t[e],tx,d,d*(xp/ent-1)-cm+nt*swap(s,d,ent),a[i]*(stop or 3)/ent)); i=max(j,i+1)
    return pd.DataFrame(R,columns=['s','t','tx','dir','ret','risk'])
A=lambda S,*a,**k:pd.concat([run(s,*a,**k) for s in S])
B=lambda S,lo,hi,xl,xs,**k:pd.concat([A(S,lo,xl,**k),A(S,hi,xs,d=-1,**k)])
dip=lambda q:(q.ibs<.2)&q.up; out=lambda q:q.ibs>.8; no=lambda q:q.ibs>9
v3=lambda q:((q.ibs<.2).astype(int)+(q.rsi<10)+q.lo7)
L={'00 reference: rule of the EA, 4 old indices':lambda:A(OLD,dip,out),
'30 same rule, 11 NEW indices':lambda:A(NEW,dip,out),
'31 same rule, 7 stocks':lambda:A(STK,dip,out),
'32 same rule, no trend filter, 15 indices':lambda:A(IDX,lambda q:q.ibs<.2,out),
'33 RSI2<10 in uptrend, out above 5-day avg':lambda:A(IDX,lambda q:(q.rsi<10)&q.up,lambda q:q.close>q.m5),
'34 mirror short: IBS>.8 in downtrend':lambda:A(IDX,lambda q:(q.ibs>.8)&~q.up,lambda q:q.ibs<.2,d=-1),
'35 dip, 2 votes of 3 (IBS, RSI2, 7-day low)':lambda:A(IDX,lambda q:(v3(q)>=2)&q.up,lambda q:(q.close>q.m5)),
'36 dip, out at first close in profit':lambda:A(IDX,dip,no,win=True),
'37 limit .5 ATR below, out first profit':lambda:A(IDX,lambda q:q.up,no,limit=.5,win=True),
'38 dip + limit .5 ATR below':lambda:A(IDX,dip,out,limit=.5),
'39 dip after 1.5 ATR down day':lambda:A(IDX,lambda q:(q.close<q.close.shift()-1.5*q.atr.shift())&q.up,out),
'40 crosses D1 z-score 2, back to mean':lambda:B(XX,lambda q:q.z<-2,lambda q:q.z>2,lambda q:q.z>0,lambda q:q.z<0,maxb=20),
'41 crosses H4 z-score 2':lambda:B(XX,lambda q:q.z<-2,lambda q:q.z>2,lambda q:q.z>0,lambda q:q.z<0,maxb=20,sec=14400),
'42 crosses H1 z-score 2':lambda:B(XX,lambda q:q.z<-2,lambda q:q.z>2,lambda q:q.z>0,lambda q:q.z<0,maxb=20,sec=3600),
'43 crosses D1 IBS both ways':lambda:B(XX,lambda q:q.ibs<.2,lambda q:q.ibs>.8,lambda q:q.ibs>.5,lambda q:q.ibs<.5,maxb=5),
'44 gold and silver, dip rule':lambda:A(['XAUUSD','XAGUSD'],dip,out),
'45 H4 dip in D1 uptrend, 15 indices':lambda:A(IDX,dip,out,sec=14400),
'46 H1 RSI2<5 in D1 uptrend, 15 indices':lambda:A(IDX,lambda q:(q.rsi<5)&q.up,lambda q:q.rsi>65,sec=3600)}
def stat(T):
    if len(T)<8: return f'n={len(T):5d} '+' '*42
    r=T.ret/T.risk; w=r.groupby(T.t//604800).sum(); return f"n={len(r):5d} WR {(r>0).mean():.2f} {T.ret.mean()*1e4:+6.1f}bp {r.mean():+.3f}R PF {r[r>0].sum()/max(-r[r<0].sum(),1e-9):4.2f} t{w.mean()/w.std()*len(w)**.5:+5.1f}"
if __name__=='__main__':
    fin='--final' in sys.argv; pick=[a for a in sys.argv[1:] if a[0]!='-']
    for n,f in L.items():
        if pick and n[:2] not in pick: continue
        T=f(); T.to_parquet(ROOT/f'data/lead_{n[:2]}.parquet'); y=pd.to_datetime(T.t,unit='s').dt.year
        print(f"{n:46s}| 17-20 {stat(T[y<2021])} | 21-23 {stat(T[(y>=2021)&(y<2024)])} | 24-25 {stat(T[(y>=2024)&(y<2026)])}"+(f" | 26 {stat(T[y==2026])}" if fin else ''),flush=True)
