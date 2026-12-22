"""Periodic concave-polygon motifs, using original geometry contact tests.

No solver invocation, Minkowski construction, instance identifiers or learned
parameters. Lattice candidates have alternating row orientations and row stagger.
Few-type instances are composed from homogeneous longitudinal bands.
"""
import copy
import heapq
import math
import time
from collections import Counter

from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

GAP = 1.026


class Budget(Exception):
    pass


def _check(end):
    if time.perf_counter() >= end:
        raise Budget()


def _contact(valid, high, low, end):
    """First-contact feasible branch, followed by local binary refinement.

    Nonmonotonic remote feasible pockets are intentionally not assumed feasible.
    Every returned spacing is explicitly tested on the original geometry.
    """
    if not valid(high):
        return None
    safe = high
    for step in range(1, 15):
        _check(end)
        x = high - (high-low)*step/14
        if valid(x):
            safe = x
            continue
        bad = x
        for _ in range(15):
            _check(end)
            mid = (safe+bad)/2
            if valid(mid):
                safe = mid
            else:
                bad = mid
        return safe + 1e-5
    return safe + 1e-5


def _oriented(piece, angle, api):
    g = Polygon(api.core.transform(piece['vertices'], angle, [0.,0.]))
    if not g.is_valid or g.is_empty or g.area <= 0:
        raise ValueError('invalid polygon')
    x0,y0,x1,y1 = g.bounds
    cx,cy = (x0+x1)/2,(y0+y1)/2
    return dict(g=affinity.translate(g,-cx,-cy), angle=float(angle),
                tx=-cx, ty=-cy, w=x1-x0, h=y1-y0)


def _rows(a,b,pitch,dy,stagger,height):
    out=[]
    y=a['h']/2
    r=0
    while y + (a if r%2==0 else b)['h']/2 <= height+1e-9:
        v=a if r%2==0 else b
        shift=a['w']/2 + (0. if r%2==0 else stagger)
        x=shift + math.ceil((v['w']/2-shift)/pitch-1e-10)*pitch
        # y starts at the actual first orientation's lower boundary.
        if y-v['h']/2 >= -1e-9:
            out.append(dict(v=v,x=x,y=y,first=x+v['w']/2))
        y += dy
        r += 1
        if r > 10000:
            raise ValueError('too many rows')
    return out


def _capacity(motif, length):
    p=motif['pitch']
    return sum(max(0,1+int(math.floor((length-r['first']+1e-9)/p))) for r in motif['rows'])


def _length(motif, count):
    if count <= 0:
        return 0.
    rows=motif['rows']
    if not rows:
        return float('inf')
    lo=0.
    hi=max(r['first'] for r in rows) + math.ceil(count/len(rows))*motif['pitch']
    for _ in range(35):
        mid=(lo+hi)/2
        if _capacity(motif,mid)>=count:
            hi=mid
        else:
            lo=mid
    return hi+1e-7


def _motif(a,b,stagger_frac,height,end,log):
    if max(a['h'],b['h']) > height+1e-9:
        return None
    def hvalid(x):
        for v in (a,b):
            for k in range(1,1+int(math.ceil((v['w']+GAP)/x))):
                _check(end)
                log['distance_tests'] += 1
                if v['g'].distance(affinity.translate(v['g'],xoff=k*x)) < GAP:
                    return False
        return True
    high=max(a['w'],b['w'])+GAP+1e-4
    pitch=_contact(hvalid,high,high*.22,end)
    if pitch is None:
        return None
    stagger=pitch*stagger_frac
    nx=min(12,2+int(math.ceil(max(a['w'],b['w'])/pitch)))
    rowa=unary_union([affinity.translate(a['g'],xoff=k*pitch) for k in range(-nx,nx+1)])
    rowb=unary_union([affinity.translate(b['g'],xoff=k*pitch) for k in range(-nx,nx+1)])
    maxh=max(a['h'],b['h'])
    def vvalid(dy):
        _check(end)
        for k in range(1,1+int(math.ceil((maxh+GAP)/dy))):
            _check(end)
            if k%2:
                pairs=((a['g'],rowb,stagger),(b['g'],rowa,-stagger))
            else:
                pairs=((a['g'],rowa,0.),(b['g'],rowb,0.))
            for fixed,row,offset in pairs:
                log['distance_tests'] += 1
                if fixed.distance(affinity.translate(row,xoff=offset,yoff=k*dy)) < GAP:
                    return False
        return True
    dy=_contact(vvalid,maxh+GAP+1e-4,(maxh+GAP)*.24,end)
    if dy is None:
        return None
    rows=_rows(a,b,pitch,dy,stagger,height)
    if not rows:
        return None
    return dict(rows=rows,pitch=pitch,dy=dy,stagger=stagger,angles=[a['angle'],b['angle']])


