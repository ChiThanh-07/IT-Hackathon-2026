"""Deterministic rectangle shelf portfolio, optimizing complete kit count directly.

The two-type master searches integer combinations of up to two mixed shelves.
All surplus rectangles are removed before returning native Sparrow transforms.
"""
from __future__ import annotations
import math
import time
import itertools
import numpy as np

GAP = 1.008


def _rectangles(data):
    rects = []
    for p in data['pieces']:
        if 'radius' in p or int(p.get('quantity', 0)) <= 0:
            return None
        v = np.asarray(p.get('vertices', []), dtype=float)
        if v.ndim != 2 or v.shape[1] != 2 or len(v) < 4 or not np.isfinite(v).all():
            return None
        x0,y0 = v.min(axis=0)
        x1,y1 = v.max(axis=0)
        if x1 <= x0 or y1 <= y0:
            return None
        # Axis-aligned edges plus exact bounding-box area reject L shapes and holes.
        edges = np.roll(v,-1,axis=0)-v
        tol = 1e-9 * max(1.,x1-x0,y1-y0)
        if np.any((np.abs(edges[:,0])>tol) & (np.abs(edges[:,1])>tol)):
            return None
        area = abs(float(np.dot(v[:,0],np.roll(v[:,1],-1))-np.dot(v[:,1],np.roll(v[:,0],-1))))/2
        if abs(area-(x1-x0)*(y1-y0)) > 1e-8*max(1.,area):
            return None
        rects.append((float(x1-x0),float(y1-y0)))
    return rects


def _profiles(rects, height, capacity, quantities, deadline):
    """A profile is a vertical shelf (counts, width, oriented dimensions)."""
    profiles = []
    widths = sorted({d for r in rects for d in r if d <= capacity+1e-9})
    seen = set()
    for width in widths:
        if time.perf_counter() >= deadline:
            break
        opts = []
        for w,h in rects:
            choices = [(w,h,0.),(h,w,90.)]
            choices = [c for c in choices if c[0]<=width+1e-9 and c[1]<=height+1e-9]
            opts.append(min(choices,key=lambda c:c[1]) if choices else None)
        active = [i for i,o in enumerate(opts) if o]
        def add(counts):
            if not any(counts):
                return
            actual_width = max(opts[i][0] for i,n in enumerate(counts) if n)
            key = (tuple(counts),round(actual_width,9))
            if key not in seen:
                seen.add(key)
                profiles.append((tuple(counts),actual_width+GAP,opts))
        # Keep pure shelves for a guaranteed complete portfolio at any type count.
        for i in active:
            pure=[0]*len(rects)
            pure[i]=int((height+GAP)/(opts[i][1]+GAP))
            add(pure)
        if len(rects)==1:
            add([int((height+GAP)/(opts[0][1]+GAP))] if opts[0] else [0])
        elif len(rects)==2:
            if len(active)==1:
                counts=[0,0]
                i=active[0]
                counts[i]=int((height+GAP)/(opts[i][1]+GAP))
                add(counts)
            elif len(active)==2:
                h0,h1=opts[0][1]+GAP,opts[1][1]+GAP
                max_a=int((height+GAP)/h0)
                if max_a<=64:
                    candidates=range(max_a+1)
                else:
                    # Uniform coverage plus dense samples at pure and kit-balanced shelves.
                    balanced=(height+GAP)/(h0+h1*quantities[1]/quantities[0])
                    candidates=set(round(j*max_a/24) for j in range(25))
                    candidates.update(max(0,min(max_a,round(balanced)+k)) for k in range(-8,9))
                    candidates.update([0,1,max_a-1,max_a])
                for a in candidates:
                    b=max(0,int((height+GAP-a*h0+1e-9)/h1))
                    add([int(a),int(b)])
        else:
            # Multi-type deterministic greedy orders, including kit-balanced shelves.
            orders=list(itertools.permutations(active)) if len(active)<=4 else [active,active[::-1]]
            for order in orders:
                counts=[0]*len(rects)
                remaining=height+GAP
                for i in order:
                    count=int((remaining+1e-9)/(opts[i][1]+GAP))
                    counts[i]=count
                    remaining-=count*(opts[i][1]+GAP)
                add(counts)
            heights=sum(quantities[i]*(opts[i][1]+GAP) for i in active)
            if len(active)==len(rects) and heights>0:
                k=int((height+GAP)/heights)
                if k:
                    add([k*q for q in quantities])
    return profiles


