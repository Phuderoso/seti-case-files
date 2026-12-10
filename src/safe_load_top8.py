#!/usr/bin/env python3
"""Unpickler RESTRITO para top_8_data.pkl: so numpy (reconstruct/dtype/ndarray/scalar/_frombuffer) e bytes; astropy vira stub inerte."""
import pickle, numpy as np
import numpy._core.multiarray as ma, numpy._core.numeric as nn
class Dummy:
    def __init__(self,*a,**k): pass
    def __setstate__(self,s): pass
class DAngle(np.ndarray):
    def __setstate__(self,s):
        try: super().__setstate__(s)
        except Exception: pass
class U(pickle.Unpickler):
    def find_class(self,mod,name):
        if mod in('numpy.core.multiarray','numpy._core.multiarray') and name in('_reconstruct','scalar'): return getattr(ma,name)
        if mod=='numpy' and name in('ndarray','dtype'): return getattr(np,name)
        if mod in('numpy.core.numeric','numpy._core.numeric') and name=='_frombuffer': return nn._frombuffer
        if (mod,name)==('builtins','bytes'): return bytes
        if name=='Angle': return DAngle
        return Dummy
def load(p='data/top_8_data.pkl'): return U(open(p,'rb')).load()
if __name__=='__main__':
    d=load()
    for k in ('mlc3','mlc8'):
        v=d[k]; print(k, list(v.keys()))
        dat=np.asarray(v['data']); fr=np.asarray(v['freq']); print(' data',dat.shape, fr.shape, fr[:2],fr[-2:])
        for sc in (0,2,4):
            x=dat[sc,:,0,:]; print('  scan',sc,'pico idx por tempo:',x.argmax(axis=1).tolist())
