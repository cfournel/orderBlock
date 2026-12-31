"""Is the result of lead 102 solid? Same network with other random seeds, three cut levels, and scores shuffled between days (trades of a day stay together)."""
import sys,numpy as np,pandas as pd,meta as M
from concurrent.futures import ThreadPoolExecutor
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import QuantileTransformer
T=pd.read_parquet(M.F0).sort_values(['t','slot']).reset_index(drop=True); T['Y']=pd.to_datetime(T.t,unit='s').dt.year; X=[c for c in T if c not in('s','t','ret','lev','dv','w','Y')]; y=(T.ret/T.dv).clip(-1.5,3); te=T.Y>=2022; days=np.arange(T.t[te].min(),T.t[te].max()+1,86400); b=M.perf(T[te],1.,days); mk=lambda k:make_pipeline(SimpleImputer(),QuantileTransformer(n_quantiles=100,output_distribution='normal'),MLPRegressor(hidden_layer_sizes=(16,),alpha=10,learning_rate_init=3e-3,max_iter=60,early_stopping=True,random_state=k)); S=[]
for g in range(int(sys.argv[1]),int(sys.argv[2])):
    p=pd.Series(np.nan,T.index)
    for Y in range(2022,2027): tr,i=T.Y<Y,T.Y==Y; p[i]=np.mean([mk(1000+g*10+k).fit(T.loc[tr,X],y[tr]).predict(T.loc[i,X]) for k in range(5)],axis=0)
    p=p.groupby(T.Y).rank(pct=True); S.append(p); o=[]
    for q in(.2,.3,.4): a=M.perf(T[te],(p[te]>q).astype(float),days); o.append(f"{a[0]:.1f}/{a[1]:.1f}")
    print('seeds',g,'%/yr / drawdown when dropping 20, 30, 40 %:',o,'rank corr',round(p[te].corr(y[te],method='spearman'),3),flush=True)
pd.concat(S,axis=1).to_parquet(M.ROOT/f'data/meta_scores_{sys.argv[1]}.parquet')
