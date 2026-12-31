"""Confirmation of the few leads kept after 2021-2025. 2026 has been looked at before for the dip family, so this is a check, not a clean test."""
import pandas as pd,numpy as np,leads2 as L
from obgen import ROOT
ts=lambda s:pd.Timestamp(s).timestamp(); A={}
for n in('12','07','68','70','72'):
    T=pd.read_parquet(ROOT/f'data/lead_{n}.parquet'); T['risk']=T.get('risk',pd.Series(.005,index=T.index)); A[n]=T
    for a,b in(('2017-01-01','2021-01-01'),('2021-01-01','2024-01-01'),('2024-01-01','2026-01-01'),('2026-01-01','2026-08-01'),('2026-08-01','2027-01-01')): print(n,a[:7],L.stat(T[(T.t>=ts(a))&(T.t<ts(b))]))
    y=pd.to_datetime(T.t,unit='s').dt.year; print('   by year, sum % :',(T.groupby(y).ret.sum()*100).round(1).to_dict()); print('   by market     :',{s:(len(g),round((g.ret>0).mean(),2),round(g.ret.mean()*1e4,1)) for s,g in T.groupby('s')})
T=A['68']; r=(T.ret/T.risk); print('68: avg win R',round(r[r>0].mean(),3),'avg loss R',round(r[r<0].mean(),3),'days held',round(((T.tx-T.t)/86400).mean(),1))
