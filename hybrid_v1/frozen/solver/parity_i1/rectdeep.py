"""Two-level guillotine rectangle mosaics with balanced complete-kit counts.

R remains the incumbent. Deep candidates have a main sheet split and one
orthogonal split on either side; four oriented uniform grids form the leaves.
Two-type Pareto frontiers are paired by vectorized monotone crossing searches.
"""
from __future__ import annotations
import importlib.util
from pathlib import Path
import math
import time
import numpy as np

try:
    from . import rectplus as R
except ImportError:
    _spec=importlib.util.spec_from_file_location('_rectdeep_rectplus',Path(__file__).with_name('rectplus.py'))
    R=importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(R)
GAP=1.0055


def _frontier(width,height,rects):
    """Counts and reconstruction metadata for a two-grid orthogonal strip."""
    allcounts=[]
    allmeta=[]
    for angle0 in (0,90):
        for angle1 in (0,90):
            w0,h0=rects[0] if angle0==0 else rects[0][::-1]
            w1,h1=rects[1] if angle1==0 else rects[1][::-1]
            cols0=max(0,int((width+GAP+1e-9)/(w0+GAP)))
            cols1=max(0,int((width+GAP+1e-9)/(w1+GAP)))
            maxrows=max(0,int((height+GAP+1e-9)/(h0+GAP))) if cols0 else 0
            if maxrows<=4096:
                rows0=np.arange(maxrows+1,dtype=np.int64)
            else:
                rows0=np.unique(np.rint(np.linspace(0,maxrows,4097)).astype(np.int64))
            rows1=np.maximum(0,np.floor((height+GAP-rows0*(h0+GAP)+1e-9)/(h1+GAP)).astype(np.int64))
            counts=np.column_stack((rows0*cols0,rows1*cols1))
            allcounts.append(counts)
            # angle0, angle1, columns0, columns1, rows0, rows1
            allmeta.append(np.column_stack((np.full(len(rows0),angle0),np.full(len(rows0),angle1),np.full(len(rows0),cols0),np.full(len(rows0),cols1),rows0,rows1)))
    counts=np.concatenate(allcounts)
    meta=np.concatenate(allmeta)
    order=np.lexsort((-counts[:,1],counts[:,0]))
    counts,meta=counts[order],meta[order]
    # For equal first count keep the largest second count.
    keep=np.r_[True,counts[1:,0]!=counts[:-1,0]]
    counts,meta=counts[keep],meta[keep]
    suffix=np.maximum.accumulate(counts[::-1,1])[::-1]
    keep=counts[:,1]>np.r_[suffix[1:],-1]
    return counts[keep],meta[keep]


