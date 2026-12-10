#!/usr/bin/env python3
"""Item P (Adendo 8): portadoras paralelas locais. uso: parallel_carriers.py snr10_dir F_track D_ref out.json [d_por_arquivo_json]
Hits SNR>=10 a <=100 kHz da trilha (exclui +-2 kHz) com |d - d_arquivo| <= 0.15."""
import sys,glob,json,os
d10,F,DREF,out=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),sys.argv[4]
dfile=json.loads(sys.argv[5]) if len(sys.argv)>5 else {}
res=[]
for p in sorted(glob.glob(d10+'/*.dat')):
    n=os.path.basename(p); dref=dfile.get(n[:26],DREF)
    for l in open(p):
        if l.startswith('#') or not l.strip(): continue
        r=l.split(); d,s,f=float(r[1]),float(r[2]),float(r[3]); off=(f-F)*1e3
        if 2<abs(off)<=100 and abs(d-dref)<=0.15: res.append(dict(file=n,f=f,drift=d,snr=s,off_kHz=round(off,3),d_ref=dref))
json.dump(res,open(out,'w'),indent=1); print(len(res),'portadoras paralelas'); [print(x) for x in res]
