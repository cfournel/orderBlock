"""Does a network reading raw candles separate good order blocks from bad ones? Train < 2024, early-stop on 2023H2, test 2024-2025."""
import sys,numpy as np,pandas as pd,torch,torch.nn as nn
from sklearn.metrics import roc_auc_score
from obgen import resample,ROOT,TF,SYMS,FEATS
L=96; torch.manual_seed(0)
def windows(tf):
    D=pd.read_parquet(ROOT/f'data/ds_{tf}.parquet'); X=np.zeros((len(D),6,L),np.float32); D=D.reset_index(drop=True)
    for s,g in D.groupby('sym'):
        d=pd.read_parquet(ROOT/f'data/m1/{s}.parquet'); d=d[d.time>=1606780800].reset_index(drop=True); b=resample(d,TF[tf])
        end=b.index.to_numpy(); a=b[['open','high','low','close']].to_numpy(); v=np.log1p(b.vol.to_numpy())
        for r in g.itertuples():
            # last bar whose close is known: strictly before the bar containing the fill
            j=np.searchsorted(end,r.t_fill,side='right')-2; w=a[j-L+1:j+1]
            sc=(w[:,1]-w[:,2]).mean(); x=(w-r.entry)/sc*r.dir
            if r.dir==-1: x=x[:,[0,2,1,3]]
            vv=v[j-L+1:j+1]; X[r.Index,:4]=x.T; X[r.Index,4]=(vv-vv.mean())/(vv.std()+1e-6); X[r.Index,5]=abs(r.entry-r.sl)/sc
    return D,np.clip(X,-30,30)/5
class Net(nn.Module):
    def __init__(s,k):
        super().__init__(); c=48
        s.f=nn.Sequential(nn.Conv1d(6,c,5,padding=2),nn.BatchNorm1d(c),nn.GELU(),nn.Conv1d(c,c,5,stride=2,padding=2),nn.BatchNorm1d(c),nn.GELU(),nn.Dropout(.2),
            nn.Conv1d(c,c,5,stride=2,padding=2),nn.BatchNorm1d(c),nn.GELU(),nn.Conv1d(c,c,3,stride=2,padding=1),nn.GELU())
        s.h=nn.Sequential(nn.Linear(c*2+k,64),nn.GELU(),nn.Dropout(.4),nn.Linear(64,3))
    def forward(s,x,t): z=s.f(x); return s.h(torch.cat([z.mean(2),z[:,:,-1],t],1))
parts=[windows(tf) for tf in sys.argv[1].split(',')]
D=pd.concat([p[0] for p in parts],ignore_index=True); X=torch.tensor(np.concatenate([p[1] for p in parts])); T=D[FEATS].to_numpy(np.float32)
y=D[['r0.5','r1.0','r2.0']].to_numpy(); Y=torch.tensor((y>0).astype(np.float32)); ts=lambda s:pd.Timestamp(s).timestamp(); xx=D['x2.0'].to_numpy(); tf_=D.t_fill.to_numpy()
tr=np.where(xx<ts('2023-06-25'))[0]; va=np.where((tf_>=ts('2023-07-01'))&(xx<ts('2023-12-27')))[0]; te=np.where((tf_>=ts('2024-01-01'))&(tf_<ts('2026-01-01')))[0]
m,sd=T[tr].mean(0),T[tr].std(0)+1e-6; T=torch.tensor(np.clip((T-m)/sd,-5,5)); dv='cuda' if torch.cuda.is_available() else 'cpu'
net=Net(T.shape[1]).to(dv); opt=torch.optim.AdamW(net.parameters(),1e-3,weight_decay=.05); lf=nn.BCEWithLogitsLoss()
def pred(i):
    net.eval()
    with torch.no_grad(): return torch.cat([torch.sigmoid(net(X[k].to(dv),T[k].to(dv))) for k in np.array_split(i,max(1,len(i)//4096))]).cpu().numpy()
best=9;bs=None
for ep in range(12):
    net.train(); p=np.random.default_rng(ep).permutation(tr)
    for k in np.array_split(p,len(p)//256): opt.zero_grad(); lf(net(X[k].to(dv),T[k].to(dv)),Y[k].to(dv)).backward(); opt.step()
    q=np.clip(pred(va),1e-4,1-1e-4); yy=Y[va].numpy(); ll=-(yy*np.log(q)+(1-yy)*np.log(1-q)).mean()
    if ll<best: best=ll;bs={k:v.clone() for k,v in net.state_dict().items()};be=ep
net.load_state_dict(bs); q=pred(te)
for tfn in sys.argv[1].split(','):
    k=(D.tf.to_numpy()[te]==tfn)
    for i,n in enumerate(('0.5','1.0','2.0')):
        r=y[te][k][:,i]; qq=q[k][:,i]; o=np.argsort(-qq); t=r[o[:len(o)//10]]
        print(f"{tfn} CNN TP{n} (best ep {be}, train {len(tr)}): test n={k.sum()} AUC {roc_auc_score(r>0,qq):.3f} all E {r.mean():+.3f} | top10% n={len(t)} WR {(t>0).mean():.3f} E {t.mean():+.3f}R")
