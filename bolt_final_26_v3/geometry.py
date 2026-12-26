"""Fast WP26 pair screening, P1/P2 reuse and continuous x compaction."""
import ctypes as ct
from functools import lru_cache
from pathlib import Path
import os
import subprocess
import numpy as np

ROOT=Path(__file__).resolve().parent
LIB=ROOT/('strip.dll' if os.name=='nt' else 'libstrip.so')

def build():
    flags=['-static'] if os.name=='nt' else ['-fPIC']
    subprocess.run(['g++','-O3','-march=native','-mtune=native','-ffast-math','-funroll-loops',
                    '-std=c++17','-shared',*flags,'strip.cpp','-o',LIB.name],
                   cwd=ROOT,check=True)

@lru_cache(None)
def lib():
    if not LIB.exists():
        build()
    h=ct.CDLL(str(LIB))
    I,D,V=ct.c_int,ct.c_double,ct.c_void_p
    h.nest.argtypes=[I,D,I,I,I,V,V,V,V,V,V,V]
    h.nest.restype=D
    h.tighten.argtypes=[I,V,V,V]
    h.tighten.restype=None
    h.tighten_2d.argtypes=[I,D,V,V,V,V]
    h.tighten_2d.restype=None
    return h

def arrays(verts):
    return np.array([len(a) for a in verts],np.int32),np.ascontiguousarray(np.concatenate(verts),dtype=np.float64)

class Screen:
    def __init__(self,data,ratio,mode):
        self.W=data['W']
        self.mode=('fixed','set','free').index(mode)
        self.keys=[]
        self.verts=[]
        sid=0
        for s,n in zip((s for s,d in data['order'].items() if d),ratio):
            for _ in range(n):
                for p in data['pieces']:
                    if p['size']!=s:continue
                    for _ in range(p['quantity']):
                        self.keys.append((sid+1,s,p['id']))
                        self.verts.append(np.asarray(p['vertices'],float))
                sid+=1
        self.nv,self.points=arrays(self.verts)
        self.sid=np.array([k[0]-1 for k in self.keys],np.int32)
    def trial(self,seed,bands=144):
        pose=np.empty((len(self.keys),3),float)
        length=lib().nest(len(self.keys),self.W,bands,self.mode,seed%2147483647,
                          *(a.ctypes.data for a in (self.nv,self.points,self.sid,pose)),None,None,None)
        if length<=0:return float('inf'),None
        return length,pose
    def emit(self,pose):
        return [dict(set_id=sid,size=s,piece_id=pid,vertices=(v*sg+[x,y]).round(9).tolist())
                for (sid,s,pid),v,(sg,x,y) in zip(self.keys,self.verts,pose)]

def compact(layout):
    nv,xy=arrays([p['vertices'] for p in layout])
    dx=np.zeros(len(nv))
    lib().tighten(len(nv),nv.ctypes.data,xy.ctypes.data,dx.ctypes.data)
    xy[:,0]+=np.repeat(dx,nv)
    xy[:,0]-=xy[:,0].min()
    return [dict(p,vertices=v.round(9).tolist()) for p,v in zip(layout,np.split(xy,np.cumsum(nv)[:-1]))]

def compact_2d(layout,W):
    if not layout:return []
    nv,xy=arrays([p['vertices'] for p in layout])
    dx=np.zeros(len(nv),dtype=np.float64)
    dy=np.zeros(len(nv),dtype=np.float64)
    lib().tighten_2d(len(nv),float(W),nv.ctypes.data,xy.ctypes.data,dx.ctypes.data,dy.ctypes.data)
    xy[:,0]+=np.repeat(dx,nv)
    xy[:,1]+=np.repeat(dy,nv)
    xy[:,0]-=xy[:,0].min()
    return [dict(p,vertices=v.round(9).tolist()) for p,v in zip(layout,np.split(xy,np.cumsum(nv)[:-1]))]

def join(first,second,length,width,turn):
    offset=max(p['set_id'] for p in first)
    end=max(x for p in second for x,y in p['vertices'])
    result=list(first)
    for p in second:
        v=[[length+end-x,width-y] if turn else [length+x,y] for x,y in p['vertices']]
        result.append(dict(p,set_id=p['set_id']+offset,vertices=v))
    return compact(result)

if __name__=='__main__':
    build()
