"""One-shot 2026 holdout for the frozen daily rule: IBS<0.2, close>SMA200, exit IBS>0.8 or 10 days, stop 3 ATR."""
import pandas as pd
from ibs import run,show,IDX
for nm,k in(('frozen, stop 3 ATR',dict(stop=3)),('no stop',{})):
    A=pd.concat([run(s,86400,y1=2027,**k) for s in IDX]); H=A[A.t>=pd.Timestamp('2026-01-01').timestamp()]; show('2026 '+nm,H)
    if k: print(H.assign(t=pd.to_datetime(H.t,unit='s')).groupby('s').agg(n=('ret','size'),wr=('ret',lambda r:(r>0).mean()),sum=('ret','sum'),first=('t','min'),last=('t','max')).to_string())
