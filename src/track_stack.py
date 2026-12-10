#!/usr/bin/env python3
"""EXPLORATORIO (pos-hoc): potencia ao longo da trilha extrapolada em cada arquivo vs. mesma busca em 400 offsets aleatorios.
Busca: centro em fexp +-100 Hz (passos de 1 canal), derivas d_ref +-0.04 (5 valores); estatistica = max da soma normalizada.
Uso: track_stack.py F0 T0 D0 seed out.json files..."""
import sys, json, h5py, hdf5plugin, numpy as np
F0,T0,D0=map(float,sys.argv[1:4]); seed=int(sys.argv[4]); out=sys.argv[5]; files=sys.argv[6:]
rng=np.random.default_rng(seed); res=[]
for p in files:
    d=h5py.File(p,'r')['data']; a=d.attrs; x=d[:,0,:].astype('f8'); nt=x.shape[0]
    x=x/np.median(x,axis=1,keepdims=True)-1; mad=1.4826*np.median(np.abs(x)); x=np.clip(x/mad,-50,50)  # robusto (DC spike)
    fch1,foff,ts,tsamp=a['fch1'],a['foff'],a['tstart'],a['tsamp']; fexp=F0+D0*1e-6*(ts-T0)*86400
    t=(np.arange(nt)+0.5)*tsamp; dHz=abs(foff)*1e6
    def stat(fc):
        c0=(fc-fch1)/foff; best=-1e9
        for dd in D0+np.linspace(-0.04,0.04,5):
            for sh in range(-35,36):
                idx=np.round(c0+sh-(dd*t)/(foff*1e6)).astype(int)  # canal decresce com freq
                if idx.min()<1 or idx.max()>x.shape[1]-2: continue
                s=sum(x[i,idx[i]-1:idx[i]+2].max() for i in range(nt))/np.sqrt(nt)
                best=max(best,s)
        return best
    s0=stat(fexp)
    offs=rng.uniform(-80e-3,80e-3,400); offs=offs[np.abs(offs)>2e-3]
    null=np.array([stat(fexp+o) for o in offs])
    res.append(dict(file=p.split('/')[-1],src=(a['source_name'].decode() if isinstance(a['source_name'],bytes) else str(a['source_name'])),f_exp=fexp,stat=float(s0),null_mean=float(null.mean()),null_std=float(null.std()),p_emp=float((np.sum(null>=s0)+1)/(len(null)+1))))
    print(res[-1]['file'][:32],res[-1]['src'],'stat %.2f null %.2f±%.2f p %.4f'%(s0,null.mean(),null.std(),res[-1]['p_emp']),flush=True)
json.dump(res,open(out,'w'),indent=1)
