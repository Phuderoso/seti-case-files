#!/usr/bin/env python3
"""Mede, nos recortes do proprio Ma (top_8_data.pkl, unpickler restrito), a migracao do pico por integracao nos 3 ON
e converte para deriva em frequencia ABSOLUTA usando foff do header (foff<0 => indice crescente = frequencia decrescente)."""
import sys; sys.path.insert(0,'src')
import numpy as np
from safe_load_top8 import load
PAPER={'mlc1':+1.11,'mlc2':-0.44,'mlc3':-0.05,'mlc4':-0.11,'mlc5':-0.11,'mlc6':-0.18,'mlc7':+0.10,'mlc8':-0.126}
d=load()
def val(x): return float(np.asarray(x).ravel()[0])
print('id\tscan\tdrift_idx(chan/integ)\tdrift_freq_Hz/s\ttsamp\tpaper\tpico_amp_mediana/fundo')
for k in sorted(d):
    v=d[k]; dat=np.asarray(v['data']); h=v['all_header'][0]
    foff=val(h['foff'])*1e6  # Hz
    tsamp=val(h['tsamp'])
    for sc in (0,2,4):
        x=dat[sc,:,0,:].astype(float)   # (16,4096)
        # fundo: mediana por integracao; pico por integracao dentro da janela
        # detrend: normaliza cada integracao pela mediana (remove ganho) e subtrai o espectro mediano no tempo
        xn=x/np.median(x,axis=1,keepdims=True)
        xn=xn-np.median(xn,axis=0,keepdims=True)
        pk=xn.argmax(axis=1).astype(float)
        t=np.arange(len(pk))
        # ajuste robusto: descartar outliers grosseiros (picos espurios)
        A=np.vstack([t,np.ones_like(t)]).T
        m,b=np.linalg.lstsq(A,pk,rcond=None)[0]
        res=pk-(m*t+b); good=np.abs(res)<3
        m2,b2=np.linalg.lstsq(A[good],pk[good],rcond=None)[0]
        print(f"{k}\t{sc}\t{m2:+.4f}\t{m2*foff/tsamp:+.4f}\t{tsamp:.3f}\t{PAPER[k]:+.3f}\t{np.median(x.max(axis=1))/np.median(x):.1f}")
