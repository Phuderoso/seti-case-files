#!/usr/bin/env python3
"""Injecao setigen generica. Uso: inject_generic.py <snippet_glob> <outdir> <seed> <drift_hz_s>
S/N 30 nos 3 ON (posicoes 0,2,4 em ordem de tstart), canal-indice 48000, trajetoria continua; OFFs intactos."""
import sys, shutil, os, glob, numpy as np, setigen as stg, h5py
from astropy import units as u
g,out,seed,DRIFT=sys.argv[1],sys.argv[2],int(sys.argv[3]),float(sys.argv[4])
rng=np.random.default_rng(seed); np.random.seed(seed)
src=sorted(glob.glob(g),key=lambda p:h5py.File(p,'r')['data'].attrs['tstart']); assert len(src)==6
t0=h5py.File(src[0],'r')['data'].attrs['tstart']; os.makedirs(out,exist_ok=True)
for i,p in enumerate(src):
    dst=os.path.join(out,os.path.basename(p)); shutil.copy(p,dst)
    if i%2==0:
        fr=stg.Frame(waterfall=p); ti=h5py.File(p,'r')['data'].attrs['tstart']
        f0=fr.get_frequency(index=48000)+DRIFT*(ti-t0)*86400
        fr.add_signal(stg.constant_path(f_start=f0,drift_rate=DRIFT*u.Hz/u.s),stg.constant_t_profile(level=fr.get_intensity(snr=float(os.environ.get("INJ_SNR",30)))),
                      stg.gaussian_f_profile(width=3*u.Hz),stg.constant_bp_profile(level=1))
        with h5py.File(dst,'r+') as h: h['data'][:]=fr.data[:, ::-1].reshape(16,1,-1).astype('f4')
        print('inject ON',os.path.basename(p),'f0_Hz',f0)
