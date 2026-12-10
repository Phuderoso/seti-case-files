#!/usr/bin/env python3
"""Item 7(iii) Adendo 5: portadoras fortes no .0002; testa alvos como a*f1+b*f2 (|a|+|b|<=3) e se DF casa diferenca de 2 portadoras;
linha de base: 500 frequencias-controle (alvos) e 500 DF-controle. Uso: intermod_pair.py url label seed f1 f2 [f...]"""
import sys, os, hashlib, subprocess, json, numpy as np, h5py, hdf5plugin
from scipy.ndimage import median_filter
url,label,seed=sys.argv[1],sys.argv[2],int(sys.argv[3]); targets=[float(x) for x in sys.argv[4:]]
os.makedirs('data/raw_tmp',exist_ok=True); tmp=f'data/raw_tmp/{label}.0002.h5'
size=int(subprocess.check_output(['curl','-sI',url]).decode().lower().split('content-length:')[1].split()[0])
if not (os.path.exists(tmp) and os.path.getsize(tmp)==size): subprocess.run(['curl','-s','-r',f'0-{size-1}','-o',tmp,url],check=True)
sha=hashlib.sha256(open(tmp,'rb').read()).hexdigest(); nbytes=os.path.getsize(tmp)
with h5py.File(tmp,'r') as h: d=h['data']; a=dict(d.attrs); spec=np.mean(d[:,0,:],axis=0).astype('f8')
os.remove(tmp)
fch1,foff=float(a['fch1']),float(a['foff']); f=fch1+foff*np.arange(spec.size)
r=spec/median_filter(spec,size=513); mad=np.median(np.abs(r-np.median(r)))*1.4826; z=(r-np.median(r))/mad
loc=(z>20)&(z>=np.roll(z,1))&(z>=np.roll(z,-1)); idx=np.argsort(-z*loc)[:300]; idx=idx[loc[idx]]; car=f[idx]; tol=abs(foff)
def nmatch(ft):
    h=0
    for A in range(-3,4):
        for B in range(-3,4):
            if A==0 or B==0 or abs(A)+abs(B)>3: continue
            h+=int(np.sum(np.abs(A*car[:,None]+B*car[None,:]-ft)<=tol))
    for k in (2,3): h+=int(np.sum(np.abs(k*car-ft)<=tol))
    return h
def ndiff(df): return int(np.sum(np.abs(np.abs(car[:,None]-car[None,:])-df)<=tol))//2
rng=np.random.default_rng(seed); out=dict(url=url,label=label,bytes=nbytes,sha256=sha,n_carriers=int(len(car)),carriers_top20=[(float(x),float(y)) for x,y in zip(car[:20],z[idx][:20])])
for t in targets:
    c=t+rng.uniform(-5,5,500); c=c[np.abs(c-t)>0.05]; cn=np.array([nmatch(x) for x in c]); n=nmatch(t)
    out[f'target_{t}']=dict(matches=n,ctrl_mean=float(cn.mean()),frac_ctrl_ge=float(np.mean(cn>=n)))
    # carriers near target?
    out[f'target_{t}']['nearest_carrier_kHz']=float(np.min(np.abs(car-t))*1e3)
if len(targets)>=2:
    DF=abs(targets[0]-targets[1]); n=ndiff(DF); cd=np.array([ndiff(x) for x in (rng.uniform(0.5*DF,1.5*DF,500) if DF<1 else rng.uniform(1,10,500))])  # Adendo 8: DF<1 MHz -> controles em [0.5DF,1.5DF]
    out['DF']=dict(DF=DF,matches=n,ctrl_mean=float(cd.mean()),frac_ctrl_ge=float(np.mean(cd>=n)))
json.dump(out,open(f'runs/intermod/{label}.json','w'),indent=1); print(json.dumps({k:v for k,v in out.items() if k not in('carriers_top20',)})[:900])
