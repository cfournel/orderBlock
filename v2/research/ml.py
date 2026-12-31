"""Leads 21-23: one pooled model forecasting the next move on every market, own + cross-market features, yearly walk-forward.
No zone, no pattern: at every bar close the model says up/down; trade only the strongest 10 % (threshold from the training set)."""
import sys,numpy as np,pandas as pd,lightgbm as lgb
from obgen import COST,ROOT,resample
from leads import m1,SWAP,stat,Yr,FX
S=['XAUUSD','XAGUSD','US500','NAS100','US30','GER40','BTCUSD']+FX+['EURJPY','GBPJPY','AUDJPY','EURGBP']
def feat(s,sec):
    t,o,h,l,c,sp=m1(s); d=pd.DataFrame(dict(time=t,open=o,high=h,low=l,close=c,tick_volume=pd.read_parquet(ROOT/f'data/m1/{s}.parquet').query('time>=1609459200').tick_volume.to_numpy()))
    b=resample(d,sec); C,H,L,O,V=b.close,b.high,b.low,b.open,b.vol.astype(float); pc=C.shift(); tr=np.maximum(H,pc)-np.minimum(L,pc); a=tr.ewm(alpha=1/20,adjust=False).mean(); lc=np.log(C); r=lc.diff(); v=r.rolling(50).std()
    F=pd.DataFrame(index=b.index)
    for k in(1,2,3,5,10,20,60,120): F[f'r{k}']=lc.diff(k)/(v*k**.5)
    F['ibs']=(C-L)/(H-L).replace(0,np.nan); F['ibs5']=(C-L.rolling(5).min())/(H.rolling(5).max()-L.rolling(5).min()); F['pos50']=(C-L.rolling(50).min())/(H.rolling(50).max()-L.rolling(50).min())
    F['tr']=tr/a; F['volr']=v/r.rolling(200).std(); F['vz']=V/V.rolling(50).mean(); F['ema']=(C-C.ewm(span=200).mean())/a; F['body']=(C-O)/a; F['up']=(H-np.maximum(O,C))/a; F['lo']=(np.minimum(O,C)-L)/a
    e=b.index.to_numpy()+sec; F['hour']=(e//3600)%24; F['dow']=(e//86400+3)%7; F['dom']=pd.to_datetime(e,unit='s').day; F['cls']=0 if s in FX+['EURJPY','GBPJPY','AUDJPY','EURGBP'] else 1 if s[:2]=='XA' else 3 if s=='BTCUSD' else 2
    F['atrp']=a/C; return F,b,a
def data(sec,k):
    X={s:feat(s,sec) for s in S}; z=pd.DataFrame({s:X[s][0].r1 for s in S}).sort_index(); z5=pd.DataFrame({s:X[s][0].r5 for s in S}).sort_index()
    usd=[z[s]*(1 if s.endswith('USD') else -1) for s in FX]; ctx=pd.DataFrame({'x_usd':sum(usd)/7,'x_idx':z[['US500','NAS100','GER40']].mean(axis=1),'x_au':z.XAUUSD,'x_btc':z.BTCUSD,'x_idx5':z5[['US500','NAS100']].mean(axis=1),'x_jpy':z5[['USDJPY','EURJPY','AUDJPY']].mean(axis=1)})
    R=[]
    for s in S:
        F,b,a=X[s]; T,O,_,_,_,sp=m1(s); i0=b.i0.to_numpy(); n=len(b); i=np.arange(n-k-1); p=O[i0[i+1]]; q=O[i0[i+1+k]]; F=F.iloc[:n-k-1].join(ctx)
        F['s']=s; F['t']=T[i0[i+1]]; F['tx']=T[i0[i+1+k]]; F['y']=np.clip((q/p-1)/(a.to_numpy()[i]/p)/k**.5,-3,3); cost=(sp[i0[i+1]]+sp[i0[i+1+k]])/2/p+COST[s][1]/p; ni=F.tx//86400-F.t//86400
        F['long']=q/p-1-cost-ni*SWAP(s,1); F['short']=1-q/p-cost-ni*SWAP(s,-1); R.append(F.iloc[210:])
    return pd.concat(R)
n=0
for nm,sec,k in(('21 ML H1, hold 4 h',3600,4),('22 ML H4, hold 1 day',14400,6),('23 ML D1, hold 3 days',86400,3)):
    if len(sys.argv)>1 and nm[:2] not in sys.argv[1:]: continue
    D=data(sec,k).sort_values('t'); y=Yr(D); f=[c for c in D if c not in('s','t','tx','y','long','short')]; out=[]
    for Y in(2022,2023,2024,2025,2026):
        t0=pd.Timestamp(f'{Y}-01-01').timestamp(); tr=D[D.tx<t0-86400]; te=D[y==Y].copy()
        m=lgb.train(dict(objective='l2',learning_rate=.03,num_leaves=15,min_child_samples=300 if sec<86400 else 100,feature_fraction=.5,bagging_fraction=.6,bagging_freq=1,lambda_l2=50,verbose=-1,num_threads=2,seed=1),lgb.Dataset(tr[f],tr.y),200)
        th=np.quantile(np.abs(m.predict(tr[f])),.9); te['p']=m.predict(te[f]); te['ic']=te.p.corr(te.y,method='spearman'); te=te.assign(sel=te.p.abs()>th); out.append(te)
    O=pd.concat(out); O['ret']=np.where(O.p>0,O.long,O.short); T=O[O.sel]; T[['s','t','tx','ret','p']].to_parquet(ROOT/f'data/lead_{nm[:2]}.parquet'); y=Yr(T)
    print(f"{nm:42s}| 22-23 {stat(T[y<2024])} | 24-25 {stat(T[(y>=2024)&(y<2026)])} | 26 {stat(T[y==2026])} | rank IC by year",{int(k_):round(g.ic.iloc[0],3) for k_,g in O.groupby(Yr(O))},flush=True)
