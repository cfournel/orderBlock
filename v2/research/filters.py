"""Leads 75-82, fixed in advance: the EA rule with a cap on indices held together (C1, C2: lowest IBS first), without entries around major US releases
(N1: Fed decision, CPI or jobs report on the entry day; N2: that day or the next trading day), and the four combinations.
Day by day over the four indices, same fills and costs as leads2.run. 0.5 % risk per trade."""
import sys,itertools,numpy as np,pandas as pd,leads2 as L
from obgen import ROOT
U=['US500','NAS100','US30','US2000']; Q={}
for s in U:
    q=L.D(s); g=(q.ibs<.2)&q.up; Q[s]=dict({k:q[k].to_numpy() for k in('time','open','high','low','close','atr','ibs')},sig=g.to_numpy(bool),cost=L.cost(s),pos={int(t):i for i,t in enumerate(q.time)})
DAYS=np.array(sorted(set().union(*[Q[s]['pos'] for s in U]))); DAYS=DAYS[DAYS>=1514764800]
E=pd.read_csv(ROOT/'data/events.csv'); E=E[E.code.isin(['fed-interest-rate-decision','nonfarm-payrolls','consumer-price-index-mm'])]; ev=np.unique(pd.to_datetime(E.time,format='%Y.%m.%d %H:%M').astype('datetime64[s]').astype('int64').to_numpy()//86400*86400)
EVI=np.isin(DAYS,ev)
def sim(cap=4,news=0,evi=EVI,rank=None):
    bad=evi.copy() if news else np.zeros(len(DAYS),bool)
    if news==2: bad[:-1]|=evi[1:]
    op={}; R=[]
    for di,d in enumerate(DAYS):
        for s in list(op):
            x=Q[s]; i=x['pos'].get(int(d))
            if i is not None and op[s]['out']: p=op.pop(s); close(R,s,p,x['open'][i],d)
        c=[]
        for s in U:
            if s in op: continue
            i=Q[s]['pos'].get(int(d))
            if i and Q[s]['sig'][i-1] and i<len(Q[s]['time'])-2: c.append((rank(s,i) if rank else Q[s]['ibs'][i-1],s,i))
        for _,s,i in sorted(c):
            if len(op)>=cap or bad[di]: continue
            x=Q[s]; e=x['open'][i]+x['cost'][0]; op[s]=dict(t=d,e=e,sl=e-3*x['atr'][i-1],risk=3*x['atr'][i-1]/e,n=0,out=False,ev=evi[di])
        for s in list(op):
            x=Q[s]; i=x['pos'].get(int(d))
            if i is None: continue
            p=op[s]
            if x['low'][i]<=p['sl']: op.pop(s); close(R,s,p,min(p['sl'],x['open'][i]) if p['n'] else p['sl'],d); continue
            p['n']+=1; p['out']=x['close'][i]>p['e'] or p['n']>=10
    return pd.DataFrame(R,columns=['s','t','tx','ret','risk','ev'])
def close(R,s,p,px,d): R.append((s,p['t'],d,px/p['e']-1-Q[s]['cost'][1]+(d-p['t'])//86400*L.swap(s,1,p['e']),p['risk'],p['ev']))
ts=lambda y:pd.Timestamp(f'{y}').timestamp()
def m(T,a='2018',b='2027'):
    T=T[(T.t>=ts(a+'-01-01'))&(T.t<ts(b+'-01-01'))]; r=(T.ret/T.risk)*.5; day=r.groupby(T.tx).sum(); c=np.r_[0,day.cumsum()]; dd=(np.maximum.accumulate(c)-c).max(); return dict(n=len(T),wr=(r>0).mean()*100,pf=r[r>0].sum()/-r[r<0].sum(),net=r.sum(),avgR=(T.ret/T.risk).mean(),dd=dd,ratio=r.sum()/dd,worst=day.min())
V={'base':(4,0),'75 C1':(1,0),'76 C2':(2,0),'77 N1':(4,1),'78 N2':(4,2),'79 C1+N1':(1,1),'80 C2+N1':(2,1),'81 C1+N2':(1,2),'82 C2+N2':(2,2)}
if __name__=='__main__':
    T={k:sim(*v) for k,v in V.items()}; B=T['base']; ref=pd.read_parquet(ROOT/'data/lead_68.parquet'); print('event days a year',round(EVI.sum()/9,1),'| base vs lead 68: trades',len(B),len(ref[ref.t>=ts('2018-01-01')]))
    for a,b in(('2018','2027'),('2018','2021'),('2021','2026'),('2026','2027')):
        print(a,'to',int(b)-1); print(pd.DataFrame({k:m(x,a,b) for k,x in T.items()}).T.round(3).to_string())
    g=pd.to_datetime(B.t,unit='s').dt.date; z=B.ret/B.risk; n=B.groupby('t').size(); print('entry days by number of indices bought',n.value_counts().sort_index().to_dict(),'| avg R by that number',{k:round(v,3) for k,v in z.groupby(B.t.map(n)).mean().items()}); print('base trades on event days',B.ev.sum(),'avg R',round(z[B.ev].mean(),3),'others',round(z[~B.ev].mean(),3))
    rng=np.random.default_rng(0); W=pd.DataFrame({k:(x.ret/x.risk*.5).groupby(x.tx//604800).sum() for k,x in T.items()}).reindex(range(int(ts('2018')//604800),int(ts('2027')//604800))).fillna(0).to_numpy(); nm=list(T)
    def rt(w): c=np.vstack([np.zeros(w.shape[1]),w.cumsum(0)]); return w.sum(0),w.sum(0)/(np.maximum.accumulate(c)-c).max(0)
    D=[];F=[]
    for _ in range(3000): i=np.concatenate([np.arange(a,a+8)%len(W) for a in rng.integers(0,len(W),len(W)//8)]); a,b=rt(W[i]); D.append(a-a[0]); F.append(b-b[0])
    D=np.array(D);F=np.array(F)
    for j,k in enumerate(nm[1:],1): print(f'{k:9s} net minus base 90 % range [{np.quantile(D[:,j],.05):+.1f}, {np.quantile(D[:,j],.95):+.1f}] points | P(better net/drawdown) {(F[:,j]>0).mean():.2f}')
    for nw,k in((1,'77 N1'),(2,'78 N2')):
        p=[m(sim(4,nw,np.roll(EVI,h))) for h in rng.choice(np.arange(3,len(EVI)-3),150,replace=False)]; me=m(T[k]); print(k,'against 150 calendars shifted at random: share as good or better, avg R',round(np.mean([q['avgR']>=me['avgR'] for q in p]),2),'net/drawdown',round(np.mean([q['ratio']>=me['ratio'] for q in p]),2),'| random average R',round(np.mean([q['avgR'] for q in p]),3))
