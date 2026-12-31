"""Leads 83-92, fixed in advance: let gains run. Judged on return per year against the maximum drawdown, next to holding US500.
Weights decided on the daily close, traded at the next open, spread on every change, financing on every calendar night (longs and shorts, broker's swap).
Each rule is scaled to 10 % expected volatility with past data only (gross exposure capped at 3x), so drawdowns compare."""
import sys,numpy as np,pandas as pd,leads2 as L
from obgen import ROOT
IX=[s for s in L.IDX if s!='US2000']; MT=['XAUUSD','XAGUSD']; FX=['EURUSD','GBPUSD','AUDUSD','NZDUSD','USDCAD','USDCHF','USDJPY']+L.XX; ALL=IX+MT+FX
q={s:L.D(s).assign(d=lambda x:pd.to_datetime(x.time,unit='s')).set_index('d') for s in ALL}
C=pd.DataFrame({s:q[s].close for s in ALL}).sort_index(); C=C[C.index>='2017-01-01'].ffill(); O=pd.DataFrame({s:q[s].open for s in ALL}).reindex(C.index); O=O.where(O.notna(),C.shift())
R=O.shift(-1)/O-1; NG=pd.Series(C.index,C.index).shift(-1).sub(pd.Series(C.index,C.index)).dt.days.fillna(1)
r=np.log(C).diff(); VOL=(r.ewm(span=60,min_periods=40).std()*252**.5).clip(lower=.03)
SPR=pd.Series({s:L.cost(s)[0]/C[s].iloc[-250:].mean()/2+L.cost(s)[1]/2 for s in ALL})
SWL=pd.Series({s:L.swap(s,1,C[s].iloc[-250:].mean()) for s in ALL}); SWS=pd.Series({s:L.swap(s,-1,C[s].iloc[-250:].mean()) for s in ALL})
FF={2017:1.0,2018:1.8,2019:2.2,2020:.4,2021:.1,2022:1.7,2023:5.0,2024:5.1,2025:4.2,2026:3.7}   # approximate US policy rate, only for the 'past rates' column
def pnl(W,target=.10,hist=False,scale=True):
    """W: weight wanted at each close, in units of notional / equity"""
    W=W.reindex(columns=ALL).fillna(0)
    if scale:
        raw=(W.shift(1)*(np.exp(r)-1)).sum(axis=1); v=raw.ewm(span=60,min_periods=40).std()*252**.5; k=(target/v).clip(upper=20).fillna(0); W=W.mul(k,axis=0); g=W.abs().sum(axis=1); W=W.mul((3/g).clip(upper=1).fillna(1),axis=0)
    H=W.shift(1).fillna(0)                      # held from today's open to the next open
    swl=pd.DataFrame(np.tile(SWL,(len(H),1)),H.index,ALL)
    if hist:
        adj=pd.Series(H.index.year,H.index).map(FF).sub(FF[2026])/100/360
        for s in IX: swl[s]=swl[s]-adj
    fin=(H.clip(lower=0)*swl+H.clip(upper=0).abs()*SWS).sum(axis=1)*NG; cost=(H.diff().abs().fillna(0)*SPR).sum(axis=1)
    return ((H*R).sum(axis=1)+fin-cost).fillna(0),H
iv=1/VOL; mom=lambda n:np.sign(C/C.shift(n)-1); up=(C>C.rolling(200).mean()).astype(float).where(C.rolling(200).mean().notna(),0)
me=pd.Series(C.index.month,C.index); last=me!=me.shift(-1); monthly=lambda W:W.where(last,np.nan).ffill().fillna(0)
def donch(n,x,long_only,S):
    hi,lo,xh,xl=C.rolling(n).max(),C.rolling(n).min(),C.rolling(x).max(),C.rolling(x).min(); P=pd.DataFrame(0.,C.index,C.columns)
    for s in S:
        p=0; c=C[s].to_numpy(); a=[]
        for t in range(len(c)):
            if p>0 and c[t]<=xl[s].iat[t]: p=0
            elif p<0 and c[t]>=xh[s].iat[t]: p=0
            if p==0: p=1 if c[t]>=hi[s].iat[t] else -1 if (c[t]<=lo[s].iat[t] and not long_only) else 0
            a.append(p)
        P[s]=a
    return P
