"""Visual model: each zone is drawn as a chart picture (candles, volume, zone band) and read by a 2D CNN.
Same split as cnn.py: train closed before 2023-06-25, early stop on 2023H2, test 2024-2025. Sells are drawn upside down.
Usage: vision.py TFS(H1,H4) ob|placebo small|resnet [seeds]"""
import sys,time,numpy as np,pandas as pd,torch,torch.nn as nn
from sklearn.metrics import roc_auc_score
from obgen import resample,ROOT,TF
L=64; H=96; DV='cuda'
def windows(tf,kind):
    D=pd.read_parquet(ROOT/f"data/ds_{tf}{'_placebo' if kind=='placebo' else ''}.parquet").reset_index(drop=True); X=np.zeros((len(D),L,5),np.float32); Z=np.zeros((len(D),2),np.float32)
    for s,g in D.groupby('sym'):
        d=pd.read_parquet(ROOT/f'data/m1/{s}.parquet'); d=d[d.time>=1606780800].reset_index(drop=True); b=resample(d,TF[tf])
        t=b.index.to_numpy(); a=b[['open','high','low','close']].to_numpy(); v=b.vol.to_numpy(float)
        for r in g.itertuples():
            j=np.searchsorted(t,r.t_fill,side='right')-2          # last closed bar before the fill
            w=a[j-L+1:j+1]*r.dir; e,q=r.entry*r.dir,r.sl*r.dir
            if r.dir==-1: w=w[:,[0,2,1,3]]
            lo=min(w[:,2].min(),q); sc=max(w[:,1].max(),e)-lo
            X[r.Index,:,:4]=(w-lo)/sc; X[r.Index,:,4]=v[j-L+1:j+1]/v[j-L+1:j+1].max(); Z[r.Index]=((q-lo)/sc,(e-lo)/sc)
    return D,X,Z
Y_=((torch.arange(H,device=DV)+.5)/H).view(1,H,1)
def draw(x,z):
    """(B,L,5) -> (B,3,H,3L): red = falling candle, green = rising candle, blue = zone band and volume."""
    o,h,l,c,v=[x[:,:,k].unsqueeze(1) for k in range(5)]; px=.5/H
    body=((Y_>=torch.minimum(o,c)-px)&(Y_<=torch.maximum(o,c)+px)).float(); wick=((Y_>=l-px)&(Y_<=h+px)).float(); up=(c>=o).float()
    col=torch.stack([body,torch.maximum(body,wick),torch.zeros_like(body)],-1)        # body, body+wick, gap
    f=lambda m:(col*m.unsqueeze(-1)).flatten(2)
    band=((Y_>=z[:,:1].unsqueeze(1))&(Y_<=z[:,1:].unsqueeze(1))).float().expand(-1,-1,3*L)*.5
    vol=(Y_<=v*.15).float().repeat_interleave(3,2)
    return torch.stack([f(1-up),f(up),torch.maximum(band,vol)],1).flip(2)
def model(arch):
    if arch=='resnet':
        from torchvision.models import resnet18,ResNet18_Weights
        n=resnet18(weights=ResNet18_Weights.IMAGENET1K_V1); n.fc=nn.Sequential(nn.Dropout(.5),nn.Linear(512,3)); return n
    f=lambda a,b,s:[nn.Conv2d(a,b,(5,3),stride=(s,1),padding=(2,1)),nn.BatchNorm2d(b),nn.LeakyReLU(),nn.MaxPool2d(2)]
    return nn.Sequential(*f(3,32,1),*f(32,64,1),*f(64,128,1),*f(128,128,1),nn.AdaptiveAvgPool2d((3,6)),nn.Flatten(),nn.Dropout(.5),nn.Linear(128*18,3))
def main(tfs,kind,arch,seeds):
    P=[windows(t,kind) for t in tfs]; D=pd.concat([p[0] for p in P],ignore_index=True); X=torch.tensor(np.concatenate([p[1] for p in P])).to(DV); Z=torch.tensor(np.concatenate([p[2] for p in P])).to(DV)
    y=D[['r0.5','r1.0','r2.0']].to_numpy(); Y=torch.tensor((y>0).astype(np.float32)).to(DV); ts=lambda s:pd.Timestamp(s).timestamp(); xx=D['x2.0'].to_numpy(); tf_=D.t_fill.to_numpy()
    tr=np.where(xx<ts('2023-06-25'))[0]; va=np.where((tf_>=ts('2023-07-01'))&(xx<ts('2023-12-27')))[0]; te=np.where((tf_>=ts('2024-01-01'))&(tf_<ts('2026-01-01')))[0]
    if '--sample' in sys.argv:
        from torchvision.utils import save_image; save_image(draw(X[te[:6]],Z[te[:6]]),'/tmp/claude-1000/-mnt-data-projects/6bd5c59b-f1eb-58b8-9269-b9aaa2ee5752/scratchpad/sample.png',nrow=3,padding=6,pad_value=1); return
    lf=nn.BCEWithLogitsLoss(); Q=0; eps=[]; t0=time.time()
    for sd in range(seeds):
        torch.manual_seed(sd); net=model(arch).to(DV); opt=torch.optim.AdamW(net.parameters(),2e-4 if arch=='resnet' else 5e-4,weight_decay=.05); best=9
        def pred(i):
            net.eval()
            with torch.no_grad(),torch.autocast(DV): return torch.cat([torch.sigmoid(net(draw(X[k],Z[k])).float()) for k in np.array_split(i,len(i)//1024+1)])
        for ep in range(15):
            net.train(); p=np.random.default_rng(100*sd+ep).permutation(tr)
            for k in np.array_split(p,len(p)//256):
                opt.zero_grad()
                with torch.autocast(DV,dtype=torch.bfloat16): out=net(draw(X[k],Z[k]))
                lf(out.float(),Y[k]).backward(); opt.step()
            ll=nn.functional.binary_cross_entropy(pred(va).clamp(1e-4,1-1e-4),Y[va]).item()
            if ll<best: best=ll; be=ep; bs={a:b.clone() for a,b in net.state_dict().items()}
            elif ep-be>=2: break
        trn=roc_auc_score(Y[tr[:8000],1].cpu(),pred(tr[:8000])[:,1].cpu()); net.load_state_dict(bs); Q=Q+pred(te).cpu().numpy()/seeds; eps.append((be,round(trn,3)))
    D.iloc[te][['sym','tf','t_fill','dir','r0.5','r1.0','r2.0']].assign(p05=Q[:,0],p1=Q[:,1],p2=Q[:,2]).to_parquet(ROOT/f"data/vision_{'_'.join(tfs)}_{kind}_{arch}.parquet")
    for t in tfs:
        k=D.tf.to_numpy()[te]==t
        for i,n in enumerate(('0.5','1.0','2.0')):
            r=y[te][k][:,i]; q=Q[k][:,i]; w=r[np.argsort(-q)[:len(r)//10]]
            print(f"{t} {kind:7s} {arch:6s} TP{n}: n={len(r)} AUC {roc_auc_score(r>0,q):.3f} | all WR {(r>0).mean():.3f} E {r.mean():+.3f} | top10% n={len(w)} WR {(w>0).mean():.3f} E {w.mean():+.3f} t={w.mean()/w.std()*len(w)**.5:+.1f}",flush=True)
    print(f"   train {len(tr)}, (best epoch, last-epoch train AUC) {eps}, {time.time()-t0:.0f}s",flush=True)
a=sys.argv; main(a[1].split(','),a[2],a[3],int(a[4]) if len(a)>4 and a[4].isdigit() else 3)
