import os
import front,math,verify,ctypes as ct,time,json
from pathlib import Path
import numpy as np
from functools import lru_cache
@lru_cache(None)
def library():
    lib=ct.CDLL(str(Path(__file__).with_name('weighted.dll' if os.name=='nt' else 'libweighted.so')))
    lib.dense.argtypes=front.library().pack.argtypes+[ct.c_double,ct.c_int,ct.c_double,ct.c_double]
    return lib
def trial(data,H=1500,modes=4,weight=3,order=1,seconds=5.,steps=700,bias=.45,power=0):
    p,L,W,q,r,v,n,pts,area,U,A=data
    if modes<0:
        A=np.tile(np.arange(8)*math.pi/2,(len(p),1))
        if modes==-8:A[:,4:]+=math.pi/4
    out=np.empty((U,int(q.sum()),4))
    k=library().dense(len(p),L,W,U,H,*(a.ctypes.data for a in (q,n,pts,r,A)),abs(modes),weight,order,out.ctypes.data,seconds,steps,bias,power)
    return out[:k]
