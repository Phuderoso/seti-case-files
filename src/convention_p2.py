#!/usr/bin/env python3
"""P2: injecoes setigen de sinal conhecido (+0.10 e -0.10 Hz/s) nos snippets de MLc8 (copias), seed 20261209+3,
em duas orientacoes do eixo: (A) original (foff<0) e (B) eixo invertido (canais reordenados, foff>0, fch1=menor freq).
Roda turboSETI (snr10, max_drift 10, n_coarse_chan 1) e registra a deriva reportada."""
import glob, os, shutil, json, logging, numpy as np, h5py, setigen as stg
from astropy import units as u
from turbo_seti.find_doppler.find_doppler import FindDoppler
np.random.seed(20261209+3)
src=sorted(glob.glob('snippets/*_MLc8.h5'))
t0=h5py.File(src[0],'r')['data'].attrs['tstart']
INJ=[(+0.10,12000),(-0.10,54000)]   # (deriva de entrada, canal no frame setigen = ordem crescente)
res=[]
for orient in ('A_desc','B_asc'):
    out=f'runs/convention/{orient}'; os.makedirs(out,exist_ok=True)
    for i,p in enumerate(src):
        dst=os.path.join(out,os.path.basename(p)); shutil.copy(p,dst)
        fr=stg.Frame(waterfall=p)   # setigen ordena crescente
        ti=h5py.File(p,'r')['data'].attrs['tstart']
        if i%2==0:
            for dr,idx in INJ:
                f0=fr.get_frequency(index=idx)+dr*(ti-t0)*86400
                fr.add_signal(stg.constant_path(f_start=f0,drift_rate=dr*u.Hz/u.s),stg.constant_t_profile(level=fr.get_intensity(snr=30)),
                              stg.gaussian_f_profile(width=3*u.Hz),stg.constant_bp_profile(level=1))
        asc=fr.data  # crescente
        with h5py.File(dst,'r+') as h:
            d=h['data']; a=dict(d.attrs); n=a['nchans']; fch1=a['fch1']; foff=a['foff']
            if orient=='A_desc':
                d[:]=asc[:, ::-1].reshape(16,1,n).astype('f4')
            else:
                d[:]=asc.reshape(16,1,n).astype('f4')
                d.attrs['fch1']=fch1+foff*(n-1); d.attrs['foff']=-foff
    for f in sorted(glob.glob(f'{out}/*.h5')):
        FindDoppler(f,max_drift=10.0,min_drift=1e-5,snr=10,out_dir=out,n_coarse_chan=1,log_level_int=logging.WARNING).search()
    for f in sorted(glob.glob(f'{out}/*.dat')):
        for l in open(f):
            if l.startswith('#') or not l.strip(): continue
            c=l.split(); res.append(dict(orient=orient,file=os.path.basename(f),drift=float(c[1]),snr=float(c[2]),freq=float(c[3])))
json.dump(res,open('runs/convention/p2_results.json','w'),indent=1)
for r in res: print(r)
