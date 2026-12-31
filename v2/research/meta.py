"""Leads 100-102, fixed in advance: a model drops the worst trades of module C (lead 93). Everything it reads is known at the entry, signed by the trade's direction.
100 boosted trees, 101 linear, 102 small neural network. Retrained each January on past years only, scored on the year after (2022-2026).
A trade is dropped when its score is in the worst 30 % of the scores the model gives to past days it was not fitted on. Reference: the rule alone, and the same number of trades dropped at random."""
import sys,numpy as np,pandas as pd,leads2 as L,intra as I,warnings; warnings.filterwarnings('ignore')
from obgen import ROOT
U=I.U; hh=I.hh; N=386; F0=ROOT/'data/meta_trades.parquet'
def grid(s):
    m=L.m1(s); m=m[(m.time%86400>=hh(16,30))&(m.time%86400<hh(16,30)+N*60)]; d=m.time//86400; k=((m.time%86400-hh(16,30))//60).astype(int); idx=pd.Index(np.unique(d))
    pv=lambda c:pd.DataFrame({'d':d,'k':k,'v':c}).pivot(index='d',columns='k',values='v').reindex(columns=range(N)).ffill(axis=1)
    v=pd.read_parquet(ROOT/f'data/m1/{s}.parquet',columns=['time','tick_volume']).set_index('time').tick_volume.reindex(m.time).to_numpy(); c,o,h,l,vv=pv(m.close),pv(m.open),pv(m.high),pv(m.low),pd.DataFrame({'d':d,'k':k,'v':v}).pivot(index='d',columns='k',values='v').reindex(columns=range(N)).fillna(0)
    tp=pv((m.high+m.low+m.close)/3).fillna(0); cv=vv.cumsum(axis=1); vw=((tp*vv).cumsum(axis=1)/cv); mv=(c.div(o[0],axis=0)-1).abs()
    C=c[N-1]; dv=C.pct_change().rolling(14).std().shift(1); D=L.D(s); di=np.searchsorted(D.time.to_numpy(),idx.to_numpy()*86400)-1; up=pd.Series(np.where(D.up.to_numpy()[di],1,-1),idx); sp=max(m.spread.median(),1)*L.SP.loc[s,'point']
    return dict(idx=idx,C=c.to_numpy(),O=o.to_numpy(),op=o[0].to_numpy(),pc=C.shift().to_numpy(),vw=vw.to_numpy(),sg=mv.rolling(14).mean().shift(1).to_numpy(),dv=dv.to_numpy(),ok=(m.groupby(d).size().reindex(idx)>N*.78).to_numpy(),vr=(cv/cv.rolling(14).mean().shift(1)).to_numpy(),hi=h.cummax(axis=1).to_numpy(),lo=l.cummin(axis=1).to_numpy(),r1=(C/C.shift()-1).shift().to_numpy(),r5=(C/C.shift(5)-1).shift().to_numpy(),r20=(C/C.shift(20)-1).shift().to_numpy(),v60=(C.pct_change().rolling(14).std()/C.pct_change().rolling(100,min_periods=30).std()).shift().to_numpy(),up=up.to_numpy(),sp=sp)
