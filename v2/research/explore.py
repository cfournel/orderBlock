import pandas as pd,numpy as np,sys
CL={**{s:'IDX' for s in ['NAS100','US500','US30','GER40']},**{s:'METAL' for s in ['XAUUSD','XAGUSD']},'BTCUSD':'BTC'}
SW={'IDX':.0002,'METAL':.0002,'BTC':.0005}
def load(tf,pl):
    D=pd.read_parquet(f"data/ds_{tf}{'_placebo' if pl else ''}.parquet"); D['cl']=D.sym.map(CL).fillna('FX')
    D['y']=pd.to_datetime(D.t_fill,unit='s').dt.year; D=D[D.y<2026].copy(); rk=(D.entry-D.sl).abs()/D.entry
    for x in ['0.5','1.0','2.0']:
        days=D['x'+x]//86400-D.t_fill//86400
        D['r'+x]-=days*np.where(D.dir==1,D.cl.map(SW).fillna(.00003),.00003)/rk
    return D
for tf in ['H1','H4','D1']:
    A,B=load(tf,0),load(tf,1)
    print(tf,'class dir trend |  OB: n WR.5 E.5 E1 E2 (t of E1) | placebo n WR.5 E.5 E1 E2')
    for cl in ['IDX','METAL','FX','BTC']:
        for d in (1,-1):
            for nm,f in (('all',lambda D:D.dir!=0),('with e200',lambda D:(D.ema200>0)&(D.slope200>0)),('against',lambda D:(D.ema200<0)&(D.slope200<0))):
                o=[]
                for D in (A,B):
                    k=D[(D.cl==cl)&(D.dir==d)&f(D)]
                    o.append(f"{len(k):6d} {(k['r0.5']>0).mean():.3f} {k['r0.5'].mean():+.3f} {k['r1.0'].mean():+.3f} {k['r2.0'].mean():+.3f} (t{k['r1.0'].mean()/k['r1.0'].std()*len(k)**.5:+.1f})")
                print(f"  {cl:6s}{d:+d} {nm:10s} | "+" | ".join(o))
