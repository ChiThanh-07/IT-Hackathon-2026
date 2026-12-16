"""Continuous orientation candidates, all distances in millimetres."""
import math
import numpy as np
from shapely import Polygon
import verify

def orientations(vertices,W,gap=1.002):
    z=np.asarray(Polygon(vertices).convex_hull.exterior.coords)[:-1]
    edges=np.roll(z,-1,axis=0)-z
    raw=-np.arctan2(edges[:,1],edges[:,0])
    long=float(raw[np.argmax(np.sum(edges**2,axis=1))])
    events=np.unique(np.r_[0.,np.pi,raw%np.pi,(raw+np.pi/2)%np.pi])
    mid=(events[:-1]+events[1:])/2
    # Between events both extreme vertices of the y projection stay fixed.
    heights=z@np.array([np.sin(mid),np.cos(mid)])
    vec=z[heights.argmax(axis=0)]-z[heights.argmin(axis=0)]
    candidates=list(events)+[long]
    for l,h,(dx,dy) in zip(events,events[1:],vec):
        R=math.hypot(dx,dy)
        if R==0:continue
        phase=math.atan2(dx,dy)
        y0=dx*math.sin(l)+dy*math.cos(l)
        y1=dx*math.sin(h)+dy*math.cos(h)
        top=R if l<=phase<=h else max(y0,y1)
        k0=max(1,math.ceil((W+gap)/(top+gap)-1e-10))
        k1=min(256,int((W+gap)/(max(0,min(y0,y1))+gap)+1e-10))
        for k in range(k0,k1+1):
            target=(W+gap)/k-gap
            if not 0<target<=R:continue
            delta=math.acos(target/R)
            for a in (phase+delta,phase-delta):
                a%=math.tau
                if l<=a<=h:
                    candidates.extend([a,max(l,a-1e-8),min(h,a+1e-8)])
    t=np.array(candidates)
    s,c=np.sin(t),np.cos(t)
    x=np.ptp(z@np.array([c,-s]),axis=0)
    y=np.ptp(z@np.array([s,c]),axis=0)
    rows=np.floor((W+gap+1e-9)/(y+gap))
    cost=np.where(rows>0,(x+gap)/np.maximum(1,rows),np.inf)
    best=t[cost.argmin()]
    base=t[(x*y).argmin()]
    return np.array([base,base+math.pi/2,best,long])

def grid(d):
    if len(d['pieces'])!=1:return None
    p=d['pieces'][0]
    if 'vertices' not in p:return None
    z=np.asarray(p['vertices'],float)
    L,W,q=d['L'],d['W'],p['quantity']
    e=np.roll(z,-1,axis=0)-z
    edge=-np.arctan2(e[:,1],e[:,0])
    turns=np.r_[orientations(z,W),edge,edge+math.pi/2]
    best=0;answer=None
    for t in turns:
        s,c=math.sin(t),math.cos(t)
        v=z@np.array([[c,s],[-s,c]])
        v-=v.min(axis=0)
        w,h=v.max(axis=0)
        # No perimeter clearance. Only adjacent pieces require a kerf.
        gap=1.0000001
        nx,ny=int((L+gap+1e-9)/(w+gap)),int((W+gap+1e-9)/(h+gap))
        n=nx*ny//q
        if n<=best:continue
        margin=np.array([L-nx*w-(nx-1)*gap,W-ny*h-(ny-1)*gap])/2
        sol={'placements':[dict(piece_id=p['id'],set_id=i//q+1,
                vertices=(v+margin+[(i%nx)*(w+gap),(i//nx)*(h+gap)]).tolist())
              for i in range(n*q)]}
        chk=verify.evaluate(d,sol)
        if chk['valid']:
            best=n
            answer=sol,chk,math.degrees(t)
    return answer

def refine_front(d,base,deadline=float('inf'),combined=True):
    """Measure each candidate on the whole layout; retain verified improvements."""
    import front,time
    data=front.prepare(d)
    p,L,W,q,r,v,n,pts,area,U,A=data
    exact=np.array([orientations(z,W) if len(z) else np.zeros(4) for z in v])
    turns=np.ascontiguousarray(np.c_[exact[:,:2],exact[:,:2]+np.pi,exact[:,2:],exact[:,2:]+np.pi])
    trials=[]
    for H,penalty,order in [(112,1,0),(196,.65,0),(224,1.2,0),(192,.5,1),(288,.85,0)]:
        if time.monotonic()>=deadline:break
        for kind,angles in [('continuous',turns),('sampled',A)]:
            if time.monotonic()>=deadline:break
            if kind=='sampled' and (H==112 or not combined):continue
            out=front.trial((*data[:-1],angles),(H,8,penalty,order))
            trials.append((len(out),f"{kind}-{H}",out))
    for k,H,out in sorted(trials,key=lambda t:-t[0]):
        if k<=base:break
        sol=front.export(data,out)
        chk=verify.evaluate(d,sol)
        if chk['valid']:return sol,chk,H
    return None
