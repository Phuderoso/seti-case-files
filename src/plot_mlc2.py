#!/usr/bin/env python3
import glob, h5py, hdf5plugin, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
F0=1347.862006; T0=57752.90949074074
nm=lambda a: a['source_name'].decode() if isinstance(a['source_name'],bytes) else str(a['source_name'])
LAB=['A1 ON','B OFF','A2 ON','C OFF','A3 ON','D OFF']
def win(p,lo,hi,b=1):
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    s=np.where((fr>=lo)&(fr<=hi))[0]; x=d[:,0,s[0]:s[-1]+1][:,::-1].astype('f8'); f=fr[s][::-1]
    n=(x.shape[1]//b)*b; x=x[:,:n].reshape(16,-1,b).max(2); f=f[:n].reshape(-1,b).mean(1)
    return a,f,np.log10(x/np.median(x,axis=1,keepdims=True))
fs=sorted(glob.glob('snippets_mlc2/*.h5')); fig,ax=plt.subplots(6,2,figsize=(13,12),gridspec_kw=dict(width_ratios=[2.2,1]))
for i,p in enumerate(fs):
    a,f,v=win(p,1347.795,1347.875,8); ax[i,0].imshow(v,aspect='auto',origin='lower',extent=[(f[0]-F0)*1e3,(f[-1]-F0)*1e3,0,16*a['tsamp']],vmin=np.percentile(v,5),vmax=np.percentile(v,99.95),cmap='viridis')
    ax[i,0].set_title(f"{LAB[i]}  {nm(a)}  MJD {a['tstart']:.5f}",fontsize=9,loc='left'); ax[i,0].set_ylabel('t (s)')
    for k in (0,-1,-2): ax[i,0].axvline(k*27.65,color='w',ls=':',lw=0.5)
    a,f,v=win(p,F0-1.4e-3,F0+1.4e-3); ax[i,1].imshow(v,aspect='auto',origin='lower',extent=[(f[0]-F0)*1e6,(f[-1]-F0)*1e6,0,16*a['tsamp']],vmin=np.percentile(v,1),vmax=np.percentile(v,99.8),cmap='viridis')
ax[-1,0].set_xlabel(f'f − {F0} MHz (kHz)  [linhas: pente local 0, −27,65, −55,3 kHz]'); ax[-1,1].set_xlabel('f − F0 (Hz), zoom MLc2')
fig.suptitle('MLc2 HIP118212 sessão 57752_78580 — cadence ABACAD\nesq.: 3 trilhas paralelas espaçadas ~27,65 kHz (k=−1 também em OFF1/OFF3, SNR 10,4/11,3); dir.: MLc2 (ON1 só SNR 9,4 < 10)',fontsize=9)
fig.tight_layout(rect=[0,0,1,0.95]); fig.savefig('plots/MLc2_HIP118212_cadence.png',dpi=105); plt.close(fig)
files=sorted(glob.glob('snippets_mlc2_neighbors/57752_*.h5')+fs,key=lambda p:h5py.File(p,'r')['data'].attrs['tstart'])
on={'HIP118212','HIP117795','HIP98906','HIP99427'}
fig,ax=plt.subplots(figsize=(10,14))
for p in files:
    a,f,v=win(p,1347.790,1347.880,8); t0=(a['tstart']-T0)*86400; t1=t0+16*a['tsamp']
    ax.imshow(v,aspect='auto',origin='lower',extent=[(f[0]-F0)*1e3,(f[-1]-F0)*1e3,t0,t1],vmin=np.percentile(v,5),vmax=np.percentile(v,99.95),cmap='viridis')
    s=nm(a); ax.text(19,(t0+t1)/2,f"{s} {'ON' if s in on else 'OFF'}",fontsize=7,va='center',color='k')
import re
for d in glob.glob('runs/MLc2_snr5/*.dat')+glob.glob('runs/mlc2_controls_2a/*/snr5/*.dat'):
    t=float(re.search(r'MJD:\s*([\d.]+)',open(d).read()).group(1)) if re.search(r'MJD:\s*([\d.]+)',open(d).read()) else None
    if t is None: continue
    for l in open(d):
        if l.startswith('#') or not l.strip(): continue
        r=l.split(); dr,sn,fq=float(r[1]),float(r[2]),float(r[3])
        if 1347.79<fq<1347.88 and 0.2<dr<0.9: ax.plot((fq-F0)*1e3,(t-T0)*86400+150,'r+' if sn>=10 else 'm.',ms=9 if sn>=10 else 4)
ax.set_xlim(-72,30); ax.set_ylim((h5py.File(files[0],'r')['data'].attrs['tstart']-T0)*86400,(h5py.File(files[-1],'r')['data'].attrs['tstart']-T0)*86400+300)
ax.set_xlabel(f'f − {F0} MHz (kHz)'); ax.set_ylabel('t − tstart(ON1 MLc2) (s)')
ax.set_title('Sessão 57752 (4 cadences) — janela 1347,79–1347,88 MHz\n+ vermelho: hit SNR≥10, ponto magenta: SNR 5–10 (deriva +0,2..+0,9 Hz/s)',fontsize=9)
fig.tight_layout(); fig.savefig('plots/MLc2_session57752_track.png',dpi=105); plt.close(fig); print('ok')
