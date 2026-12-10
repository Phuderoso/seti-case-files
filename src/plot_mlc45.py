#!/usr/bin/env python3
import glob, h5py, hdf5plugin, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
T0=57517.10172453704; D=0.1156
nm=lambda a: a['source_name'].decode() if isinstance(a['source_name'],bytes) else str(a['source_name'])
LAB=['A1 ON','B OFF','A2 ON','C OFF','A3 ON','D OFF']
def panel(ax,p,F0,win=1400e-6,norm=False):
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    fexp=F0+D*1e-6*(a['tstart']-T0)*86400
    sel=np.where(np.abs(fr-fexp)<=win)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-fexp)*1e6
    v=np.log10(x/np.median(x,axis=1,keepdims=True)) if norm else np.log10(x)
    ax.imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],0,16*a['tsamp']],vmin=np.percentile(v,1),vmax=np.percentile(v,99.8),cmap='viridis'); return a
for sig,F0,dr in (('MLc5',1376.984409,'snippets_mlc5'),('MLc4',1372.984455,'snippets_mlc4')):
    fs=sorted(glob.glob(f'{dr}/*.h5')); fig,ax=plt.subplots(6,1,figsize=(9,11),sharex=True)
    for i,p in enumerate(fs):
        a=panel(ax[i],p,F0); ax[i].set_title(f"{LAB[i]}  {nm(a)}  MJD {a['tstart']:.5f}",fontsize=9,loc='left'); ax[i].set_ylabel('t (s)')
    ax[-1].set_xlabel(f'Frequência − trilha (F0={F0} MHz, +0,1156 Hz/s) (Hz)')
    fig.suptitle(f'{sig}  HIP54677 sessão 57517_08789 — cadence ABACAD (janela 2800 Hz seguindo a trilha)',fontsize=10)
    fig.tight_layout(rect=[0,0,1,0.96]); fig.savefig(f'plots/{sig}_HIP54677_cadence.png',dpi=110); plt.close(fig)
# pente: 5 membros x 6 scans
mem=[('1376,98 (MLc5)',1376.984409,'snippets_mlc5/*_MLc5.h5'),('1375,98 (k=1)',1375.984409,'snippets_comb1MHz/*_k1.h5'),('1374,98 (k=2)',1374.984409,'snippets_comb1MHz/*_k2.h5'),('1373,98 (k=3)',1373.984409,'snippets_comb1MHz/*_k3.h5'),('1372,98 (MLc4)',1372.984455,'snippets_mlc4/*_MLc4.h5')]
fig,ax=plt.subplots(6,5,figsize=(15,11),sharex=True)
for j,(lab,F0,g) in enumerate(mem):
    for i,p in enumerate(sorted(glob.glob(g))):
        a=panel(ax[i,j],p,F0,win=600e-6,norm=True)
        if i==0: ax[i,j].set_title(lab+' MHz',fontsize=9)
        if j==0: ax[i,j].set_ylabel(f"{LAB[i]}\n{nm(a)}",fontsize=8)
for j in range(5): ax[-1,j].set_xlabel('Hz rel. trilha')
fig.suptitle('HIP54677 57517_08789: pente de tons em N MHz − 15,6 kHz, todos com deriva ≈+0,12 Hz/s\nmembro 1374,98 MHz aparece também nos OFF (SNR 1300–2100) ⇒ MLc4 e MLc5 = RFI (Adendo 5b)',fontsize=10)
fig.tight_layout(rect=[0,0,1,0.94]); fig.savefig('plots/MLc45_comb_1MHz.png',dpi=95); plt.close(fig)
# trilha da sessao (MLc5)
files=sorted(glob.glob('snippets_mlc5_neighbors/57517_*.h5')+glob.glob('snippets_mlc5/*.h5'),key=lambda p:h5py.File(p,'r')['data'].attrs['tstart'])
on={'HIP53985','HIP54677','HIP54872','HIP54906'}; F0=1376.984409
fig,ax=plt.subplots(figsize=(9,14))
for p in files:
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    sel=np.where(np.abs(fr-F0)<=1500e-6)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-F0)*1e6
    v=np.log10(x/np.median(x,axis=1,keepdims=True)); t0=(a['tstart']-T0)*86400; t1=t0+16*a['tsamp']
    ax.imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],t0,t1],vmin=np.percentile(v,1),vmax=np.percentile(v,99.9),cmap='viridis')
    s=nm(a); ax.text(1520,(t0+t1)/2,f"{s} {'ON' if s in on else 'OFF'}",fontsize=7,va='center')
tt=np.linspace(-3000,5000,10); ax.plot(D*tt,tt,'r--',lw=0.6,label='trilha extrapolada +0,1156 Hz/s')
ax.set_xlim(-1500,1500); ax.set_ylim(-3000,5000); ax.legend(loc='lower right',fontsize=8)
ax.set_xlabel(f'Frequência − {F0} MHz (Hz)'); ax.set_ylabel('t − tstart(ON1) (s)')
ax.set_title('MLc5 @ 1376,98 MHz — sessão 57517 (4 cadences, 24 scans)\nfora do cadence de HIP54677 só traços sub-limiar (SNR 7–8) na trilha',fontsize=9)
fig.tight_layout(); fig.savefig('plots/MLc5_session57517_track.png',dpi=110); plt.close(fig); print('ok')
