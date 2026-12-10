#!/usr/bin/env python3
import glob, json, h5py, hdf5plugin, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
F0=1435.943417; T0=57522.15274305556
nm=lambda a: a['source_name'].decode() if isinstance(a['source_name'],bytes) else str(a['source_name'])
LAB=['A1 ON','B OFF','A2 ON','C OFF','A3 ON','D OFF']
fs=sorted(glob.glob('snippets_mlc6/*.h5')); fig,ax=plt.subplots(6,1,figsize=(9,11),sharex=True)
for i,p in enumerate(fs):
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    sel=np.where(np.abs(fr-F0)<=1400e-6)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-F0)*1e6; v=np.log10(x)
    ax[i].imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],0,16*a['tsamp']],vmin=np.percentile(v,1),vmax=np.percentile(v,99.8),cmap='viridis')
    ax[i].set_title(f"{LAB[i]}  {nm(a)}  MJD {a['tstart']:.5f}",fontsize=9,loc='left'); ax[i].set_ylabel('t (s)')
ax[-1].set_xlabel(f'Frequência − {F0} MHz (Hz) [crescente →]')
fig.suptitle('MLc6  HIP56802 sessão 57522_13197 — cadence ABACAD (janela 2800 Hz)\nturboSETI: 3 ON (SNR 17/64/68, d +0,21/+0,20/+0,16 Hz/s), OFF limpos',fontsize=9)
fig.tight_layout(rect=[0,0,1,0.95]); fig.savefig('plots/MLc6_HIP56802_cadence.png',dpi=110); plt.close(fig)
files=sorted(glob.glob('snippets_mlc6_neighbors/57522_*.h5')+fs,key=lambda p:h5py.File(p,'r')['data'].attrs['tstart'])
on={'GJ473AB','HIP56802','HIP59816','HIP60759'}
fig,ax=plt.subplots(figsize=(9,14))
for p in files:
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    sel=np.where(np.abs(fr-F0-400e-6)<=1500e-6)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-F0)*1e6
    v=np.log10(x/np.median(x,axis=1,keepdims=True)); t0=(a['tstart']-T0)*86400; t1=t0+16*a['tsamp']
    ax.imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],t0,t1],vmin=np.percentile(v,1),vmax=np.percentile(v,99.9),cmap='viridis')
    s=nm(a); ax.text(1920,(t0+t1)/2,f"{s} {'ON' if s in on else 'OFF'}",fontsize=7,va='center')
c=json.load(open('runs/mlc6_continuity.json'))
ax.plot([(h['f']-F0)*1e6 for h in c],[h['t_s'] for h in c],'r+',ms=9,label='hits turboSETI (SNR≥5) encadeados')
tt=np.linspace(-2400,2000,10); ax.plot(0.21*tt,tt,'w:',lw=0.6,label='extrapolação linear d_ref=+0,21 (regra)')
ax.set_xlim(-1100,1900); ax.set_ylim(-2400,6800); ax.legend(loc='lower right',fontsize=8)
ax.set_xlabel(f'Frequência − {F0} MHz (Hz)'); ax.set_ylabel('t − tstart(ON1) (s)')
ax.set_title('MLc6 @ 1435,94 MHz — sessão 57522 (4 cadences)\nmesma portadora continua após o cadence, com deriva decaindo, em ON e OFF de outras estrelas',fontsize=9)
fig.tight_layout(); fig.savefig('plots/MLc6_session57522_track.png',dpi=110); plt.close(fig); print('ok')
