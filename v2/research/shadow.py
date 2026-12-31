"""Side log for the demo: what the network of lead 102 would have dropped among module C's trades. It only reads files. It never talks to the terminal, and the EA never reads anything from here.
freeze : train once on every trade to 2026-12-30, fix the threshold (worst 20 % of the scores of past days left out of the fit), write demo/shadow_model.joblib and demo/shadow_choice.json. Refuses to run twice.
log    : for each finished day since 2026-12-31, rebuild the rule's trades from the demo's own bars, score them, pair them with the real deals of the journal, append to data/shadow_log.csv. A written day is never changed.
check  : the same rebuild on the training period must give back the training table."""
import sys,json,hashlib,shutil,tempfile,os,numpy as np,pandas as pd,joblib,meta as M,leads2 as L
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import QuantileTransformer
R=M.ROOT; MODEL,CHOICE=R/'demo/shadow_model.joblib',R/'demo/shadow_choice.json'; LOG=R/'data/shadow_log.csv'; W=R/'data/shadow'; START=1798675200; SHARE=.2; MAGIC=26123103   # START = 2026-12-31 00:00
DEMO=Path('/mnt/data/.mt5demo/drive_c/MT5Demo'); HIST=DEMO/'bases/FusionMarkets-Demo/history'
SEEDS=[1000+g*10+k for g in range(12) for k in range(5)]; sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def fit(X,y):
    pre=make_pipeline(SimpleImputer(),QuantileTransformer(n_quantiles=100,output_distribution='normal',random_state=0)).fit(X); Z=pre.transform(X)
    with ThreadPoolExecutor(2) as ex: return pre,list(ex.map(lambda k:MLPRegressor(hidden_layer_sizes=(16,),alpha=10,learning_rate_init=3e-3,max_iter=60,early_stopping=True,random_state=k).fit(Z,y),SEEDS))
def score(m,X): Z=m[0].transform(X); return np.mean([n.predict(Z) for n in m[1]],axis=0)
def freeze():
    if CHOICE.exists(): raise SystemExit('already frozen')
    T=pd.read_parquet(M.F0).sort_values(['t','slot']).reset_index(drop=True); X=[c for c in T if c not in('s','t','ret','lev','dv','w')]; y=(T.ret/T.dv).clip(-1.5,3); g=T.t//86400; cut=np.quantile(np.unique(g),np.linspace(0,1,6)); oof=pd.Series(np.nan,T.index)
    for a,b in zip(cut[:-1],cut[1:]): v=(g>=a)&(g<=b); oof[v]=score(fit(T.loc[~v,X],y[~v]),T.loc[v,X])
    m=fit(T[X],y); joblib.dump(dict(model=m,features=X),MODEL,compress=3)
    c=dict(frozen_at=pd.Timestamp.now('UTC').isoformat(timespec='seconds'),share_dropped=SHARE,threshold=float(oof.quantile(SHARE)),networks=len(SEEDS),trained_on=len(T),trained_to=str(pd.to_datetime(T.t.max(),unit='s').date()),first_logged_day='2026-12-31',features=X,model_sha256=sha(MODEL))
    CHOICE.write_text(json.dumps(c,indent=1)+'\n'); print(json.dumps(c,indent=1)); print('share of training trades under the threshold, final model:',round(float((score(m,T[X])<=c['threshold']).mean()),3))
