"""Leads 24-29: same model as ml.py, but a trade needs a forecast worth more than M x its own cost (spread, commission, swap).
2026 is hidden unless --final is given."""
import sys,ml,numpy as np,pandas as pd,lightgbm as lgb
from leads import stat,Yr
def walk(sec,k,seeds=3,years=(2022,2023,2024,2025)):
    D=ml.data(sec,k).sort_values('t'); y=Yr(D); f=[c for c in D if c not in('s','t','tx','y','long','short')]; out=[]
    for Y in years:
        tr=D[D.tx<pd.Timestamp(f'{Y}-01-01').timestamp()-86400]; te=D[y==Y].copy(); p=0
        for sd in range(seeds): p=p+lgb.train(dict(objective='l2',learning_rate=.03,num_leaves=15,min_child_samples=300,feature_fraction=.5,bagging_fraction=.6,bagging_freq=1,lambda_l2=50,verbose=-1,num_threads=2,seed=sd),lgb.Dataset(tr[f],tr.y),200).predict(te[f])/seeds
        te['p']=p; te['raw']=te.p*te.atrp*k**.5; out.append(te)
    O=pd.concat(out); g=(O.long-O.short)/2; O['cost']=np.where(O.p>0,g-O.long,g+O.short*-1+0)      # what the side pays
    O['cost']=np.where(O.p>0,(O.long*-1+(O.long-O.short)/2),(-O.short-(O.long-O.short)/2)).clip(0); O['ret']=np.where(O.p>0,O.long,O.short); return O
if __name__=='__main__':
    sec,k=int(sys.argv[1]),int(sys.argv[2]); O=walk(sec,k); O[['s','t','tx','ret','p','raw','cost','cls','hour']].to_parquet(ml.ROOT/f'data/ml2_{sec}_{k}.parquet')
    for M in(1,2,3):
        T=O[O.raw.abs()>M*O.cost]; y=Yr(T); print(f"sec {sec} hold {k} edge>{M}x cost | 22-23 {stat(T[y<2024])} | 24-25 {stat(T[y>=2024])}")
        if M==2:
            for c,g in T.groupby('cls'): print('    class',['FX','METAL','INDEX','BTC'][int(c)],stat(g[Yr(g)<2024]),'|',stat(g[Yr(g)>=2024]))
            print('    by entry hour (bp, n):',{int(h):(round(g.ret.mean()*1e4,1),len(g)) for h,g in T.groupby('hour')})
