"""Retain RD, then complete guillotine grid tails and a third strip band.

Two-type count frontiers are paired exactly inside the generated portfolio.
No optimizer process, random search, or external experiment state is used.
"""
from __future__ import annotations
import importlib.util
from pathlib import Path
import time
import numpy as np


def _sibling(name):
    spec=importlib.util.spec_from_file_location('_rectfinal_'+name,Path(__file__).with_name(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

try:
    from . import rectdeep as RD
    from . import rectplus as R
except ImportError:
    RD=_sibling('rectdeep')
    R=_sibling('rectplus')

GAP=1.00075


def _grid_count(width,heights,rect):
    """Best uniform orientation in a vector of rectangular residual regions."""
    heights=np.maximum(0.,np.asarray(heights,dtype=float))
    best=np.zeros(heights.shape,dtype=np.int64)
    angles=np.zeros(heights.shape,dtype=np.int64)
    for angle,(w,h) in ((0,rect),(90,rect[::-1])):
        cols=max(0,int((max(0.,width)+GAP+1e-9)/(w+GAP)))
        rows=np.maximum(0,np.floor((heights+GAP+1e-9)/(h+GAP)).astype(np.int64))
        count=cols*rows
        improved=count>best
        best=np.where(improved,count,best)
        angles=np.where(improved,angle,angles)
    return best,angles


def _prune(counts,meta):
    order=np.lexsort((-counts[:,1],counts[:,0]))
    counts,meta=counts[order],meta[order]
    keep=np.r_[True,counts[1:,0]!=counts[:-1,0]]
    counts,meta=counts[keep],meta[keep]
    suffix=np.maximum.accumulate(counts[::-1,1])[::-1]
    keep=counts[:,1]>np.r_[suffix[1:],-1]
    return counts[keep],meta[keep]


def _frontier(width,height,rects):
    """Each base band has an opposite-type right tail; top remainder is band3."""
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
            rows1=np.maximum(0,np.floor((height+GAP-rows0*(h0+GAP)+1e-9)/(h1+GAP)).astype(np.int64)) if cols1 else np.zeros(len(rows0),dtype=np.int64)
            band0=np.maximum(0.,rows0*(h0+GAP)-GAP)
            band1=np.maximum(0.,rows1*(h1+GAP)-GAP)
            tail0,tailangle0=_grid_count(width-cols0*(w0+GAP),band0,rects[1])
            tail1,tailangle1=_grid_count(width-cols1*(w1+GAP),band1,rects[0])
            # Empty base grids create no band and therefore no tail of their own.
            tail0=np.where(rows0>0,tail0,0)
            tail1=np.where(rows1>0,tail1,0)
            counts=np.column_stack((rows0*cols0+tail1,rows1*cols1+tail0))
            remaining=height-rows0*(h0+GAP)-rows1*(h1+GAP)
            base=np.column_stack((np.full(len(rows0),angle0),np.full(len(rows0),angle1),np.full(len(rows0),cols0),np.full(len(rows0),cols1),rows0,rows1,tailangle0,tailangle1,np.full(len(rows0),-1),np.zeros(len(rows0),dtype=np.int64)))
            allcounts.append(counts)
            allmeta.append(base)
            for top_type in (0,1):
                top,topangle=_grid_count(width,remaining,rects[top_type])
                enriched=counts.copy()
                enriched[:,top_type]+=top
                meta=base.copy()
                meta[:,8]=top_type
                meta[:,9]=topangle
                allcounts.append(enriched)
                allmeta.append(meta)
    return _prune(np.concatenate(allcounts),np.concatenate(allmeta))


def _split_positions(length,rects):
    dims=sorted({d for rect in rects for d in rect})
    pure=set()
    mixed=set()
    for dim in dims:
        maxcols=int((length+GAP)/(dim+GAP))
        ks=range(1,maxcols+1) if maxcols<=128 else sorted({1,2,maxcols-1,maxcols}|{round(j*maxcols/96) for j in range(1,97)})
        for k in ks:
            v=k*(dim+GAP)-GAP
            if 0<v<length-GAP:
                pure.update((float(v),float(length-GAP-v)))
            for taildim in dims:
                for tailcols in (1,2):
                    cut=v+tailcols*(taildim+GAP)
                    if 0<cut<length-GAP:
                        mixed.update((float(cut),float(length-GAP-cut)))
    def spread(values):
        values=sorted(values)
        result=[]
        queue=[(0,len(values)-1)]
        for lo,hi in queue:
            if lo<=hi:
                mid=(lo+hi)//2
                result.append(values[mid])
                queue.extend(((lo,mid-1),(mid+1,hi)))
        return result
    a,b=spread(pure),spread(mixed-pure)
    out=[]
    # Interleave mixed cuts early; this is where grid-tail profiles add freedom.
    for i in range(max(len(a),len(b))):
        if i<len(a):
            out.append(a[i])
        if i<len(b):
            out.append(b[i])
    return out


def _leaves(width,height,rects,meta):
    angle0,angle1,cols0,cols1,rows0,rows1,tailangle0,tailangle1,toptype,topangle=map(int,meta)
    leaves=[]
    y=0.
    for i,angle,cols,rows,tailangle in ((0,angle0,cols0,rows0,tailangle0),(1,angle1,cols1,rows1,tailangle1)):
        w,h=rects[i] if angle==0 else rects[i][::-1]
        if rows and cols:
            leaves.append((i,angle,cols,rows,0.,y))
            tx=cols*(w+GAP)
            th=rows*(h+GAP)-GAP
            tw=width-tx
            other=1-i
            ow,oh=rects[other] if tailangle==0 else rects[other][::-1]
            tc=max(0,int((max(0.,tw)+GAP+1e-9)/(ow+GAP)))
            tr=max(0,int((max(0.,th)+GAP+1e-9)/(oh+GAP)))
            if tc and tr:
                leaves.append((other,tailangle,tc,tr,tx,y))
        y+=rows*(h+GAP)
    if toptype>=0:
        w,h=rects[toptype] if topangle==0 else rects[toptype][::-1]
        cols=max(0,int((width+GAP+1e-9)/(w+GAP)))
        rows=max(0,int((max(0.,height-y)+GAP+1e-9)/(h+GAP)))
        if cols and rows:
            leaves.append((toptype,topangle,cols,rows,0.,y))
    return leaves


def _emit(data,rects,plan,kits,api,deadline):
    swapped,cut,lmeta,rmeta=plan
    length=float(data['W'] if swapped else data['L'])
    height=float(data['L'] if swapped else data['W'])
    needed=[kits*int(p['quantity']) for p in data['pieces']]
    out=[]
    offsets={}
    for origin,width,meta in ((0.,cut,lmeta),(cut+GAP,length-cut-GAP,rmeta)):
        for i,angle,cols,rows,x,y in _leaves(width,height,rects,meta):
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
                    xx=origin+x+col*(w+GAP)
                    yy=y+row*(h+GAP)
                    bx,by=(float(data['L'])-yy-h,xx) if swapped else (xx,yy)
                    out.append({'item_id':i,'transformation':{'rotation':rotation,'translation':[float(bx-mins[0]),float(by-mins[1])]}})
                    needed[i]-=1
    return out if not any(needed) else None


def search(data,blocks,items,target,deadline,seed,api,log,extras=None):
    start=time.perf_counter()
    deadline=min(deadline,start+27.)
    log.update(ran=True,reason='no_candidate',tail_splits=0)
    rdlog={}
    incumbent=RD.search(data,blocks,items,target,min(deadline,start+14.),seed,api,rdlog,extras)
    log['RD']=rdlog
    best_n=int(rdlog.get('kits',0)) if incumbent is not None else 0
    log['kits']=best_n
    rects=R._rectangles(data)
    if not rects or len(rects)!=2 or time.perf_counter()>=deadline-.1:
        log['reason']='retained_RD' if incumbent is not None else 'unsupported_or_deadline'
        return incumbent
    quantities=[int(p['quantity']) for p in data['pieces']]
    upper=int(float(data['L'])*float(data['W'])/sum(w*h*q for (w,h),q in zip(rects,quantities))+1e-9)
    best_plan=None
    end=deadline-min(1.5,max(.05,(deadline-start)*.08))
    first_end=time.perf_counter()+max(0.,end-time.perf_counter())*.48
    for swapped in (False,True):
        length=float(data['W'] if swapped else data['L'])
        height=float(data['L'] if swapped else data['W'])
        family_end=first_end if not swapped else end
        for cut in _split_positions(length,rects):
            if time.perf_counter()>=family_end or best_n>=upper:
                break
            lc,lm=_frontier(cut,height,rects)
            rc,rm=_frontier(length-cut-GAP,height,rects)
            n,pair=RD._pair(lc,rc,quantities)
            log['tail_splits']+=1
            if n>best_n:
                best_n=n
                best_plan=(swapped,cut,lm[pair[0]],rm[pair[1]])
        if best_n>=upper:
            break
    if best_plan is not None and best_n>=target:
        out=_emit(data,rects,best_plan,best_n,api,deadline)
        if out is not None:
            log.update(reason='tail_mosaic',kits=best_n,gap=GAP,area_bound=upper)
            return out
    log.update(reason='retained_RD' if incumbent is not None else 'below_target',kits=int(rdlog.get('kits',0)) if incumbent is not None else 0,area_bound=upper)
    return incumbent