def build():
    G={s:grid(s) for s in U}; P={s:{int(d):i for i,d in enumerate(G[s]['idx'])} for s in U}; ev=set(__import__('filters').ev//86400); R=[]
    for s in U:
        g=G[s]
        for i in range(15,len(g['idx'])):
            dv,op,pc=g['dv'][i],g['op'][i],g['pc'][i]
            if not g['ok'][i] or not np.isfinite(g['sg'][i,200]) or not np.isfinite(op): continue
            ub=max(op,pc)*(1+g['sg'][i]); lb=min(op,pc)*(1-g['sg'][i]); pos=0; k=0; last=0.; d=int(g['idx'][i]); lev=min(3,.0063/dv)
            def out(f,ex): 
                nonlocal last; ret=pos*(f/e-1)-g['sp']/f; R.append({**ft,'s':s,'t':d*86400,'ret':ret,'lev':lev,'dv':dv}); last=ret/dv
            for t in range(29,N,30):
                x,vw=g['C'][i,t],g['vw'][i,t]; want=pos
                if pos>0 and x<max(ub[t],vw) or pos<0 and x>min(lb[t],vw): want=0
                if want==0: want=1 if x>ub[t] and x>vw else -1 if x<lb[t] and x<vw else 0
                if t>=N-27 and pos==0: want=0
                if want==pos: continue
                f=g['O'][i,min(t+1,N-1)]
                if pos: out(f,t)
                pos=want; e=f
                if pos:
                    k+=1; b=ub[t] if pos>0 else lb[t]; ft=dict(slot=t//30,dir=pos,sym=U.index(s),over=pos*(x/b-1)/dv,vwd=pos*(x/vw-1)/dv,mvo=pos*(x/op-1)/dv,gap=pos*(op/pc-1)/dv,dvl=dv,sgr=g['sg'][i,t]/dv,volr=g['vr'][i,t],rng=(g['hi'][i,t]/g['lo'][i,t]-1)/dv,r30=pos*(x/g['C'][i,max(t-30,0)]-1)/dv,r1=pos*g['r1'][i]/dv,r5=pos*g['r5'][i]/dv,r20=pos*g['r20'][i]/dv,v60=g['v60'][i],up=pos*g['up'][i],k=k,last=last,dow=(d+3)%7,news=int(d in ev))
                    oth=[]
                    for z in U:
                        if z!=s and d in P[z]: j=P[z][d]; oth.append(pos*(G[z]['C'][j,t]/G[z]['op'][j]-1)/G[z]['dv'][j])
                    ft['oth']=np.mean(oth) if oth else np.nan
            if pos: out(g['C'][i,N-1],N)
    T=pd.DataFrame(R); T['w']=T.lev/3*2; T.to_parquet(F0); return T
def models():
    import lightgbm as lgb
    from sklearn.linear_model import RidgeCV
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler,QuantileTransformer
    from sklearn.impute import SimpleImputer
    class Avg:
        def __init__(s,f): s.f=f
        def fit(s,X,y): s.m=[s.f(k).fit(X,y) for k in range(5)]; return s
        def predict(s,X): return np.mean([m.predict(X) for m in s.m],axis=0)
    return {'100 boosted trees':lambda:Avg(lambda k:lgb.LGBMRegressor(n_estimators=120,learning_rate=.03,num_leaves=7,min_child_samples=80,colsample_bytree=.5,subsample=.6,subsample_freq=1,reg_lambda=30,verbose=-1,n_jobs=2,random_state=k)),
            '101 linear':lambda:make_pipeline(SimpleImputer(),QuantileTransformer(n_quantiles=100,output_distribution='normal'),StandardScaler(),RidgeCV(np.logspace(1,5,9))),
            '102 small neural network':lambda:Avg(lambda k:make_pipeline(SimpleImputer(),QuantileTransformer(n_quantiles=100,output_distribution='normal'),MLPRegressor(hidden_layer_sizes=(16,),alpha=10,learning_rate_init=3e-3,max_iter=60,early_stopping=True,random_state=k)))}
def perf(T,w,days):
    x=(T.ret*T.w*w).groupby(T.t).sum().reindex(days).fillna(0); e=(1+x).cumprod(); y=(days[-1]-days[0])/86400/365.25; dd=(1-e/np.maximum(e.cummax(),1)).max(); return (e.iloc[-1]**(1/y)-1)*100,dd*100
if __name__=='__main__':
    T=build() if not F0.exists() else pd.read_parquet(F0); T=T.sort_values(['t','slot']).reset_index(drop=True); T['Y']=pd.to_datetime(T.t,unit='s').dt.year; X=[c for c in T if c not in('s','t','ret','lev','dv','w','Y')]; y=(T.ret/T.dv).clip(-1.5,3)
    if 'plant' in sys.argv: T['fake']=y.rank(pct=True)*.35+np.random.default_rng(1).random(len(T)); X.append('fake')   # control: a weak real signal must be found
    print(len(T),'trades, PF',round((lambda r:r[r>0].sum()/-r[r<0].sum())(T.ret*T.w),3),'| features',len(X)); rng=np.random.default_rng(0); te=T.Y>=2022; days=np.unique(T.t[te]); days=np.arange(days[0],days[-1]+1,86400); base=perf(T[te],1.,days); print('rule alone 2022-26: %.1f %%/yr, drawdown %.1f %%'%base)
    from sklearn.metrics import roc_auc_score
    for n,mk in models().items():
        if len(sys.argv)>1 and n[:3] not in sys.argv[1:]: continue
        p=pd.Series(np.nan,T.index); keep=pd.Series(True,T.index)
        for Y in range(2022,2027):
            tr=T.Y<Y; g=T.t[tr]//86400; cut=np.quantile(np.unique(g),np.linspace(0,1,6)); oof=pd.Series(np.nan,T.index[tr])
            for a,b in zip(cut[:-1],cut[1:]):
                v=(g>=a)&(g<=b); oof[v]=mk().fit(T.loc[tr,X][~v],y[tr][~v]).predict(T.loc[tr,X][v])
            m=mk().fit(T.loc[tr,X],y[tr]); i=T.Y==Y; p[i]=m.predict(T.loc[i,X]); keep[i]=p[i]>np.quantile(oof.dropna(),.3)
        K=keep[te]; r=(T.ret*T.w)[te]; a=perf(T[te],K.astype(float),days); nd=int((~K).sum()); rd=[]
        for _ in range(1000):
            w=np.ones(len(K)); w[rng.choice(len(K),nd,replace=False)]=0; rd.append(perf(T[te],w,days)+(r[w==0].mean(),))
        rd=np.array(rd); dm=r[~K].mean(); by={int(Y):(round((r[(T.Y[te]==Y)]).sum()*100,1),round((r[(T.Y[te]==Y)&K]).sum()*100,1)) for Y in range(2022,2027)}
        dk=pd.DataFrame(dict(t=T.t[te],r=r,k=K)); q=dk.assign(d=dk.r.where(~dk.k,0)).groupby(dk.t//604800).d.sum(); tt=q.mean()/q.std()*len(q)**.5
        print(f"{n:26s} {a[0]:.1f} %/yr, drawdown {a[1]:.1f} % | dropped {nd} of {len(K)}, their mean {dm*1e4:+.2f}bp, kept {r[K].mean()*1e4:+.2f}bp, weekly t of the dropped {tt:+.1f} | AUC win {roc_auc_score(T.ret[te]>0,p[te]):.3f} rank corr {p[te].corr(y[te],method='spearman'):+.3f} | random drop {rd[:,0].mean():.1f} %/yr dd {rd[:,1].mean():.1f}; share of random as good: gain {(rd[:,0]>=a[0]).mean():.2f} ratio {(rd[:,0]/rd[:,1]>=a[0]/a[1]).mean():.2f} | year (all, kept) {by}",flush=True)
        if 'plant' not in sys.argv: T.assign(risk=1/T.w)[te][K].loc[:,['s','t','ret','risk']].to_parquet(ROOT/f'data/lead_{n[:3]}.parquet')
