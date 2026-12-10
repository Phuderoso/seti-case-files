"""Exploratorio: achata bandpass (divide pelo perfil mediano temporal suavizado com mediana corrida em freq) e reescala ao nivel mediano. uso: flatten_bandpass.py indir outdir"""
import sys,glob,os,shutil,h5py,hdf5plugin,numpy as np
from scipy.ndimage import median_filter
i,o=sys.argv[1:3]; os.makedirs(o,exist_ok=True)
for f in sorted(glob.glob(i+'/*.h5')):
    g=os.path.join(o,os.path.basename(f)); shutil.copy(os.path.realpath(f),g)
    with h5py.File(g,'r+') as h:
        d=h['data'][:].astype(np.float32); prof=np.median(d[:,0,:],axis=0)
        bp=median_filter(prof,size=1025,mode='nearest'); bp[bp<=0]=np.median(bp)
        d=d/bp[None,None,:]*np.median(prof)
        a=dict(h['data'].attrs); del h['data']; ds=h.create_dataset('data',data=d)
        for k,v in a.items(): ds.attrs[k]=v
    print(g)
