"""Retained motifdeep plus rigid same-type star pairs in periodic type bands."""
import copy
import math
import time

from shapely import affinity
from shapely.geometry import Polygon
try:
    from . import motif as base
    from . import motifdeep as deep
except ImportError:
    import motif as base
    import motifdeep as deep

GAP=1.028


def _tooth_turn(piece):
    g=Polygon(piece['vertices']);c=g.centroid
    v=piece['vertices']
    radii=[math.hypot(x-c.x,y-c.y) for x,y in v]
    peaks=sum(radii[i]>radii[i-1] and radii[i]>=radii[(i+1)%len(v)] for i in range(len(v)))
    return 180./peaks if peaks>=3 else 90.


def _pairs(data,i,api,end,log):
    """Rigid two-piece contacts without decomposition or Minkowski expansion."""
    a=base._oriented(data['pieces'][i],0.,api)
    candidates=[]
    turn=_tooth_turn(data['pieces'][i])
    try:
        for rel in dict.fromkeys([turn,180.,0.,90.,2*turn]):
            b=base._oriented(data['pieces'][i],rel,api)
            for frac in (0.,.20,-.20,.4,-.4,.6,-.6):
                base._check(end)
                dy=frac*max(a['h'],b['h'])
                high=(a['w']+b['w'])/2+GAP+1e-4
                def valid(dx):
                    log['pair_distance_tests']+=1
                    return a['g'].distance(affinity.translate(b['g'],dx,dy))>=GAP
                dx=base._contact(valid,high,0.,end)
                if dx is None:
                    continue
                parts=[dict(item_id=i,transformation=dict(rotation=0.,translation=[a['tx'],a['ty']])),
                       dict(item_id=i,transformation=dict(rotation=float(rel),translation=[dx+b['tx'],dy+b['ty']]))]
                cell=deep._cell(data,parts,api)
                if cell['h']>data['W'] and cell['w']>data['W']:
                    continue
                candidates.append(cell)
    except base.Budget:
        pass
    # Retain a range of aspect ratios, including flat and low-area pairs.
    output=[];seen=set()
    for key in (lambda c:c['w']*c['h'],lambda c:c['h'],lambda c:c['w']):
        for cell in sorted(candidates,key=key)[:4]:
            sig=(round(cell['w'],3),round(cell['h'],3))
            if sig not in seen:
                output.append(cell);seen.add(sig)
    return output


def _width(motif,demand):
    cell=motif['rows'][0]['v']
    count=math.ceil(demand/len(cell['parts']))
    full=base._length(motif,count)
    if len(cell['parts'])==2 and demand%2 and 'right_keep' in cell:
        # Drop the furthest-right member of the last pair. The preceding pair
        # remains intact, so its full right edge is the other possible maximum.
        prior=base._length(motif,count-1)
        full=max(prior,full-cell['w']/2+cell['right_keep'])
    return full


def _emit_type(data,motif,demand,api,offset):
    size=len(motif['rows'][0]['v']['parts'])
    out=deep._expand(motif,math.ceil(demand/size))
    if len(out)>demand:
        # A subset of an already separated periodic patch is still separated.
        def edge(it):
            t=it['transformation']
            pts=api.core.transform(data['pieces'][it['item_id']]['vertices'],t['rotation'],t['translation'])
            return max(float(v[0]) for v in pts)
        out=sorted(out,key=edge)[:demand]
    for it in out:
        it['transformation']['translation'][0]+=offset
    return out


