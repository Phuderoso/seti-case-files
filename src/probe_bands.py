#!/usr/bin/env python3
"""So metadados HDF5 via HTTP range: banda (fch1, foff, nchans, shape) dos controles."""
import csv, h5py, hdf5plugin, fsspec, re, sys
rows=[]
for fn in sys.argv[1:]:
    rows+= list(csv.DictReader(open(fn),delimiter='\t'))
fs=fsspec.filesystem('http',block_size=2**19)
out=['# arquivo\tband_MHz\tfch1\tfoff_Hz\tnchans\tshape\tchunks\turl']
for r in rows:
    u=r['url']
    if '.0000.h5' not in u and fn.endswith('products.tsv'): pass
    try:
        with fs.open(u,'rb') as f:
            h=h5py.File(f,'r'); d=h['data']; a=d.attrs
            fch1=float(a['fch1']); foff=float(a['foff']); n=int(a['nchans'])
            lo=fch1+foff*n
            out.append('\t'.join([u.split('guppi_')[1], f"{min(fch1,lo):.3f}-{max(fch1,lo):.3f}", str(fch1), f"{foff*1e6:.4f}", str(n), str(d.shape), str(d.chunks), u]))
    except Exception as e:
        out.append(u.split('guppi_')[1]+'\tERRO '+str(e)[:80]+'\t\t\t\t\t\t'+u)
print('\n'.join(o.split('\t')[0]+'  '+o.split('\t')[1]+'  '+o.split('\t')[3]+'  '+o.split('\t')[4]+'  '+o.split('\t')[5] for o in out))
open(sys.argv[-1]+'.bands.tsv','w').write('\n'.join(out)+'\n')
