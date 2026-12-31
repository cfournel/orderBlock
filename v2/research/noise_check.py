"""Lead 93 under pressure: by market and year, higher costs, markets it was not written for (98 Europe, 99 US2000), link with the other rules, luck."""
import sys,numpy as np,pandas as pd,intra as I
hh=I.hh; f=lambda T:f"n={len(T):5d} WR {(T.ret>0).mean():.2f} avg {T.ret.mean()*1e4:+5.1f}bp PF {(lambda r:r[r>0].sum()/-r[r<0].sum())(T.ret*T.w):.2f}"
def t(T): w=(T.ret*T.w).groupby(T.t//604800).sum(); return w.mean()/w.std()*len(w)**.5
if sys.argv[1]=='us':
    T={s:I.noise(s) for s in I.U}; A=pd.concat(T.values())
    for s,x in T.items(): print(s,f(x),'t',round(t(x),1),'by year % (1x):',((x.ret*x.lev).groupby(pd.to_datetime(x.t,unit='s').dt.year).sum()*100).round(1).to_dict())
    print('all',f(A),'t',round(t(A),2),'2021-25 t',round(t(A[A.t<I.ts(2026)]),2)); print('Apr-Dec 2026',f(A[A.t>=I.ts('2026-04-01')]))
    for x in(1.5,2,3): B=pd.concat([I.noise(s,xs=x) for s in I.U]); print('spread x',x,f(B),'t',round(t(B),2))
else:
    for s in('GER40','FRA40','EUSTX50','UK100'): x=I.noise(s,hh(10),506); print('98',s,f(x),'t',round(t(x),1),flush=True)
    x=I.noise('US2000'); print('99 US2000',f(x),'t',round(t(x),1))
