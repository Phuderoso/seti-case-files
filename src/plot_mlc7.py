#!/usr/bin/env python3
import glob, h5py, hdf5plugin, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
F0=1487.476704; T0=57544.59774305556; on={'HIP114886','HIP13402','HIP12493','HIP12530'}
nm=lambda a: a['source_name'].decode() if isinstance(a['source_name'],bytes) else str(a['source_name'])
files=sorted(glob.glob('snippets_mlc7_neighbors/57544_*.h5')+glob.glob('snippets_mlc7/57544_*.h5'), key=lambda p:h5py.File(p,'r')['data'].attrs['tstart'])
fig,ax=plt.subplots(figsize=(9,14))
for p in files:
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    sel=np.where(np.abs(fr-F0)<=1500e-6)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-F0)*1e6
    v=np.log10(x/np.median(x,axis=1,keepdims=True)); t0=(a['tstart']-T0)*86400; t1=t0+16*a['tsamp']
    ax.imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],t0,t1],vmin=np.percentile(v,1),vmax=np.percentile(v,99.9),cmap='viridis')
    s=nm(a); ax.text(1520,(t0+t1)/2,f"{s} {'ON' if s in on else 'OFF'}",fontsize=7,va='center')
tt=np.linspace(-2600,7000,10); ax.plot(-0.10*tt,tt,'r--',lw=0.6,label='trilha extrapolada −0,10 Hz/s (freq. absoluta)')
ax.set_xlim(-1500,1500); ax.set_ylim(-2600,7000); ax.legend(loc='lower left',fontsize=8)
ax.set_xlabel(f'Frequência − {F0} MHz (Hz) [crescente →]'); ax.set_ylabel('t − tstart(MLc7 ON1) (s)')
ax.set_title('MLc7 @ 1487,48 MHz — sessão 57544 (4 cadences, 24 scans)\nmesma portadora aparece em OFF de cadences seguintes ⇒ RFI (controle 2a, Adendo 4)',fontsize=9)
fig.tight_layout(); fig.savefig('plots/MLc7_session57544_track.png',dpi=110); plt.close(fig)
fs=sorted(glob.glob('snippets_mlc7/*.h5')); LAB=['A1 ON','B OFF','A2 ON','C OFF','A3 ON','D OFF']
fig,ax=plt.subplots(6,1,figsize=(9,11),sharex=True)
for i,p in enumerate(fs):
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    sel=np.where(np.abs(fr-F0)<=1400e-6)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-F0)*1e6
    v=np.log10(x); ax[i].imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],0,16*a['tsamp']],vmin=np.percentile(v,1),vmax=np.percentile(v,99.8),cmap='viridis')
    ax[i].set_title(f"{LAB[i]}  {nm(a)}  MJD {a['tstart']:.5f}",fontsize=9,loc='left'); ax[i].set_ylabel('t (s)')
ax[-1].set_xlabel(f'Frequência − {F0} MHz (Hz) [crescente →]')
fig.suptitle('MLc7  HIP13402 sessão 57544_51645 — cadence ABACAD (janela 2800 Hz)\nturboSETI: 3 ON (SNR 141/165/189, d −0,07…−0,12 Hz/s) + OFF3 HIP12038 na trilha (SNR 12)',fontsize=9)
fig.tight_layout(rect=[0,0,1,0.95]); fig.savefig('plots/MLc7_HIP13402_cadence.png',dpi=110); plt.close(fig); print('ok')