def _pair(left,right,quantities):
    """Exact best frontier pair: objective peaks at the count-ratio crossing."""
    a,b=left,right
    if not len(a) or not len(b):
        return 0,None
    q0,q1=quantities
    low=np.zeros(len(a),dtype=np.int64)
    high=np.full(len(a),len(b),dtype=np.int64)
    # Along b, type-0 count increases while type-1 count decreases.
    while np.any(low<high):
        active=low<high
        mid=(low+high)//2
        safe=np.minimum(mid,len(b)-1)
        below=(a[:,0]+b[safe,0])*q1 < (a[:,1]+b[safe,1])*q0
        low=np.where(active & below,mid+1,low)
        high=np.where(active & ~below,mid,high)
    best_n=-1
    best=None
    for delta in (-1,0):
        idx=np.clip(low+delta,0,len(b)-1)
        counts=a+b[idx]
        kits=np.minimum(counts[:,0]//q0,counts[:,1]//q1)
        i=int(np.argmax(kits))
        if int(kits[i])>best_n:
            best_n=int(kits[i])
            best=(i,int(idx[i]))
    return best_n,best


def _splits(length,rects):
    values={0.,float(length)}
    # All lattice cuts for moderate instances, representative cuts at large scale.
    for dim in sorted({d for r in rects for d in r}):
        maxcols=max(0,int((length+GAP)/(dim+GAP)))
        if maxcols<=192:
            columns=range(1,maxcols+1)
        else:
            columns=sorted(set([1,2,maxcols-1,maxcols]+[round(j*maxcols/96) for j in range(1,97)]))
        for k in columns:
            cut=k*(dim+GAP)-GAP
            if 0<cut<length-GAP:
                values.add(float(cut))
                values.add(float(length-GAP-cut))
    values=sorted(v for v in values if 0<=v<=length)
    # Evaluate broad coverage before nearby refinements in case deadline truncates.
    if len(values)>1:
        queue=[(0,len(values)-1)]
        order=[]
        while queue:
            lo,hi=queue.pop(0)
            if lo>hi:
                continue
            mid=(lo+hi)//2
            order.append(values[mid])
            queue.extend(((lo,mid-1),(mid+1,hi)))
        return order
    return values


def _emit(data,rects,plan,kits,api,deadline):
    swapped,left_width,leftmeta,rightmeta=plan
    needed=[kits*int(p['quantity']) for p in data['pieces']]
    offsets={}
    out=[]
    for origin,meta in ((0.,leftmeta),(left_width+GAP,rightmeta)):
        angle0,angle1,cols0,cols1,rows0,rows1=map(int,meta)
        y=0.
        for i,angle,cols,rows in ((0,angle0,cols0,rows0),(1,angle1,cols1,rows1)):
            w,h=rects[i] if angle==0 else rects[i][::-1]
            rotation=float(angle+(90 if swapped else 0))
            key=(i,rotation)
            if key not in offsets:
                verts=api.core.transform(data['pieces'][i]['vertices'],rotation,[0.,0.])
                offsets[key]=np.asarray(verts).min(axis=0)
            mins=offsets[key]
            for row in range(rows):
                for col in range(cols):
                    if not needed[i]:
                        break
                    if len(out)%512==0 and time.perf_counter()>=deadline:
                        return None
                    xx=origin+col*(w+GAP)
                    yy=y+row*(h+GAP)
                    bx,by=(float(data['L'])-yy-h,xx) if swapped else (xx,yy)
                    out.append({'item_id':i,'transformation':{'rotation':rotation,'translation':[float(bx-mins[0]),float(by-mins[1])]}})
                    needed[i]-=1
            y+=rows*(h+GAP)
    return out if not any(needed) else None


def search(data,blocks,items,target,deadline,seed,api,log,extras=None):
    start=time.perf_counter()
    log.update(ran=True,reason='no_candidate',mosaic_splits=0)
    # R is always run first and retained, regardless of the mosaic result.
    rlog={}
    incumbent=R.search(data,blocks,items,target,min(deadline,start+max(.01,(deadline-start)*.25)),seed,api,rlog,extras)
    log['R']=rlog
    best_n=int(rlog.get('kits',0)) if incumbent is not None else 0
    log['kits']=best_n
    rects=R._rectangles(data)
    if rects is None or len(rects)!=2 or time.perf_counter()>=deadline-.05:
        log['reason']='retained_R' if incumbent is not None else 'unsupported_or_deadline'
        return incumbent
    quantities=[int(p['quantity']) for p in data['pieces']]
    upper=int(float(data['L'])*float(data['W'])/sum(w*h*q for (w,h),q in zip(rects,quantities))+1e-9)
    best_plan=None
    mosaic_end=deadline-min(1.5,max(.05,(deadline-start)*.12))
    available=max(0.,mosaic_end-time.perf_counter())
    first_end=time.perf_counter()+available*.48
    for swapped in (False,True):
        length=float(data['W'] if swapped else data['L'])
        height=float(data['L'] if swapped else data['W'])
        family_end=first_end if not swapped else mosaic_end
        for cut in _splits(length,rects):
            if time.perf_counter()>=family_end or best_n>=upper:
                break
            other=length-cut-GAP
            if other<0:
                continue
            lc,lm=_frontier(cut,height,rects)
            rc,rm=_frontier(other,height,rects)
            n,pair=_pair(lc,rc,quantities)
            log['mosaic_splits']+=1
            if n>best_n:
                best_n=n
                best_plan=(swapped,cut,lm[pair[0]],rm[pair[1]])
        if best_n>=upper:
            break
    if best_plan is not None and best_n>=target:
        out=_emit(data,rects,best_plan,best_n,api,deadline)
        if out is not None:
            log.update(reason='mosaic',kits=best_n,area_bound=upper,gap=GAP)
            return out
    log.update(reason='retained_R' if incumbent is not None else 'below_target',kits=int(rlog.get('kits',0)) if incumbent is not None else 0,area_bound=upper)
    return incumbent