def dual():
    U=IX+['XAUUSD']; m=(C/C.shift(126)-1)[U]; k=m.rank(axis=1,ascending=False); return ((k<=3)&(m>0)).astype(float)
def only(W,S): return W[S]
def dip_run():
    """entry of the EA, exit by a 3 ATR trailing stop on closes instead of the first profit"""
    P=pd.DataFrame(0.,C.index,C.columns)
    for s in ['US500','NAS100','US30']:
        z=q[s].reindex(C.index); sg=((z.ibs<.2)&(z.up==True)).to_numpy(); c=C[s].to_numpy(); a=z.atr.ffill().to_numpy(); p=0;m=0;o=[]
        for t in range(len(c)):
            if p: m=max(m,c[t]); p=0 if c[t]<m-3*a[t] else 1
            if not p and sg[t]: p=1; m=c[t]
            o.append(p)
        P[s]=o
    return P
U3=['US500','NAS100','US30']; mix=lambda:(mom(63)+mom(126)+mom(252))/3
V={'83 US indices above 200-day avg':lambda:only(up*iv,U3),'84 trend 12 months, long and short, 28 markets':lambda:monthly(mom(252)*iv),'85 trend 3+6+12 months, long and short':lambda:monthly(mix()*iv),
'86 trend 3+6+12 months, long only, indices+metals':lambda:monthly((mix().clip(lower=0)*iv)[IX+MT]),'87 breakout 100/50 days, long and short':lambda:donch(100,50,False,ALL)*iv,'88 breakout 50/25 days, long only, indices+metals':lambda:only(donch(50,25,True,IX+MT)*iv,IX+MT),
'89 US500+NAS100 held, constant risk':lambda:only(iv,['US500','NAS100']),'90 US500+NAS100+gold, each above 200-day avg':lambda:only(up*iv,['US500','NAS100','XAUUSD']),'91 best 3 of 6 months, indices+gold':lambda:monthly(dual()*iv),'92 EA dip entry, 3 ATR trailing exit':lambda:only(dip_run()*iv,U3)}
def st(x,a='2018',b='2026'):
    x=x[a:b]; e=(1+x).cumprod(); y=(x.index[-1]-x.index[0]).days/365.25; cg=e.iloc[-1]**(1/y)-1; dd=(1-e/np.maximum(e.cummax(),1)).max(); return cg*100,dd*100,cg/dd,x.mean()/x.std()*252**.5
def hold(s,hist=False,cfd=True):
    W=pd.DataFrame({s:1.},C.index); W.iloc[0]=0; x,_=pnl(W,scale=False,hist=hist); return x if cfd else R[s].fillna(0)
if __name__=='__main__':
    X={'US500 held, price only':hold('US500',cfd=False),'US500 held as CFD':hold('US500')}; XH={'US500 held, price only':X['US500 held, price only'],'US500 held as CFD':hold('US500',True)}; G={}
    for k,f in V.items():
        W=f(); X[k],H=pnl(W); XH[k],_=pnl(W,hist=True); G[k]=(H.abs().sum(axis=1)['2018':].mean(),(H.diff().abs().sum(axis=1)['2018':].sum()/9))
    print(f"{'':50s}|  2018-26: %/yr  maxDD ratio Sharpe | 2018-22 %/yr DD | 2023-26 %/yr DD | past rates %/yr DD | exposure turnover/yr")
    for k,x in X.items():
        a=st(x);b=st(x,'2018','2022');c=st(x,'2023','2026');h=st(XH[k]); g=G.get(k,(1,0)); print(f"{k:50s}| {a[0]:6.1f} {a[1]:6.1f} {a[2]:5.2f} {a[3]:5.2f} | {b[0]:5.1f} {b[1]:5.1f} | {c[0]:5.1f} {c[1]:5.1f} | {h[0]:5.1f} {h[1]:5.1f} | {g[0]:.2f} {g[1]:.0f}")
    pd.DataFrame(X).to_parquet(ROOT/'data/trend_daily.parquet'); pd.DataFrame(XH).to_parquet(ROOT/'data/trend_daily_hist.parquet')
    print(SWL[['US500','GER40','JPN225','XAUUSD','EURUSD']].mul(36000).round(1).to_dict(),'swap long, % a year')