def _emit(motif,item_id,count,offset):
    heap=[]
    for i,r in enumerate(motif['rows']):
        heapq.heappush(heap,(r['first'],i,0))
    out=[]
    for _ in range(count):
        edge,i,col=heapq.heappop(heap)
        r=motif['rows'][i]; v=r['v']
        out.append(dict(item_id=item_id,transformation=dict(rotation=v['angle'],
                    translation=[float(offset+r['x']+col*motif['pitch']+v['tx']),float(r['y']+v['ty'])])))
        heapq.heappush(heap,(edge+motif['pitch'],i,col+1))
    return out


def _validate(data,items,kits,api,end):
    if Counter(it['item_id'] for it in items) != Counter({i:kits*int(p['quantity']) for i,p in enumerate(data['pieces'])}):
        return None
    gs=[]
    for it in items:
        _check(end)
        tr=it['transformation']
        g=Polygon(api.core.transform(data['pieces'][it['item_id']]['vertices'],tr['rotation'],tr['translation']))
        b=g.bounds
        if not g.is_valid or b[0]<-1e-7 or b[1]<-1e-7 or b[3]>data['W']+1e-7:
            return None
        gs.append((b,g))
    gs.sort(key=lambda x:x[0][0])
    active=[]
    for b,g in gs:
        _check(end)
        active=[(q,h) for q,h in active if q[2]+1.025>=b[0]]
        for q,h in active:
            if q[3]+1.025 < b[1] or b[3]+1.025 < q[1]:
                continue
            if g.distance(h)<1.025:
                return None
        active.append((b,g))
    return max((b[2] for b,g in gs),default=0.)


