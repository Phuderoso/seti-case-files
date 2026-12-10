#!/usr/bin/env python3
"""Controles 2a/2b de MLc8. Uso: controls_mlc8.py <snippet_dir> <prefix_cadence> <outdir> <modo: 2a|2b>
Roda turboSETI (Adendo 1/1b: snr 10, max_drift 10, min_drift 1e-5, n_coarse_chan 1) e tambem snr 5 (so p/ limite superior),
find_event filtros 1-3, e aplica a regra pre-registrada."""
import sys, os, glob, json, logging, h5py, subprocess
import pandas as pd
from turbo_seti.find_doppler.find_doppler import FindDoppler
sd, pre, out, mode = sys.argv[1:5]; SKIP=len(sys.argv)>5 and sys.argv[5]=='reeval'
F0=float(os.environ.get('F0',1724.970630)); T0=float(os.environ.get('T0',57543.10008101852)); D0=float(os.environ.get('D0',0.14))
files=sorted(glob.glob(f'{sd}/{pre}*.h5'), key=lambda p: h5py.File(p,'r')['data'].attrs['tstart'])
assert len(files) in (5,6), files
ON_SRC=h5py.File(files[0],'r')['data'].attrs['source_name']
res_meta=dict(F0=F0,T0=T0,D0=D0)
res={'files':[],'mode':mode,'F0':F0,'T0':T0,'D0':D0}
for snr in (10,5):
    od=f'{out}/snr{snr}'; os.makedirs(od,exist_ok=True); dats=[]
    for f in files:
        if not SKIP: FindDoppler(f,max_drift=10.0,min_drift=1e-5,snr=snr,out_dir=od,n_coarse_chan=1,log_level_int=logging.WARNING).search()
        dats.append(os.path.abspath(os.path.join(od,os.path.basename(f).replace('.h5','.dat'))))
    open(f'{od}/dats.lst','w').write('\n'.join(dats)+'\n'); open(f'{od}/h5s.lst','w').write('\n'.join(os.path.abspath(x) for x in files)+'\n')
    for i,(f,d) in enumerate(zip(files,dats)):
        ts=h5py.File(f,'r')['data'].attrs['tstart']
        fexp=F0+D0*1e-6*(ts-T0)*86400
        rows=[l.split() for l in open(d) if l.strip() and not l.startswith('#')]
        hits=[dict(drift=float(r[1]),snr=float(r[2]),f=float(r[3])) for r in rows]
        comp=[h for h in hits if abs(h['f']-fexp)*1e6<=2000 and abs(h['drift']-D0)<=0.05]
        comp_win_drift=[h for h in hits if abs(h['drift']-D0)<=0.05]
        res['files'].append(dict(snr_thr=snr,pos=i,onoff='ON' if h5py.File(f,'r')['data'].attrs['source_name']==ON_SRC else 'OFF',file=os.path.basename(f),tstart=float(ts),f_expected=fexp,
             n_hits=len(hits),max_snr=max([h['snr'] for h in hits],default=None),compat_2kHz=comp,compat_drift_anywhere=comp_win_drift,
             near_2kHz_any_drift=[h for h in hits if abs(h['f']-fexp)*1e6<=2000]))
    if snr==10:
        for thr in ((1,2,3) if not SKIP else ()):
            subprocess.run([sys.executable,'src/run_events.py',od,str(thr)],check=False,capture_output=True) if len(files)==6 else None
        res['events']={thr:(len(pd.read_csv(f'{od}/events_thr{thr}.csv')) if os.path.exists(f'{od}/events_thr{thr}.csv') else 0) for thr in (1,2,3)}
s10=[x for x in res['files'] if x['snr_thr']==10]
print(pre,'hits/file snr10',[x['n_hits'] for x in s10],'compat2kHz',[len(x['compat_2kHz']) for x in s10],'drift-compat anywhere',[len(x['compat_drift_anywhere']) for x in s10],'events',res['events'])
s5=[x for x in res['files'] if x['snr_thr']==5]
print(' snr10 hits', [[(round(h['f'],6),h['drift'],round(h['snr'],1)) for h in x['near_2kHz_any_drift']] for x in s10])
print(' snr5 near2kHz', [[(round(h['f'],6),h['drift'],round(h['snr'],1)) for h in x['near_2kHz_any_drift']] for x in s5])
json.dump(res,open(f'{out}/controls.json','w'),indent=1)
