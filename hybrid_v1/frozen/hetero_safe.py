"""Time-bounded heterogeneous rectangles and complementary polygon motifs.

All rotations are proper rotations. Rectangular reservations include a trailing
clearance; interlocking motifs additionally check their internal exact distance.
"""
import math
import time
from collections import Counter

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon

GAP = 1.0005


def _subtract(free, used, alive):
    x, y, w, h = used
    X, Y = x+w, y+h
    out = []
    for a,b,c,d in free:
        C,D=a+c,b+d
        if X <= a+1e-8 or C <= x+1e-8 or Y <= b+1e-8 or D <= y+1e-8:
            out.append((a,b,c,d)); continue
        if x > a+1e-8: out.append((a,b,x-a,d))
        if X < C-1e-8: out.append((X,b,C-X,d))
        if y > b+1e-8: out.append((a,b,c,y-b))
        if Y < D-1e-8: out.append((a,Y,c,D-Y))
    # Maximal free rectangles overlap, but every placed reservation is removed
    # from every free rectangle. Containment pruning never creates free space.
    out.sort(key=lambda r:r[2]*r[3], reverse=True)
    kept=[]
    for r in out:
        if not alive(): return []
        if not any(r[0]>=s[0]-1e-8 and r[1]>=s[1]-1e-8 and
                   r[0]+r[2]<=s[0]+s[2]+1e-8 and
                   r[1]+r[3]<=s[1]+s[3]+1e-8 for s in kept):
            kept.append(r)
    return kept


