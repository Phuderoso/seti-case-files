#!/usr/bin/env python3
"""Le SOMENTE metadados (header HDF5) via HTTP range; nao baixa dados. Uso: probe_h5_header.py URL"""
import sys, h5py, hdf5plugin, fsspec
u=sys.argv[1]
fs=fsspec.filesystem('http', block_size=2**20)
with fs.open(u,'rb', cache_type='readahead') as f:
    h=h5py.File(f,'r')
    d=h['data']
    print('shape',d.shape,'dtype',d.dtype,'chunks',d.chunks,'compression',d.compression, d.compression_opts)
    for k,v in d.attrs.items(): print(k,v)
    print('bytes read so far', f.loc if hasattr(f,'loc') else '?')
