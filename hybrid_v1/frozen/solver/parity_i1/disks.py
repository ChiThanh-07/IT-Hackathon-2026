"""D: complete-kit binary-circle packing with analytically interlocking rows.

Native Sparrow circle translation is its center (frozen M1.py's circle bounds
branches). All rotations are emitted as zero. Row proposals and final output
are certified with Euclidean center distances, not polygon approximations.
"""
from __future__ import annotations

from collections import Counter
import math
import time

import numpy as np
from scipy.spatial import cKDTree

GAP = 1.0251


class Budget(Exception):
    pass


def _check(deadline):
    if time.perf_counter() >= deadline:
        raise Budget()


def _species(data):
    groups={}
    for i,p in enumerate(data['pieces']):
        if 'radius' not in p:
            return None
        r=float(p['radius']); q=int(p['quantity'])
        if not math.isfinite(r) or r<=0 or q<0:
            return None
        if q:
            groups.setdefault(r,[]).append((i,q))
    if not groups or len(groups)>2:
        return None
    return [(r,sum(q for _,q in ids),ids) for r,ids in sorted(groups.items(),reverse=True)]


def _rows(length,species,deadline):
    rows=[]; seen=set()
    biggest=max(r for r,_,_ in species)
    def add(sequence,phase,pitch=None):
        _check(deadline)
        circles=[]; x=None; previous=None; k=0
        while True:
            t=sequence[k%len(sequence)]; r=species[t][0]
            if x is None:
                x=r+phase
            elif pitch is not None:
                x+=pitch
            else:
                x+=previous+r+GAP
            if x+r>length+1e-8:
                break
            circles.append((t,float(x),r)); previous=r; k+=1
            if k>10000:
                return
        if not circles:
            return
        # Include reflection to protect finite-edge capacities at opposite phases.
        for cc in (circles,[(t,float(length-x),r) for t,x,r in reversed(circles)]):
            key=tuple((t,round(x,7)) for t,x,r in cc)
            if key in seen:
                continue
            seen.add(key)
            counts=tuple(sum(t==j for t,_,_ in cc) for j in range(len(species)))
            bytype=[np.array([x for t,x,_ in cc if t==j]) for j in range(len(species))]
            rows.append(dict(circles=cc,counts=counts,radius=max(r for _,_,r in cc),bytype=bytype))
    for t,(r,_,_) in enumerate(species):
        # Sparse small rows matching large pitch can penetrate between large rows.
        pitches=list(dict.fromkeys([2*r+GAP,2*biggest+GAP]))
        for pitch in pitches:
            for phase in (0.,pitch/2,pitch/4,3*pitch/4):
                add([t],phase,pitch)
    if len(species)==2:
        p=species[0][0]+species[1][0]+GAP
        for seq in ([0,1],[1,0]):
            for phase in (0.,p/2,p):
                add(seq,phase)
    return rows


def _minimum_dx(a,b):
    if not len(a) or not len(b):
        return math.inf
    # Nearest pair on a line; exact without a quadratic distance matrix.
    a=np.sort(a); b=np.sort(b)
    k=np.searchsorted(b,a)
    left=np.abs(a-b[np.maximum(0,k-1)])
    right=np.abs(a-b[np.minimum(len(b)-1,k)])
    return float(np.minimum(left,right).min())


def _separations(rows,species,deadline):
    n=len(rows); matrix=np.zeros((n,n),dtype=float)
    for i,a in enumerate(rows):
        for j in range(i,n):
            _check(deadline)
            b=rows[j]; dy=0.
            for ta,(ra,_,_) in enumerate(species):
                for tb,(rb,_,_) in enumerate(species):
                    dx=_minimum_dx(a['bytype'][ta],b['bytype'][tb])
                    limit=ra+rb+GAP
                    if dx<limit:
                        dy=max(dy,math.sqrt(max(0.,limit*limit-dx*dx)))
            matrix[i,j]=matrix[j,i]=dy+1e-7
    return matrix


def _extend(path,kind,rows,matrix,height):
    row=rows[kind]; y=row['radius']
    # Exact constraints against ALL preceding rows, not only the adjacent row.
    for previous,py in reversed(path):
        if py+rows[previous]['radius']+row['radius']+GAP<y:
            continue
        y=max(y,py+float(matrix[previous,kind]))
    if y+row['radius']>height+1e-8:
        return None
    return float(y)