def search(data,blocks,items,target,deadline,seed,api,log,extras=None):
    """Maximize balanced kits; return target-only oversize if no fitting motif.

    Geometric eligibility: <=3 polygon types, at least one materially concave
    polygon with >=6 vertices. Trigger is independent of input names and IDs.
    """
    start=time.perf_counter(); deadline=min(deadline,start+12.)
    log.update(ran=False,reason='geometry_not_targeted',motifs=0,distance_tests=0)
    pieces=data['pieces']
    if target<1 or not pieces or len(pieces)>3 or any('radius' in p or int(p['quantity'])<=0 for p in pieces):
        return None
    try:
        base=[Polygon(p['vertices']) for p in pieces]
        if any(not g.is_valid or g.area<=0 for g in base):
            return None
        ratios=[g.area/g.convex_hull.area for g in base]
        if not any(len(p['vertices'])>=6 and ratio<.9 for p,ratio in zip(pieces,ratios)):
            return None
        log.update(ran=True,reason='no_motif',concavity=ratios)
        # Reserve explicit finite-output validation time.
        end=deadline-min(1.5,max(.15,(deadline-start)*.15))
        store=[[] for p in pieces]
        seeds=[set([0.,90.,45.,135.]) for p in pieces]
        for seq in [items or []]+[b.get('items',[]) for b in blocks]:
            for it in seq:
                seeds[it['item_id']].add(float(it['transformation']['rotation'])%180.)
        angles=[]
        turns=[]
        for i,p in enumerate(pieces):
            vs=p['vertices']; c=base[i].centroid
            radial=[math.hypot(x-c.x,y-c.y) for x,y in vs]
            peaks=sum(radial[j]>radial[j-1] and radial[j]>=radial[(j+1)%len(vs)] for j in range(len(vs)))
            half=180./peaks if peaks>=3 else 90.
            turns.append([0.,half,180.,90.])
            # Seed angles early, then a regular angular sweep and polygon edges.
            aa=[0.,90.,45.,135.]+sorted(seeds[i])+list(range(0,180,15))
            for j in range(min(16,len(vs))):
                dx=vs[(j+1)%len(vs)][0]-vs[j][0];dy=vs[(j+1)%len(vs)][1]-vs[j][1]
                aa.append((-math.degrees(math.atan2(dy,dx)))%180.)
            angles.append(list(dict.fromkeys(round(a%180.,5) for a in aa)))
        cache={}
        # Round-robin types ensures all bands receive an initial usable motif.
        schedules=[]
        for round_ in range(max(len(a) for a in angles)):
            for rel_index in range(4):
                for frac in (0.5,0.,0.25,0.75):
                    for i,p in enumerate(pieces):
                        if round_ < len(angles[i]):
                            schedules.append((i,angles[i][round_],turns[i][rel_index],frac))
        try:
            for i,angle,turn,frac in schedules:
                _check(end)
                def orient(a):
                    key=(i,round(a%360.,5))
                    if key not in cache:
                        cache[key]=_oriented(pieces[i],key[1],api)
                    return cache[key]
                motif=_motif(orient(angle),orient(angle+turn),frac,float(data['W']),end,log)
                if motif is None:
                    continue
                motif['score']=_length(motif,int(target)*int(pieces[i]['quantity']))
                store[i].append(motif)
                store[i].sort(key=lambda m:m['score'])
                store[i]=store[i][:12]
                log['motifs']+=1
        except Budget:
            pass
        if any(not s for s in store):
            log['reason']='insufficient_type_motifs'
            return None
        def plan(n):
            chosen=[min(store[i],key=lambda m:_length(m,n*int(p['quantity']))) for i,p in enumerate(pieces)]
            widths=[_length(m,n*int(p['quantity'])) for m,p in zip(chosen,pieces)]
            return sum(widths)+GAP*(len(pieces)-1),chosen,widths
        # Area bound is only a search cap; finite pattern construction decides fit.
        upper=max(int(target),int(float(data['L'])*float(data['W'])/sum(g.area*int(p['quantity']) for g,p in zip(base,pieces))))
        upper=min(upper,10000//max(1,sum(int(p['quantity']) for p in pieces)))
        n=int(target)
        target_length,chosen,widths=plan(n)
        if target_length<=data['L']:
            lo,hi=n,upper+1
            while lo+1<hi:
                _check(deadline)
                mid=(lo+hi)//2
                if plan(mid)[0]<=data['L']:
                    lo=mid
                else:
                    hi=mid
            n=lo
            _,chosen,widths=plan(n)
        out=[];offset=0.
        for i,(m,w,p) in enumerate(zip(chosen,widths,pieces)):
            part=_emit(m,i,n*int(p['quantity']),offset)
            out.extend(part)
            if extras is not None:
                extras.append(_emit(m,i,min(n*int(p['quantity']),24),0.))
            offset+=w+GAP
        length=_validate(data,out,n,api,deadline)
        if length is None or (n>target and length>data['L']+1e-7):
            log['reason']='finite_validation_failed'
            return None
        log.update(reason='complete' if length<=data['L'] else 'target_oversize',kits=n,length=length,
                   lattice=[dict(angles=m['angles'],pitch=m['pitch'],dy=m['dy'],stagger=m['stagger'],rows=len(m['rows'])) for m in chosen],seconds=time.perf_counter()-start)
        return out
    except Budget:
        log.update(reason='deadline',seconds=time.perf_counter()-start)
        return None
    except (ValueError,ArithmeticError) as exc:
        log.update(reason='geometry_rejected: '+str(exc),seconds=time.perf_counter()-start)
        return None
