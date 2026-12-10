#!/usr/bin/env python3
"""turboSETI (FindDoppler) em cada snippet + find_event_pipeline. Params do Adendo 1: max_drift=10, snr=10, min_drift=1e-5.
Uso: run_turbo.py <sinal MLc3|MLc8> <snr> <outdir> [h5 list override...]"""
import sys, os, glob, json, logging
from turbo_seti.find_doppler.find_doppler import FindDoppler
sig, snr, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
files = sys.argv[4:] or sorted(glob.glob(f'snippets/*_{sig}.h5'), key=lambda p: int(p.split('_HIP')[1].split('_')[1].split('_')[0]) if False else p)
os.makedirs(out, exist_ok=True)
dats=[]
for f in files:
    fdp = FindDoppler(f, max_drift=10.0, min_drift=1e-5, snr=snr, out_dir=out, n_coarse_chan=1, log_level_int=logging.WARNING)
    fdp.search()
    dats.append(os.path.join(out, os.path.basename(f).replace('.h5','.dat')))
open(os.path.join(out,'dats.lst'),'w').write('\n'.join(os.path.abspath(d) for d in dats)+'\n')
open(os.path.join(out,'h5s.lst'),'w').write('\n'.join(os.path.abspath(d) for d in files)+'\n')
print('dats',dats)
