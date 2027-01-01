"""Question of 2027-01-01: module C with the demo's lot sizes (those of a 10,000 EUR account) on a 100 EUR account. Trades of the tester 2021-2026, minute by minute, one run per possible start day.
A trade is skipped when the free margin does not cover it (1 % of the exposure, as printed by the EA on the demo). The run ends at a stop-out, or when the next trade cannot be opened with nothing held."""
import sys,numpy as np,pandas as pd
d=pd.read_csv('../results/noise_2021_2026.csv'); d['net']=d.profit+d.swap+d.commission; d['ts']=pd.to_datetime(d.time).astype('datetime64[s]').astype('int64'); d['day']=d.ts//86400
g=d.groupby('day').net.sum(); bal=(10000+g.cumsum()).shift().fillna(10000)
e=d[d.entry==0].set_index('position'); x=d[d.entry!=0].set_index('position'); T=e[['symbol','day','ts','price','volume']].join(x[['ts','price','net']],rsuffix='x').dropna().sort_values('ts')
M={s:pd.read_parquet(f'../data/m1/{s}.parquet',columns=['time','open','close','high','low']).drop_duplicates('time').set_index('time') for s in T.symbol.unique()}; O={}
for k,t in T.groupby('day'):
    L=[]
    for r in t.itertuples():
        f=10000/bal[k]; v=max(round(r.volume*f,2),.01); mv=r.pricex-r.price; m=M[r.symbol].close; i=np.arange(r.ts//60,r.tsx//60); p=m.reindex(i*60).ffill().bfill().to_numpy()
        if abs(mv)<1e-9 or r.net==0: continue
        c=r.net/mv/r.volume   # EUR a point for one lot, signed by the direction
        L.append((r.ts//60-k*1440,r.tsx//60-k*1440,c*v*mv,abs(c)*v*r.price*.01,c*v*(p-r.price),v))
    O[k]=L
D=sorted(O); print('days',len(D),'trades',len(T)); mg=[]
for k in D:
    a=np.zeros(1441)
    for s,u,_,m,_,_ in O[k]: a[s:u]+=m
    mg.append(a.max())
mg=np.array(mg); print('largest margin of each day, EUR: median %.0f, 90 %% %.0f, max %.0f | days above 100 EUR: %.0f %%'%(np.median(mg),np.quantile(mg,.9),mg.max(),(mg>100).mean()*100)); mt=np.array([t[3] for k in D for t in O[k]]); pn=np.array([t[2] for k in D for t in O[k]]); print('one position: margin median %.0f max %.0f | losing trade median %.1f mean %.1f worst %.0f, day worst %.0f'%(np.median(mt),mt.max(),np.median(pn[pn<0]),pn[pn<0].mean(),pn.min(),min(sum(t[2] for t in O[k]) for k in D)))
def day(E,L,so):
    """one day, minute by minute: equity at the end, or None when the account is over"""
    held=[]; ev=sorted({t[0] for t in L}|{t[1] for t in L})
    for n,t in enumerate(ev):
        for h in [h for h in held if h[1]==t]: E+=h[2]; held.remove(h)
        for h in L:
            if h[0]==t:
                fl=sum(q[4][t-q[0]] if t-q[0]<len(q[4]) else q[2] for q in held); free=E+fl-sum(q[3] for q in held)
                if free>=h[3] and h[1]>t: held.append(h)
                elif not held: return None
        if held and n+1<len(ev):
            b=ev[n+1]; P=sum(q[4][t-q[0]:b-q[0]] for q in held); m=sum(q[3] for q in held)
            if len(P) and (E+P.min())<so*m: return None
    return E
lo=[sum(min(0,t[4].min() if len(t[4]) else 0,t[2]) for t in O[k]) for k in D]; tot=[sum(t[2] for t in O[k]) for k in D]
for B in(100,300,500,1000,2000):
    for so in((.2,.5) if B==100 else (.2,)):
        life=[]; fin=[]
        for i in range(len(D)):
            E=B; z=None
            for j in range(i,len(D)):
                if E+lo[j]>2*mg[j]: E+=tot[j]; continue   # far from any limit: the whole day is taken
                E=day(E,O[D[j]],so)
                if E is None: z=D[j]-D[i]; break
            life.append(z); fin.append(E)
        h=lambda n:[z is not None and z<=n for z,k in zip(life,D) if D[-1]-k>=n]; dead=np.array([z for z in life if z is not None])
        print(f'{B} EUR, stop-out {so:.0%}: over within 7 days {np.mean(h(7)):.0%}, 30 days {np.mean(h(30)):.0%}, 91 days {np.mean(h(91)):.0%}, 365 days {np.mean(h(365)):.0%} | median life of the lost ones {np.median(dead) if len(dead) else 0:.0f} days',flush=True)