def _kits(counts,species):
    return min(int(counts[i])//int(s[1]) for i,s in enumerate(species))


def _beam(rows,species,matrix,height,deadline,log,beam_width=72):
    """Anytime row-sequence beam; multiple rankings retain count-balance diversity."""
    zero=(0,)*len(species)
    frontier=[(zero,[],0.)]
    best=(0,[],zero)
    # Nominal pure-row kit height guides only pruning, never feasibility.
    best_count=[max(row['counts'][i] for row in rows) for i in range(len(species))]
    density=1./sum((2*s[0]+GAP)*s[1]/max(1,best_count[i]) for i,s in enumerate(species))
    for layer in range(512):
        _check(deadline)
        candidates={}
        for counts,path,top in frontier:
            _check(deadline)
            for kind,row in enumerate(rows):
                y=_extend(path,kind,rows,matrix,height)
                if y is None:
                    continue
                cc=tuple(counts[i]+row['counts'][i] for i in range(len(species)))
                balanced=min(cc[i]/species[i][1] for i in range(len(species)))
                surplus=max(cc[i]/species[i][1] for i in range(len(species)))-balanced
                if surplus>max(best_count)*3:
                    continue
                newtop=y+row['radius']; newpath=path+[(kind,y)]
                key=(cc,kind)
                old=candidates.get(key)
                if old is None or newtop<old[2]:
                    candidates[key]=(cc,newpath,float(newtop))
                kits=_kits(cc,species)
                if kits>best[0]:
                    best=(kits,newpath,cc)
                    log['_anytime']=best
                    log['best_kits']=max(log.get('best_kits',0),int(kits))
                    log['improvements']=log.get('improvements',0)+1
        if not candidates:
            break
        pool=list(candidates.values())
        def metrics(state):
            cc,path,top=state
            low=min(cc[i]/species[i][1] for i in range(len(species)))
            high=max(cc[i]/species[i][1] for i in range(len(species)))
            return low,high,top
        # Optimistic remaining-height score and achieved density are complementary.
        rankings=[sorted(pool,key=lambda s: (-(metrics(s)[0]+(height-s[2])*density),s[2])),
                  sorted(pool,key=lambda s: (-metrics(s)[0]/max(1.,s[2]),metrics(s)[1]-metrics(s)[0],s[2])),
                  sorted(pool,key=lambda s: (metrics(s)[1]-metrics(s)[0],-metrics(s)[0],s[2]))]
        selected=[]; seen=set()
        quota=max(1,beam_width//3)
        for ranking in rankings:
            taken=0
            for state in ranking:
                key=(state[0],state[1][-1][0],round(state[2],7))
                if key in seen:
                    continue
                seen.add(key); selected.append(state); taken+=1
                if taken>=quota:
                    break
        frontier=selected
        log['layers']=max(log.get('layers',0),layer+1)
        log['beam_states']=log.get('beam_states',0)+len(pool)
    return best


def _emit(path,rows,species,kits,swapped):
    quotas=[]
    for _,_,ids in species:
        quotas.append([i for i,q in ids for _ in range(int(kits)*q)])
    used=[0]*len(species); result=[]
    for kind,y in path:
        for t,x,r in rows[kind]['circles']:
            if used[t]>=len(quotas[t]):
                continue
            item_id=quotas[t][used[t]]; used[t]+=1
            result.append({'item_id':int(item_id),'transformation':{
                'rotation':0.,'translation':[float(y if swapped else x),float(x if swapped else y)]}})
    return result


def _certify(data,items,kits,deadline):
    if not items or Counter(int(it['item_id']) for it in items)!=Counter({
        i:int(kits)*int(p['quantity']) for i,p in enumerate(data['pieces']) if int(p['quantity'])}):
        return False
    centers=[]; radii=[]
    for it in items:
        _check(deadline)
        x,y=map(float,it['transformation']['translation'])
        r=float(data['pieces'][int(it['item_id'])]['radius'])
        if not math.isfinite(x+y) or x-r < -1e-7 or y-r < -1e-7 or x+r>float(data['L'])+1e-7 or y+r>float(data['W'])+1e-7:
            return False
        centers.append((x,y)); radii.append(r)
    centers=np.asarray(centers); radii=np.asarray(radii)
    tree=cKDTree(centers)
    for i,center in enumerate(centers):
        _check(deadline)
        for j in tree.query_ball_point(center,radii[i]+float(radii.max())+GAP):
            if j<i and float(np.linalg.norm(center-centers[j]))+1e-8<radii[i]+radii[j]+GAP:
                return False
    return True


def search(data,blocks,items,target,deadline,seed,api,log,extras=None):
    start=time.perf_counter(); deadline=min(deadline,start+24.7)
    log.update(ran=True,reason='no_fit',best_kits=0,axes=0,beam_states=0,seed=int(seed))
    best=None; best_kits=0
    species=_species(data)
    if species is None:
        log['reason']='requires_one_or_two_circle_radii'; return None
    if any(2*r>min(float(data['L']),float(data['W']))+1e-8 for r,_,_ in species):
        log['reason']='unplaceable_radius'; return None
    area=sum(math.pi*r*r*q for r,q,_ in species)
    upper=int(float(data['L'])*float(data['W'])/area)
    log['area_upper']=int(upper)
    work_end=deadline-.35
    try:
        for swapped in (False,True):
            _check(work_end)
            length=float(data['W'] if swapped else data['L'])
            height=float(data['L'] if swapped else data['W'])
            rows=_rows(length,species,work_end)
            log['axes']+=1
            log.setdefault('row_variants',[]).append(len(rows))
            if not rows:
                continue
            matrix=_separations(rows,species,work_end)
            # Give both axes a chance, including matrix construction and certification.
            local_end=min(work_end,time.perf_counter()+max(.05,(work_end-time.perf_counter())/(1 if swapped else 2)))
            log.pop('_anytime',None)
            try:
                found=_beam(rows,species,matrix,height,local_end,log)
            except Budget:
                found=None
            # The beam publishes its best complete path even on a local deadline.
            if found is None:
                found=log.pop('_anytime',None)
            if found is not None:
                kits,path,_=found
                if kits>=target and kits>best_kits:
                    candidate=_emit(path,rows,species,kits,swapped)
                    if _certify(data,candidate,kits,deadline):
                        best,best_kits=candidate,int(kits)
                        log['chosen_axis']='y' if swapped else 'x'
            if best_kits>=upper:
                break
    except Budget:
        log['budget_exhausted']=True
    log.pop('_anytime',None)
    log.update(reason='fit' if best is not None else 'no_fit',count=int(best_kits),elapsed_s=float(time.perf_counter()-start))
    if best is not None and extras is not None:
        extras.append(best)
    return best