def _master(profiles, length, quantities, deadline):
    """Integer pair portfolio; bounded sampling only when repetition counts are huge."""
    capacity=length+GAP
    best_n,best=0,None
    if len(quantities)>2:
        # Exact integer search within the family of independent pure shelves.
        pure=[[i for i,p in enumerate(profiles) if p[0][t]>0 and sum(v>0 for v in p[0])==1] for t in range(len(quantities))]
        if all(pure):
            lo,hi=0,int(capacity*sum(max(profiles[i][0][t]/profiles[i][1] for i in pure[t])/q for t,q in enumerate(quantities)))+1
            while lo+1<hi and time.perf_counter()<deadline:
                mid=(lo+hi)//2
                cost=0.
                seq=[]
                for t,q in enumerate(quantities):
                    choices=[(((mid*q+profiles[i][0][t]-1)//profiles[i][0][t])*profiles[i][1],i,(mid*q+profiles[i][0][t]-1)//profiles[i][0][t]) for i in pure[t]]
                    value,i,reps=min(choices)
                    cost+=value
                    seq.extend((i,int(reps)))
                if cost<=capacity+1e-8:
                    lo=mid
                    best_n,best=mid,tuple(seq)
                else:
                    hi=mid
    qs=np.array(quantities,dtype=float)
    vectors=[np.array(p[0],dtype=np.int64) for p in profiles]
    def consider(i,j,x):
        nonlocal best_n,best
        w0,w1=profiles[i][1],profiles[j][1]
        x=np.asarray(x,dtype=np.int64)
        x=x[(x>=0)&(x*w0<=capacity+1e-8)]
        if not len(x):
            return
        y=np.floor((capacity-x*w0+1e-8)/w1).astype(np.int64)
        counts=x[:,None]*vectors[i]+y[:,None]*vectors[j]
        ns=np.min(counts//np.asarray(quantities,dtype=np.int64),axis=1)
        index=int(np.argmax(ns))
        if int(ns[index])>best_n:
            best_n=int(ns[index])
            best=(i,int(x[index]),j,int(y[index]))
    for i,p in enumerate(profiles):
        reps=int((capacity+1e-8)/p[1])
        n=min((reps*a)//q for a,q in zip(p[0],quantities))
        if n>best_n:
            best_n=n
            best=(i,reps,i,0)
    # Rank before truncation so very large type sets stay bounded and deterministic.
    if len(profiles)>220:
        ids=sorted(range(len(profiles)),key=lambda i:sum(vectors[i]/qs)/profiles[i][1],reverse=True)[:100]
        ids+=sorted(range(len(profiles)),key=lambda i:min(vectors[i]/qs)/profiles[i][1],reverse=True)[:100]
        ids=sorted(set(ids))
    else:
        ids=list(range(len(profiles)))
    pairs=0
    for ix,i in enumerate(ids):
        if time.perf_counter()>=deadline:
            break
        for j in ids[ix+1:]:
            if time.perf_counter()>=deadline:
                break
            max_x=int((capacity+1e-8)/profiles[i][1])
            if max_x<=96:
                candidates=np.arange(max_x+1,dtype=np.int64)
            else:
                candidates={0,1,max_x,max_x-1}
                # Each pairwise count balance is a breakpoint of the continuous
                # complete-kit objective. Search nearby integer column counts.
                a=vectors[i]/qs
                b=vectors[j]/qs
                for k in range(len(qs)):
                    for m in range(k):
                        da,db=a[k]-a[m],b[k]-b[m]
                        den=profiles[j][1]*da-profiles[i][1]*db
                        if abs(den)>1e-12:
                            root=-capacity*db/den
                            center=round(root)
                            candidates.update(center+d for d in range(-12,13))
                candidates=np.array(sorted(candidates),dtype=np.int64)
            consider(i,j,candidates)
            pairs+=1
    return best_n,best,pairs


def _materialize(data, profiles, solution, kits, swapped, api, deadline=math.inf):
    needed=[kits*int(p['quantity']) for p in data['pieces']]
    out=[]
    offsets={}
    x=0.
    for pi,reps in zip(solution[::2],solution[1::2]):
        counts,width,opts=profiles[pi]
        for _ in range(reps):
            y=0.
            for i,n in enumerate(counts):
                if not n:
                    continue
                w,h,angle=opts[i]
                for _ in range(n):
                    if needed[i]:
                        actual_angle=angle+(90. if swapped else 0.)
                        key=(i,actual_angle)
                        if key not in offsets:
                            verts=api.core.transform(data['pieces'][i]['vertices'],actual_angle,[0.,0.])
                            offsets[key]=np.asarray(verts).min(axis=0)
                        mins=offsets[key]
                        if len(out)%512==0 and time.perf_counter()>=deadline:
                            return None
                        # Rotating local shelf axes maps (x,y) -> (-y,x).
                        bx,by=(float(data['L'])-y-h,x) if swapped else (x,y)
                        out.append({'item_id':int(i),'transformation':{'rotation':float(actual_angle),'translation':[float(bx-mins[0]),float(by-mins[1])]}})
                        needed[i]-=1
                    y+=h+GAP
            x+=width
    return out if not any(needed) else None


def search(data, blocks, items, target, deadline, seed, api, log, extras=None):
    log.update(ran=True,reason='not_rectangles',kits=0)
    rects=_rectangles(data)
    if not rects or time.perf_counter()>=deadline:
        return None
    quantities=[int(p['quantity']) for p in data['pieces']]
    total_area=sum(w*h*q for (w,h),q in zip(rects,quantities))
    area_bound=int(float(data['W'])*float(data['L'])/total_area+1e-9)
    if area_bound<target:
        log['reason']='area_bound'
        return None
    best=(0,None,None,False)
    started=time.perf_counter()
    for swapped in (False,True):
        if time.perf_counter()>=deadline-.02:
            break
        height=float(data['L'] if swapped else data['W'])
        length=float(data['W'] if swapped else data['L'])
        # Each family receives a bounded share, leaving output construction time.
        family_end=min(deadline-.02,started+(deadline-started)*(.47 if not swapped else .94))
        profiles=_profiles(rects,height,length,quantities,family_end)
        n,solution,pairs=_master(profiles,length,quantities,family_end)
        log['profiles']=log.get('profiles',0)+len(profiles)
        log['pairs']=log.get('pairs',0)+pairs
        if n>best[0]:
            best=(n,solution,profiles,swapped)
        if n>=area_bound:
            break
    n,solution,profiles,swapped=best
    if n<target or solution is None:
        log.update(reason='below_target',kits=n)
        return None
    out=_materialize(data,profiles,solution,n,swapped,api,deadline)
    log.update(reason='candidate' if out else 'count_failure',kits=n,area_bound=area_bound,swapped=swapped,gap=GAP)
    return out
