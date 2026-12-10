#!/usr/bin/env python3
import glob, h5py, numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, os
HIT={'MLc3':1351.623638,'MLc8':1724.970630}   # freq do hit ON1 do turboSETI (snr10)
LAB=['A1 ON','B OFF','A2 ON','C OFF','A3 ON','D OFF']
os.makedirs('plots',exist_ok=True)
for sig,f0 in HIT.items():
    fs=sorted(glob.glob(f'snippets/*_{sig}.h5'))
    fig,ax=plt.subplots(6,1,figsize=(9,11),sharex=True)
    for i,p in enumerate(fs):
        h=h5py.File(p,'r')['data']; a=h.attrs
        fch1=a['fch1']; foff=a['foff']; n=a['nchans']
        freqs=fch1+foff*np.arange(n)           # MHz, decrescente
        sel=np.where(np.abs(freqs-f0)<=1400e-6)[0]  # +-1.4 kHz = 2800 Hz (como Fig. 5 de Ma+23)
        x=h[:,0,sel[0]:sel[-1]+1][:, ::-1]      # frequencia crescente
        fx=(freqs[sel][::-1]-f0)*1e6            # Hz relativo a f0
        v=np.log10(x); lo,hi=np.percentile(v,1),np.percentile(v,99.8)
        ax[i].imshow(v,aspect='auto',origin='lower',extent=[fx[0],fx[-1],0,16*a['tsamp']],vmin=lo,vmax=hi,cmap='viridis')
        ax[i].set_ylabel('t (s)'); ax[i].set_title(f"{LAB[i]}  {a['source_name']}  MJD {a['tstart']:.5f}",fontsize=9,loc='left')
    ax[-1].set_xlabel(f'Frequência − {f0:.6f} MHz (Hz)   [frequência crescente →]')
    fig.suptitle(f'{sig}  HIP62207 sessão 57543_08647 — cadence ABACAD (log10 potência, 1–99,8 percentil por painel)\nsnippets reduzidos de dados BL Open Data; janela de 2800 Hz como na Fig. 5 de Ma+2023',fontsize=10)
    fig.tight_layout(rect=[0,0,1,0.95]); fig.savefig(f'plots/{sig}_HIP62207_cadence.png',dpi=110); plt.close(fig)
    print('ok',sig)
