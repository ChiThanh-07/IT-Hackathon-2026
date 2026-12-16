import math,time,ctypes as ct
from functools import lru_cache
from pathlib import Path
import numpy as np
import verify
@lru_cache(None)
def native():
    lib=ct.CDLL(str(Path(__file__).with_name('diskpack.dll' if __import__('os').name=='nt' else 'libdiskpack.so')))
    I,D,V=ct.c_int,ct.c_double,ct.c_void_p
    lib.pack_disks.argtypes=[I,D,D,V,V,I,I,D,I]
    return lib

def improve(d,initial,U,end,save,seed=1,rounds=12):
    L,W=d['L'],d['W']
    parts=[p for p in d['pieces'] for _ in range(p['quantity'])]
    unit=np.array([p['radius'] for p in parts],float)
    m=len(unit)
    if not m or 2*max(unit)>min(L,W):return
    best=len(initial['placements'])//m
    # Optimistic bound for identical largest disks via extreme y separation.
    R=max(unit); count=sum(unit==R)
    dx=math.sqrt(max(0.,(2*R+1.-1e-6)**2-(W-2*R+2e-6)**2))
    if dx>0:U=min(U,int(1+(L-2*R+2e-6)/dx)//count)
    if U<=best:return
    rng=np.random.default_rng(seed)
    start=min(U,max(best+1,int(.78*U)))
    target=start
    last=None
    while best<U and time.monotonic()<end:
        r=np.tile(unit,target);n=len(r)
        success=False
        for attempt in range(rounds):
            remain=end-time.monotonic()
            if remain<=0:return
            x=np.zeros((n,2))
            mode=0 if attempt<2 else 1 if attempt%3==2 else 2
            if n<40 and attempt>=3:mode=3
            if n>=350:mode=0
            if last is not None and attempt>=2 and attempt%2==0:
                mode=4
                x[:len(last)]=last+rng.normal(0,.025*unit.mean(),last.shape)
                for i in len(last)+np.argsort(-unit):
                    samples=rng.uniform(r[i],[L-r[i],W-r[i]],(48,2))
                    v=samples[:,None,:]-last[None,:,:]
                    clear=np.sqrt(np.einsum('ijk,ijk->ij',v,v))-r[:len(last)]
                    x[i]=samples[clear.min(axis=1).argmax()]
            trans=attempt%4==3 and mode!=4
            w,h=(W,L) if trans else (L,W)
            ok=native().pack_disks(n,w,h,r.ctypes.data,x.ctypes.data,seed-1+attempt,1100 if n<500 else 680,max(.0,end-time.monotonic()),mode)
            if not ok:continue
            if trans:x=x[:,::-1].copy()
            sol=dict(placements=[dict(set_id=i//m+1,piece_id=parts[i%m]['id'],center=z.tolist()) for i,z in enumerate(x)])
            chk=verify.evaluate(d,sol)
            if chk['valid'] and save(sol,chk,f"contact-{mode}-{attempt}"):
                best=target;last=x;success=True;break
        if success:target=best+1
        elif target>best+1:target=(target+best)//2
        else:break

def near_circular(d,initial,end,save,seed=1):
    """Conservative enclosing disks are used only to propose translations."""
    from shapely import Polygon,minimum_bounding_circle
    proxies=[];offsets={};area=outer=0.
    for p in d['pieces']:
        qty=p['quantity']
        if 'radius' in p:
            radius=p['radius'];a=math.pi*radius**2
        else:
            poly=Polygon(p['vertices'])
            center=np.array(minimum_bounding_circle(poly).centroid.coords[0])
            offsets[p['id']]=np.asarray(p['vertices'])-center
            radius=float(np.linalg.norm(offsets[p['id']],axis=1).max())+1e-7
            a=poly.area
        proxies.append(dict(id=p['id'],quantity=qty,radius=radius))
        area+=qty*a;outer+=qty*math.pi*radius**2
    if not offsets or area<.885*outer:return
    approx=dict(L=d['L'],W=d['W'],pieces=proxies)
    def recover(sol,chk,tag):
        fixed=[]
        for item in sol['placements']:
            pid=item['piece_id']
            if pid in offsets:
                item=dict(piece_id=pid,set_id=item['set_id'],vertices=(offsets[pid]+item['center']).tolist())
            fixed.append(item)
        real=dict(placements=fixed)
        return save(real,verify.evaluate(d,real),'proxy-'+tag)
    improve(approx,initial,math.floor(d['L']*d['W']/outer),end,recover,seed,8)
