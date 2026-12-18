import os
import front,math,verify,ctypes as ct,time,json
from pathlib import Path
import numpy as np
from functools import lru_cache
@lru_cache(None)
def library():
    lib=ct.CDLL(str(Path(__file__).with_name('dense.dll' if os.name=='nt' else 'libdense.so')))
    lib.dense.argtypes=front.library().pack.argtypes+[ct.c_double,ct.c_int]
    return lib
def trial(data,H=1500,modes=4,weight=3,order=1,seconds=5.,steps=700):
    p,L,W,q,r,v,n,pts,area,U,A=data
    if modes<0:
        A=np.tile(np.arange(8)*math.pi/2,(len(p),1))
        if modes==-8:A[:,4:]+=math.pi/4
    out=np.empty((U,int(q.sum()),4))
    k=library().dense(len(p),L,W,U,H,*(a.ctypes.data for a in (q,n,pts,r,A)),abs(modes),weight,order,out.ctypes.data,seconds,steps)
    return out[:k]
def path(name):
    return Path('../NestBench-4100/BoundStress-1000/train')/('lt_'+('bien_nhieu_dinh' if name[0]=='b' else 'nhieu_loai')+'_'+name[1:].zfill(3)+'.json')
if __name__=='__main__':
    import sys
    for case in sys.argv[1:]:
        d=json.loads(path(case).read_text());data=front.prepare(d)
        for a in [(1500,-4,.35,1),(3000,-4,.45,1)]:
            t=time.monotonic();z=trial(data,*a);dt=time.monotonic()-t
            c=verify.evaluate(d,front.export(data,z))
            print(case,a,len(z),round(100*c['util'],2),c['errors'][:1],round(dt,3),flush=True)
