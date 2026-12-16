import ctypes as ct,math,os
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon
import verify
from functools import lru_cache
@lru_cache(None)
def library():
    lib=ct.CDLL(str(Path(__file__).with_name('front.dll' if os.name=='nt' else 'libfront.so')))
    I,D,V=ct.c_int,ct.c_double,ct.c_void_p
    lib.pack.argtypes=[I,D,D,I,I,V,V,V,V,V,I,D,I,V]
    return lib

def angles(v,W):
    # Hull edges give stationary support directions. Refine near the best row fit.
    h=Polygon(v).convex_hull
    z=np.array(h.exterior.coords)
    e=np.diff(z,axis=0)
    t=-np.arctan2(e[:,1],e[:,0])
    t=np.r_[t,t+np.pi/2,0,np.pi/2]
    def metric(t):
        c,s=np.cos(t),np.sin(t)
        x=np.ptp(z@np.array([c,-s]),axis=0)
        y=np.ptp(z@np.array([s,c]),axis=0)
        rows=np.floor((W+1.002)/(y+1.002))
        return np.where(rows>0,(x+1.002)/np.maximum(1,rows),1e30),x*y
    score,area=metric(t)
    base=t[area.argmin()]
    near=t[score.argmin()]+np.radians(np.arange(-3,3.01,.25))
    fine=near[metric(near)[0].argmin()]
    edge=t[np.argmax(np.sum(e*e,axis=1))]
    return np.array([base,base+np.pi/2,fine,edge])+0.

def prepare(d):
    p=d['pieces'];L,W=d['L'],d['W']
    q=np.array([a['quantity'] for a in p],np.int32)
    r=np.array([a.get('radius',0) for a in p],float)
    v=[np.array(a.get('vertices',[]),float).reshape(-1,2) for a in p]
    n=np.array(list(map(len,v)),np.int32)
    pts=np.concatenate(v)
    area=sum((math.pi*b*b if b else Polygon(x).area)*a for x,a,b in zip(v,q,r))
    U=int(L*W/area)
    A=np.array([angles(x,W) if len(x) else np.zeros(4) for x in v])
    A=np.ascontiguousarray(np.column_stack((A[:,:2],A[:,:2]+np.pi,A[:,2:],A[:,2:]+np.pi)))
    return p,L,W,q,r,v,n,pts,area,U,A

def trial(data,config):
    p,L,W,q,r,v,n,pts,area,U,A=data
    H,modes,weight,order=config
    if modes==0:A=np.tile(np.arange(4)*math.pi/2,(len(p),2))
    out=np.empty((U,int(q.sum()),4))
    k=library().pack(len(p),L,W,U,H,*(a.ctypes.data for a in (q,n,pts,r,A)),modes or 4,weight,order,out.ctypes.data)
    return out[:k]
def export(data,out):
    p,_,_,q,r,v,*_=data
    result=[]
    for sid,row in enumerate(out,1):
        for i,t,x,y in row:
            i=int(i)
            a=dict(piece_id=p[i]['id'],set_id=sid)
            if r[i]:a['center']=[x,y]
            else:
                c,s=math.cos(t),math.sin(t)
                a['vertices']=(v[i]@np.array([[c,s],[-s,c]])+[x,y]).tolist()
            result.append(a)
    return dict(placements=result)
configs=[(112,0,1.,0),(112,4,1.,0),(112,8,1.,0),(144,8,2.5,1)]
def screen(d,options=configs):
    data=prepare(d)
    trials=[trial(data,c) for c in options]
    scores=list(map(len,trials))
    for i in sorted(range(len(scores)),key=lambda i:-scores[i]):
        sol=export(data,trials[i])
        chk=verify.evaluate(d,sol)
        if chk['valid']:return sol,chk,scores,i,data[9]
    raise ValueError('no valid candidate')
