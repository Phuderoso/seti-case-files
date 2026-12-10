#!/usr/bin/env python3
import glob, h5py, hdf5plugin, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
F0=1724.970630; T0=57543.10008101852
files=sorted(glob.glob('snippets_neighbors/57543_*.h5')+glob.glob('snippets/57543_*_MLc8.h5'), key=lambda p:h5py.File(p,'r')['data'].attrs['tstart'])
fig,ax=plt.subplots(figsize=(9,14))
on={'HIP47513','HIP62207','HIP66459','HIP68337'}
for p in files:
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    sel=np.where(np.abs(fr-F0)<=1500e-6)[0]; x=d[:,0,sel[0]:sel[-1]+1][:,::-1]; fx=(fr[sel][::-1]-F0)*1e6
    x=x/np.median(x,axis=1,keepdims=True); v=np.log10(x)
    t0=(a['tstart']-T0)*86400; t1=t0+16*a['tsamp']
    ax.imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],t0,t1],vmin=np.percentile(v,1),vmax=np.percentile(v,99.9),cmap='viridis')
    src=a['source_name']; ax.text(1520,(t0+t1)/2,f"{src} {'ON' if src in on else 'OFF'}",fontsize=7,va='center')
tt=np.linspace(-2500,7000,10); ax.plot(0.14*tt,tt,'r--',lw=0.6,label='trilha extrapolada +0,14 Hz/s')
ax.set_xlim(-1500,1500); ax.set_ylim(-2400,7000); ax.set_xlabel(f'Frequência − {F0} MHz (Hz) [crescente →]'); ax.set_ylabel('t − tstart(MLc8 ON1) (s)')
ax.legend(loc='lower right',fontsize=8)
ax.set_title('MLc8 @ 1724,97 MHz — sessão 57543 inteira (4 cadences, 24 scans, ON e OFF)\nmesma portadora com deriva ≈+0,14 Hz/s atravessa várias estrelas ⇒ RFI (controle 2a)',fontsize=9)
fig.text(0.5,0.005,'Faixas brancas = intervalos sem dado entre scans (slew). log10 potência normalizada por integração.',ha='center',fontsize=7)
fig.tight_layout(); fig.savefig('plots/MLc8_session57543_track.png',dpi=110); plt.close(fig)
# 2b
fs=sorted(glob.glob('snippets_reobs59718/59718_*.h5')); LAB=['A1 ON','B OFF','A2 ON','C OFF','A3 ON','D OFF']
fig,ax=plt.subplots(6,1,figsize=(9,11),sharex=True)
for i,p in enumerate(fs):
    d=h5py.File(p,'r')['data']; a=d.attrs; fr=a['fch1']+a['foff']*np.arange(a['nchans'])
    x=d[:,0,:][:,::-1]; fx=(fr[::-1]-F0)*1e3
    x=x/np.median(x,axis=1,keepdims=True); v=np.log10(x)
    ax[i].imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],0,16*a['tsamp']],vmin=np.percentile(v,1),vmax=np.percentile(v,99.9),cmap='viridis')
    ax[i].set_title(f"{LAB[i]}  {a['source_name']}  MJD {a['tstart']:.5f}",fontsize=9,loc='left'); ax[i].set_ylabel('t (s)')
ax[-1].set_xlabel(f'Frequência − {F0} MHz (kHz), janela inteira ~186 kHz [crescente →]')
fig.suptitle('Controle 2b: HIP62207, MJD 59718 (19/05/2022 UTC), AGBT22A_999_27 blc42 — janela de MLc8\nturboSETI snr≥10: 0 hits em 6 arquivos (identidade com a reobservação do paper: provável, não confirmada)',fontsize=9)
fig.tight_layout(rect=[0,0,1,0.95]); fig.savefig('plots/MLc8_HIP62207_59718_cadence.png',dpi=100); plt.close(fig)
print('ok')
