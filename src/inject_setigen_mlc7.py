#!/usr/bin/env python3
"""Checagem de recuperacao por injecao setigen (seed 20261209+2). Injeta sinal sintetico estreito com deriva ENTRADA +0.10 Hz/s,
S/N=30 nos 3 ON (copias) de MLc3, em canal 48000 (~+43 kHz do MLc3); OFFs intactos. Depois roda turboSETI e o evento."""
import sys, shutil, os, glob, numpy as np, setigen as stg, h5py
from astropy import units as u
seed=20261209+5; rng=np.random.default_rng(seed); np.random.seed(seed)
src=sorted(glob.glob('snippets_mlc7/*_MLc7.h5')); t0=h5py.File(src[0],'r')['data'].attrs['tstart']; out='runs/inject_MLc7/h5'; os.makedirs(out,exist_ok=True)
DRIFT=float(sys.argv[1]) if len(sys.argv)>1 else -0.10
for i,p in enumerate(src):
    dst=os.path.join(out,os.path.basename(p)); shutil.copy(p,dst)
    if i%2==0:  # ON
        fr=stg.Frame(waterfall=p)
        ti=h5py.File(p,'r')['data'].attrs['tstart']; f0=fr.get_frequency(index=48000)+DRIFT*(ti-t0)*86400  # trajetoria continua entre scans
        sig=fr.add_signal(stg.constant_path(f_start=f0, drift_rate=DRIFT*u.Hz/u.s),
                          stg.constant_t_profile(level=fr.get_intensity(snr=30)),
                          stg.gaussian_f_profile(width=3*u.Hz),
                          stg.constant_bp_profile(level=1))
        with h5py.File(dst,'r+') as h:
            h['data'][:]=fr.data[:, ::-1].reshape(16,1,65536).astype('f4')  # setigen inverte o eixo p/ ordem crescente; desfazer
        print('inject ON',os.path.basename(p),'f0',f0, 'frame df',fr.df,'fch1',fr.fch1)
