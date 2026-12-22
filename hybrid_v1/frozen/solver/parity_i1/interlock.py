"""Sample offsets on vertical sections of the periodic no-fit boundary."""
import time,math
import numpy as np
import shapely as sh
from shapely.geometry import Polygon
from shapely.affinity import translate
from shapely.ops import unary_union
from geo_a import search as strips, GAP

def _options(p,q,x,y,u,v,angle,run,cross,check):
    w,h=p.bounds[2:]
    pitch=w+GAP
    if w>run or h>cross or p.area>.94*w*h:
        return []
    # Finite set of edge/vertex alignments. For each x phase, move down
    # to the exterior boundary of the exclusion zone for the adjacent rows.
    def coords(g):
        z=np.unique(np.array(g.exterior.coords)[:,0])
        return z[np.linspace(0,len(z)-1,min(9,len(z))).astype(int)]
    dxs=np.unique(np.r_[0.,pitch*.5,((coords(p)[:,None]-coords(q)[None,:]+GAP)%pitch).ravel()])
    dxs=dxs[np.linspace(0,len(dxs)-1,min(12,len(dxs))).astype(int)]
    floor=unary_union([p,translate(p,pitch,0)])
    options=[]
    for dx in dxs:
        check()
        if w+dx>run:continue
        partner=translate(q,dx,0)
        lo=0.;hi=h+GAP
        if floor.distance(partner)>=GAP:hi=0.
        else:
            for _ in range(13):
                mid=(lo+hi)*.5
                if floor.distance(translate(partner,0,mid))>=GAP:hi=mid
                else:lo=mid
        if hi>=h-.001 or h+hi>cross:continue
        reps=1+int((run-w-dx)//pitch)
        options.append(dict(cap=reps*2,cost=h+hi+GAP,h=h+hi,poses=[(angle,-x,-y),(angle+180,dx-u,hi-v)],pitch=pitch,reps=reps))
    return options

def mixed(data,incumbent,deadline,seed,api,log):
    return strips(data,incumbent,deadline,seed,api,log,interlock=_options)