def search(data,blocks,items,target,deadline,seed,api,log,extras=None):
    start=time.perf_counter();deadline=min(deadline,start+39.5)
    previous={}
    best=deep.search(data,blocks,items,target,min(deadline,start+23.75),seed,api,previous,extras)
    bn=int(previous.get('kits',target)) if best else 0
    bl=float(previous.get('length',float('inf')))
    bf=best is not None and bl<=data['L']+1e-7
    log.update(ran=previous.get('ran',False),reason='deep_retained' if best else 'no_candidate',
               previous=previous,kits=bn,length=bl,pairs=0,pair_distance_tests=0,deep_distance_tests=0,pair_motifs=0,distance_tests=0)
    pieces=data['pieces']
    if not pieces or len(pieces)>3 or any('radius' in p or not 6<=len(p['vertices'])<=80 or int(p['quantity'])<1 for p in pieces):
        return best
    gs=[Polygon(p['vertices']) for p in pieces]
    if any(not g.is_valid or g.area<=0 for g in gs) or not any(g.area/g.convex_hull.area<.78 for g in gs):
        return best
    log['ran']=True
    end=deadline-min(1.8,max(.20,(deadline-time.perf_counter())*.15))
    store=[[] for _ in pieces]
    def keep(i,m):
        if m is None:
            return
        m['score']=_width(m,target*int(pieces[i]['quantity']))
        store[i].append(m)
        store[i].sort(key=lambda c:c['score'])
        store[i]=store[i][:16]
        log['pair_motifs']+=1
    cells=[]
    try:
        # Seed every type before the larger pair search, so a partial search is useful.
        for i,p in enumerate(pieces):
            base._check(end)
            single=deep._cell(data,[dict(item_id=i,transformation=dict(rotation=0.,translation=[0.,0.]))],api)
            cells.append([single])
            for angle in (0.,90.):
                v=deep._rotate(single,angle)
                keep(i,base._motif(v,v,.5,float(data['W']),end,log))
        # Fair per-type pair creation with a local cap; preserve already built cells.
        for i in range(len(pieces)):
            try:
                pair=_pairs(data,i,api,min(end,time.perf_counter()+.8),log)
                cells[i]=pair+cells[i]
                log['pairs']+=len(pair)
            except base.Budget:
                pass
        # Interleave types, pair shapes and global angles for useful early coverage.
        angles=(0.,90.,45.,135.,15.,30.,60.,75.,105.,120.,150.,165.)
        maxcell=max(map(len,cells))
        for angle in angles:
            for ci in range(maxcell):
                for i in range(len(pieces)):
                    if ci>=len(cells[i]):
                        continue
                    base._check(end)
                    v=deep._rotate(cells[i][ci],angle)
                    if len(v['parts'])==2:
                        edges=[]
                        for part in v['parts']:
                            tr=part['transformation']
                            pts=api.core.transform(pieces[i]['vertices'],tr['rotation'],tr['translation'])
                            edges.append(max(float(xy[0]) for xy in pts))
                        v['right_keep']=min(edges)
                    if v['h']>data['W']:
                        continue
                    for frac in (.5,0.,.25,.75):
                        keep(i,base._motif(v,v,frac,float(data['W']),end,log))
                    basic=max(1,int((data['W']+GAP)/(v['h']+GAP)))
                    for rows in dict.fromkeys([basic+1,basic+2,basic]):
                        if rows>128 or (rows>1 and (data['W']-v['h'])/(rows-1)<v['h']*.18):
                            continue
                        for frac in (.5,1/3,2/3):
                            keep(i,deep._fixed_rows(v,rows,frac,float(data['W']),end,log))
    except base.Budget:
        pass
    except (ValueError,ArithmeticError) as exc:
        log['pair_error']=str(exc)
    if any(not s for s in store):
        return best
    def plan(n):
        chosen=[min(store[i],key=lambda m:_width(m,n*int(p['quantity']))) for i,p in enumerate(pieces)]
        widths=[_width(m,n*int(p['quantity'])) for m,p in zip(chosen,pieces)]
        return sum(widths)+GAP*(len(pieces)-1),chosen,widths
    try:
        n=int(target)
        length,chosen,widths=plan(n)
        if length<=data['L']:
            lo=n
            hi=max(n+1,1+int(data['L']*data['W']/sum(g.area*int(p['quantity']) for g,p in zip(gs,pieces))))
            hi=min(hi,1+20000//sum(int(p['quantity']) for p in pieces))
            while lo+1<hi:
                base._check(deadline)
                mid=(lo+hi)//2
                if plan(mid)[0]<=data['L']:
                    lo=mid
                else:
                    hi=mid
            n=lo;length,chosen,widths=plan(n)
        if (int(length<=data['L']),n if length<=data['L'] else 0,-length)<=(int(bf),bn if bf else 0,-bl):
            return best
        out=[];offset=0.
        for i,(m,w,p) in enumerate(zip(chosen,widths,pieces)):
            base._check(deadline)
            part=_emit_type(data,m,n*int(p['quantity']),api,offset)
            out.extend(part);offset+=w+GAP
        actual=base._validate(data,out,n,api,deadline)
        if actual is not None and (n==target or actual<=data['L']+1e-7):
            fit=actual<=data['L']+1e-7
            if (int(fit),n if fit else 0,-actual)>(int(bf),bn if bf else 0,-bl):
                best,bn,bl,bf=out,n,actual,fit
                log['reason']='pair_improved'
                log['chosen_pair_sizes']=[len(m['rows'][0]['v']['parts']) for m in chosen]
                if extras is not None:
                    extras.append(copy.deepcopy(out[:min(32,len(out))]))
    except base.Budget:
        pass
    log.update(kits=bn,length=bl,seconds=time.perf_counter()-start)
    return best
