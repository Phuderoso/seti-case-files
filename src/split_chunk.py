#!/usr/bin/env python3
"""Corta janelas de 65536 canais de snippets de chunk inteiro e apaga o chunk. Uso: split_chunk.py indir outdir label=f_mhz ..."""
import sys,os,glob,h5py,hdf5plugin
SW=int(os.environ.get("SW",65536))
ind,outd=sys.argv[1:3]; specs=[(s.split('=')[0],float(s.split('=')[1])) for s in sys.argv[3:]]; os.makedirs(outd,exist_ok=True)
for p in sorted(glob.glob(f'{ind}/*.h5')):
    with h5py.File(p,'r') as h:
        d=h['data']; a=dict(d.attrs); root=dict(h.attrs); fch1=a['fch1']; foff=a['foff']
        for lab,f in specs:
            i=int(round((f-fch1)/foff)); s=i-SW//2; assert s>=0 and s+SW<=d.shape[2],(lab,s)
            base=os.path.basename(p).rsplit('_chunk',1)[0]
            with h5py.File(f'{outd}/{base}_{lab}.h5','w') as o:
                for k,v in root.items(): o.attrs[k]=v
                od=o.create_dataset('data',data=d[:,:,s:s+SW])
                for k,v in a.items(): od.attrs[k]=v
                od.attrs['fch1']=fch1+s*foff; od.attrs["nchans"]=SW; od.attrs['signal']=lab
    os.remove(p)
os.rmdir(ind); print('split ok')