def rebuild(demo):
    """Training bars, then the demo's own bars after them."""
    (W/'data/m1').mkdir(parents=True,exist_ok=True); shutil.copy(R/'data/specs.csv',W/'data'); end=None
    for s in M.U:
        d=pd.read_parquet(R/f'data/m1/{s}.parquet'); q=pd.read_parquet(R/f'data/m1/{s}_D1.parquet')
        if demo:
            import hcc
            with tempfile.TemporaryDirectory() as t:
                (Path(t)/s).mkdir(); [shutil.copy(p,Path(t)/s) for p in sorted((HIST/s).glob('*.hcc'))[-2:]]; hcc.HIST=Path(t); n=hcc.load_symbol(s)[0]
            n=n[n.time>=START]
            if len(n):
                d=pd.concat([d[d.time<START],n],ignore_index=True); k=n.time//86400*86400; a=n.groupby(k).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last')).rename_axis('time').reset_index(); q=pd.concat([q[q.time<START],a],ignore_index=True)
            e=int(d.time.max()); end=e if end is None else min(end,e)
        d.to_parquet(W/f'data/m1/{s}.parquet'); q.to_parquet(W/f'data/m1/{s}_D1.parquet')
    import filters   # reads its own data first, then the caches are emptied
    for f in(L.m1,L.D,L.cost): f.cache_clear()
    M.ROOT=L.ROOT=W; M.F0=W/'trades.parquet'; return M.build(),end
def deals():
    p=DEMO/'MQL5/Files/ob2_journal.csv'; J=pd.read_csv(p); J=J[J.type.isin([0,1])].copy(); J['ts']=pd.to_datetime(J.time,format='%Y.%m.%d %H:%M:%S').astype('datetime64[s]').astype('int64'); J['net']=J.profit+J.swap+J.commission
    o=J[(J.entry==0)&(J.magic==MAGIC)]; c=J.groupby('position'); return o.assign(net=o.position.map(c.net.sum()),closed=o.position.map(c.entry.max())>0)
def log():
    c=json.loads(CHOICE.read_text()); assert sha(MODEL)==c['model_sha256'],'the model file has changed'; b=joblib.load(MODEL); T,end=rebuild(True); print('demo bars to',pd.to_datetime(end,unit='s'))
    old=pd.read_csv(LOG) if LOG.exists() else pd.DataFrame(columns=['day']); done=set(old.day); T=T[T.t>=START]; J=deals(); o=[]
    last=end//86400-(end%86400<M.hh(22,56)); days=[d for d in range(START//86400,last+1) if (d+3)%7<5 and str(pd.to_datetime(d*86400,unit='s').date()) not in done]
    for d in days:
        x=T[T.t==d*86400].copy(); name=str(pd.to_datetime(d*86400,unit='s').date()); j=J[J.ts//86400==d]; used=set()
        if len(x): x['score']=score(b['model'],x[c['features']])
        for r in x.itertuples():
            at=d*86400+M.hh(16,30)+30*60*(r.slot+1); z=j[(j.symbol==r.s)&(j.ts>=at-60)&(j.ts<at+360)&((j.type==0)==(r.dir>0))&~j.position.isin(used)]; z=z.iloc[0] if len(z) else None
            if z is not None: used.add(z.position)
            o.append((name,r.s,'buy' if r.dir>0 else 'sell',str(pd.to_datetime(at,unit='s').time()),round(r.score,5),int(r.score<=c['threshold']),round(r.ret*1e4,2),'' if z is None else z.position,'' if z is None or not z.closed else round(z.net,2)))
        for z in j[~j.position.isin(used)].itertuples(): o.append((name,z.symbol,'buy' if z.type==0 else 'sell',str(pd.to_datetime(z.ts,unit='s').time()),'','','',z.position,round(z.net,2) if z.closed else ''))   # real trade the rebuild does not have: kept, without a score
        if not len(x) and not len(j): o.append((name,'none','','','','','','',''))
    new=pd.DataFrame(o,columns=['day','symbol','side','server_time','score','would_drop','rebuilt_bp','position','real_eur'])
    if len(new): new.to_csv(LOG,mode='a',header=not LOG.exists(),index=False)
    print('days added',len(days)); print(new.to_string() if len(new) else 'nothing new')
def check():
    A=pd.read_parquet(M.F0); B,_=rebuild(False); k=[c for c in A if c!='s']; print('same table:',len(A)==len(B) and bool((A.s==B.s).all()) and bool(np.allclose(A[k],B[k],equal_nan=True)),len(A),len(B))
if __name__=='__main__': {'freeze':freeze,'log':log,'check':check}[sys.argv[1]]()