def search(data, doc, n, deadline, seed, api, log):
    start=time.perf_counter()
    log.update(method='heterogeneous_maxrect_bands', attempts=0, kits=n)
    pieces=data['pieces']; L=float(data['L']); W=float(data['W'])
    quantities=[int(p['quantity']) for p in pieces]
    if not pieces or any(q<=0 for q in quantities): return None
    if sum(quantities)*(n+1)>2500: return None
    def alive(): return time.perf_counter()<deadline-.025
    # Each option carries a list of (type, normalized vertices or center).
    opts=[]; bytype=[[] for _ in pieces]; areas=[]
    for i,p in enumerate(pieces):
        if not alive(): return None
        if 'radius' in p:
            r=float(p['radius']); areas.append(math.pi*r*r)
            variants=[(2*r,2*r,[(i,None,(r,r))],None)]
        else:
            g=Polygon(p['vertices'])
            if not g.is_valid or g.area<=0: return None
            areas.append(g.area)
            angles=[0.,90.,180.,270.]
            # Long edges give useful garment orientations without reflecting.
            edges=sorted(zip(p['vertices'],p['vertices'][1:]+p['vertices'][:1]),
                         key=lambda ab:-(ab[0][0]-ab[1][0])**2-(ab[0][1]-ab[1][1])**2)
            for a,b in edges[:2]:
                v=(-math.degrees(math.atan2(b[1]-a[1],b[0]-a[0])))%180
                if all(abs((v-t+90)%180-90)>.01 for t in angles): angles.extend([v,v+180])
            variants=[]
            for a in angles:
                # api owns the production angle convention.
                verts=np.asarray(api.core.transform(p['vertices'],a,[0.,0.]),dtype=float)
                lo=verts.min(axis=0); verts-=lo
                w,h=verts.max(axis=0)
                variants.append((float(w),float(h),[(i,verts.tolist(),None)],Polygon(verts)))
        for w,h,poses,g in variants:
            if w<=L+1e-8 and h<=W+1e-8:
                o=dict(w=w,h=h,poses=poses,need={i:1},g=g)
                opts.append(o); bytype[i].append(o)
    if any(not z for z in bytype): return None
    upper=int(L*W/sum(a*q for a,q in zip(areas,quantities)))
    if upper<=n:return None
    dominant=max(range(len(pieces)),key=lambda i:areas[i]*quantities[i])
    # Complementary different-type pairs: sample edge/center offsets and slide
    # one polygon conservatively towards the other from a known safe position.
    pair_end=min(deadline-.1,start+min(.8,max(0.,deadline-start)*.15))
    if len(pieces)<=8:
        for i in range(len(pieces)):
            for j in range(i+1,len(pieces)):
                for a in bytype[i][:4]:
                    for b in bytype[j][:4]:
                        if time.perf_counter()>=pair_end:break
                        if a['g'] is None or b['g'] is None:continue
                        for dy in (0.,(a['h']-b['h'])/2,a['h']-b['h']):
                            if time.perf_counter()>=pair_end:break
                            dx=a['w']+GAP
                            for _ in range(18):
                                d=a['g'].distance(affinity.translate(b['g'],dx,dy))
                                step=min(dx,max(0.,d-GAP))
                                if step<1e-5:break
                                dx-=step
                            if a['g'].distance(affinity.translate(b['g'],dx,dy))<GAP-1e-7:continue
                            low=min(0.,dy); w=max(a['w'],dx+b['w']); h=max(a['h'],dy+b['h'])-low
                            if w*h>=(a['w']*a['h']+b['w']*b['h'])*.98:continue
                            poses=[]
                            for o,ox,oy in ((a,0.,-low),(b,dx,dy-low)):
                                for t,v,c in o['poses']:
                                    poses.append((t,[[x+ox,y+oy] for x,y in v],None))
                            opts.append(dict(w=w,h=h,poses=poses,need={i:1,j:1},g=None))
    log['motifs']=len(opts)-sum(map(len,bytype))

    def pack(target, initial=None, mode=0, band=None, pairs=False):
        free=[(0.,0.,L+GAP,W+GAP)]; placed=[]; remaining=[target*q for q in quantities]
        if initial:
            for p in initial:
                if not alive(): return None
                i=next((j for j,t in enumerate(pieces) if str(t['id'])==str(p['piece_id'])),None)
                if i is None:return None
                if 'center' in p:
                    x,y=p['center'];r=pieces[i]['radius'];box=(x-r,y-r,2*r+GAP,2*r+GAP)
                else:
                    v=np.asarray(p['vertices']);lo=v.min(axis=0);hi=v.max(axis=0)
                    box=tuple(map(float, (*lo,*(hi-lo+GAP))))
                free=_subtract(free,box,alive);placed.append((i,p.get('vertices'),p.get('center')));remaining[i]-=1
            if min(remaining)<0:return None
        def add(o,x,y):
            nonlocal free
            free=_subtract(free,(x,y,o['w']+GAP,o['h']+GAP),alive)
            for i,v,c in o['poses']:
                placed.append((i,[[u+x,z+y] for u,z in v] if v is not None else None,
                                [c[0]+x,c[1]+y] if c is not None else None))
                remaining[i]-=1
        if band:
            o,rows=band
            cols=int((L+GAP)//(o['w']+GAP))
            for row in range(rows):
                for col in range(cols):
                    if not alive():return None
                    if remaining[dominant]<=0:break
                    add(o,col*(o['w']+GAP),row*(o['h']+GAP))
        while any(remaining):
            if not alive():return None
            choice=None;score=None
            available=opts if pairs else [o for z in bytype for o in z[:2]]
            for o in available:
                if not alive():return None
                if any(remaining[i]<q for i,q in o['need'].items()):continue
                w,h=o['w']+GAP,o['h']+GAP
                priority=sum(areas[i]*q for i,q in o['need'].items())
                for x,y,c,d in free:
                    if w>c+1e-8 or h>d+1e-8:continue
                    if mode==0:s=(-priority,min(c-w,d-h),max(c-w,d-h),y,x)
                    elif mode==1:s=(min(c-w,d-h),-priority,max(c-w,d-h),y,x)
                    else:s=(y,x,-priority,min(c-w,d-h))
                    if score is None or s<score:score=s;choice=(o,x,y)
            if choice is None:return None
            add(*choice)
        counts=Counter();out=[]
        for i,v,c in placed:
            sid=counts[i]//quantities[i]; counts[i]+=1
            p={'piece_id':str(pieces[i]['id']),'set_id':sid}
            if c is not None:p['center']=list(map(float,c))
            else:p['vertices']=[list(map(float,row)) for row in v]
            out.append(p)
        return {'placements':out}

    best=None
    # First try to use the incumbent's rectangular residual slots.
    jobs=[(0,None,False,doc.get('placements',[]))]
    jobs.extend((m,None,p,None) for p in (False,True) for m in range(3))
    # Force a bounded primary band; the remainder may mix orientations and types.
    # Enumerate every integral row count, interleaving extremes and the midpoint.
    for o in bytype[dominant][:2]:
        rows=min(int((W+GAP)//(o['h']+GAP)),math.ceil((n+1)*quantities[dominant]/max(1,int((L+GAP)//(o['w']+GAP)))))
        order=sorted(range(1,rows+1),key=lambda k:(abs(k-rows*.5),k))
        jobs.extend((0,(o,k),False,None) for k in order)
    target=n+1
    while target<=upper and alive():
        found=False
        for mode,band,pairs,initial in jobs:
            if not alive():break
            log['attempts']+=1
            ans=pack(target,initial,mode,band,pairs)
            if ans is not None:
                best=ans;log['kits']=target;found=True;break
        if not found:break
        target+=1
    log['elapsed_s']=round(time.perf_counter()-start,6)
    return best
