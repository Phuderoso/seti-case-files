#!/usr/bin/env python3
"""Exploratorio/versionado: portadoras fortes no produto .0002 (2,86 kHz) e teste de intermodulacao f = a*f1 + b*f2 (|a|+|b|<=3)
para 1724,9707 MHz, com linha de base em frequencias-controle. Uso: intermod_0002.py url label"""
import sys, os, hashlib, subprocess, json, numpy as np, h5py, hdf5plugin
url,label=sys.argv[1:3]; os.makedirs('data/raw_tmp',exist_ok=True); os.makedirs('runs/intermod',exist_ok=True)
tmp=f'data/raw_tmp/{label}.0002.h5'
size=int(subprocess.check_output(['curl','-sI',url]).decode().lower().split('content-length:')[1].split()[0])
if not (os.path.exists(tmp) and os.path.getsize(tmp)==size): subprocess.run(['curl','-s','-r',f'0-{size-1}','-o',tmp,url],check=True)
sha=hashlib.sha256(open(tmp,'rb').read()).hexdigest(); nbytes=os.path.getsize(tmp)
with h5py.File(tmp,'r') as h:
    d=h['data']; a=dict(d.attrs); spec=np.mean(d[:,0,:],axis=0).astype('f8')
os.remove(tmp)
fch1,foff=float(a['fch1']),float(a['foff']); n=spec.size; f=fch1+foff*np.arange(n)
# normalizar por mediana movel (por canal grosso de 1024? usar janela de 513 canais)
from scipy.ndimage import median_filter
base=median_filter(spec,size=513); r=spec/base
mad=np.median(np.abs(r-np.median(r)))*1.4826
z=(r-np.median(r))/mad
loc=(z>20)&(z>=np.roll(z,1))&(z>=np.roll(z,-1))
idx=np.argsort(-z*loc)[:300]; idx=idx[loc[idx]]
car=f[idx]; carz=z[idx]
tol=abs(foff)  # 1 canal de .0002
def nmatch(ft):
    c=car[:,None]; c2=car[None,:]; m=0; hits=[]
    for a_ in range(-3,4):
        for b_ in range(-3,4):
            if a_==0 or b_==0 or abs(a_)+abs(b_)>3: continue
            v=a_*c+b_*c2
            w=np.argwhere(np.abs(v-ft)<=tol)
            for i,j in w:
                if i<j or (a_!=b_): hits.append((a_,float(car[i]),b_,float(car[j]))); 
    # harmonicos simples
    for k in (2,3):
        for i in np.where(np.abs(k*car-ft)<=tol)[0]: hits.append((k,float(car[i]),0,0.0))
    return hits
target=float(os.environ.get('TARGET',1724.9707))
ht=nmatch(target)
rng=np.random.default_rng(int(os.environ.get('SEED',20261209+4)))
ctrl=target+rng.uniform(-5,5,500); ctrl=ctrl[np.abs(ctrl-target)>0.05]
cn=np.array([len(nmatch(x)) for x in ctrl])
out=dict(url=url,label=label,bytes=nbytes,sha256=sha,fch1=fch1,foff=foff,nchans=n,n_carriers=int(len(car)),z_min=20,
         carriers=[(float(x),float(y)) for x,y in zip(car,carz)],target=target,target_matches=ht,n_target_matches=len(ht),
         ctrl_mean=float(cn.mean()),ctrl_frac_ge_target=float(np.mean(cn>=len(ht))),ctrl_n=int(len(cn)))
json.dump(out,open(f'runs/intermod/'+os.environ.get('SUB','')+'{label}.json','w'),indent=1)
print(label,nbytes,sha,'carriers',len(car),'matches',len(ht),'ctrl mean',cn.mean(),'frac>=',out['ctrl_frac_ge_target'])
