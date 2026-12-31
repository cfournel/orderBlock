"""Lead 67: the pooled model of ml.py on 33 markets instead of 18, H4 bars, 1 day hold, real swaps, yearly walk-forward, trade when forecast > 2 x cost. 2026 hidden."""
import numpy as np,pandas as pd,lightgbm as lgb,leads2 as L
from obgen import ROOT
S=L.IDX+L.STK+['XAUUSD','XAGUSD']+L.XX+['EURUSD','GBPUSD','AUDUSD','NZDUSD','USDCAD','USDCHF','USDJPY']; R=[]; K=6
for s in S:
    q=L.D(s,14400).copy(); lc=np.log(q.close); r=lc.diff(); v=r.rolling(50).std(); F=pd.DataFrame({f'r{k}':lc.diff(k)/(v*k**.5) for k in(1,2,3,6,12,30,60,120)}); F['ibs']=q.ibs; F['z']=q.z; F['rsi']=q.rsi; F['up']=q.up.astype(int); F['volr']=v/r.rolling(200).std(); F['hour']=q.time//3600%24; F['dow']=(q.time//86400+3)%7; F['cls']=0 if s in L.IDX else 1 if s in L.STK else 2 if s[:2]=='XA' else 3
    o=q.open; a=o.shift(-1); b=o.shift(-1-K); F['t']=q.time.shift(-1); F['tx']=q.time.shift(-1-K); m=L.m1(s); sp=max(m.spread.median(),1)*L.SP.loc[s,'point']; nt=F.tx//86400-F.t//86400
    F['y']=((b/a-1)/(v*K**.5)).clip(-3,3); F['v']=v*K**.5; F['long']=b/a-1-sp/a-L.cost(s)[1]+nt*L.swap(s,1,a); F['short']=1-b/a-sp/a-L.cost(s)[1]+nt*L.swap(s,-1,a); F['s']=s; R.append(F.iloc[210:-K-2])
X=pd.concat(R).dropna(subset=['y']).sort_values('t'); g=X.groupby('t'); X['mk']=g.r1.transform('mean'); X['mk6']=g.r6.transform('mean'); y=pd.to_datetime(X.t,unit='s').dt.year; f=[c for c in X if c not in('t','tx','y','v','long','short','s')]; out=[]
for Y in(2022,2023,2024,2025):
    tr=X[X.tx<pd.Timestamp(f'{Y}-01-01').timestamp()-86400]; te=X[y==Y].copy()
    te['p']=sum(lgb.train(dict(objective='l2',learning_rate=.03,num_leaves=15,min_child_samples=300,feature_fraction=.5,bagging_fraction=.6,bagging_freq=1,lambda_l2=50,verbose=-1,num_threads=2,seed=k),lgb.Dataset(tr[f],tr.y),200).predict(te[f]) for k in range(3))/3; out.append(te)
O=pd.concat(out); gross=O.p*O.v; cost=np.where(O.p>0,(O.short-O.long)/2+0,(O.long-O.short)/2); mid=(O.long-O.short)/2; cost=np.where(O.p>0,mid-O.long,-mid-O.short); O['ret']=np.where(O.p>0,O.long,O.short); O['risk']=O.v
T=O[gross.abs()>2*np.maximum(cost,0)]; yy=pd.to_datetime(T.t,unit='s').dt.year; T[['s','t','tx','ret','risk','p']].to_parquet(ROOT/'data/lead_67.parquet'); print('67 ML H4 33 markets | 22-23',L.stat(T[yy<2024]),'| 24-25',L.stat(T[yy>=2024]))
for c,h in T.groupby('cls'): print('  class',['index','stock','metal','fx'][c],L.stat(h[h.t<1704067200]),'|',L.stat(h[h.t>=1704067200]))
