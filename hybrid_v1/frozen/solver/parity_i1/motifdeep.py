"""Retain M, then search mixed whole-kit cells and sheared periodic lattices.

Only original rigid polygon geometry is used. No benchmark identifiers, solver
processes, generated training data, or changes to baseline M.
"""
import copy
import math
import time
from collections import Counter

from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union
try:
    from . import motif as base
except ImportError:
    import motif as base

GAP=1.027


def _cell(data,items,api):
    geoms=[]
    for it in items:
        t=it['transformation']
        geoms.append(Polygon(api.core.transform(data['pieces'][it['item_id']]['vertices'],t['rotation'],t['translation'])))
    g=unary_union(geoms)
    x0,y0,x1,y1=g.bounds
    cx,cy=(x0+x1)/2,(y0+y1)/2
    out=copy.deepcopy(items)
    for it in out:
        tr=it['transformation']['translation']
        tr[0]-=cx;tr[1]-=cy
    return dict(g=affinity.translate(g,-cx,-cy),parts=out,w=x1-x0,h=y1-y0,
                angle=0.,tx=0.,ty=0.)


def _rotate(cell,angle):
    a=math.radians(angle);c,s=math.cos(a),math.sin(a)
    parts=copy.deepcopy(cell['parts'])
    for it in parts:
        tr=it['transformation'];x,y=tr['translation']
        tr['translation']=[c*x-s*y,s*x+c*y]
        tr['rotation']+=angle
    g=affinity.rotate(cell['g'],angle,origin=(0,0))
    x0,y0,x1,y1=g.bounds;cx,cy=(x0+x1)/2,(y0+y1)/2
    for it in parts:
        tr=it['transformation']['translation'];tr[0]-=cx;tr[1]-=cy
    return dict(g=affinity.translate(g,-cx,-cy),parts=parts,w=x1-x0,h=y1-y0,angle=angle,tx=0.,ty=0.)


def _kit(data,api,end,mode,log):
    """Greedy heterogeneous interlocking, with two compactness objectives."""
    order=[i for i,p in enumerate(data['pieces']) for _ in range(int(p['quantity']))]
    order.sort(key=lambda i:-Polygon(data['pieces'][i]['vertices']).area)
    if mode%2:
        order.reverse()
    placed=[];geom=None
    for i in order:
        base._check(end)
        winner=None
        for angle in (0.,90.,180.,270.):
            v=base._oriented(data['pieces'][i],angle,api)
            if v['h']>data['W']:
                continue
            if geom is None:
                dx,dy=0.,0.
                candidate=v['g']
                score=(candidate.area, v['w'])
                if winner is None or score<winner[0]:
                    winner=(score,dict(item_id=i,transformation=dict(rotation=angle,translation=[v['tx'],v['ty']])),candidate)
                continue
            x0,y0,x1,y1=geom.bounds
            cy=(y0+y1)/2
            for frac in (0.,-.25,.25,-.5,.5):
                dy=cy+frac*(y1-y0+v['h'])
                high=x1+v['w']/2+GAP+1e-4
                low=max(x0-v['w']/2,high-(x1-x0+v['w']))
                def valid(dx):
                    log['deep_distance_tests']+=1
                    return geom.distance(affinity.translate(v['g'],dx,dy))>=GAP
                dx=base._contact(valid,high,low,end)
                if dx is None:
                    continue
                moved=affinity.translate(v['g'],dx,dy)
                bx0,by0,bx1,by1=moved.bounds
                w=max(x1,bx1)-min(x0,bx0);h=max(y1,by1)-min(y0,by0)
                if h>data['W']+1e-8:
                    continue
                # Different objectives preserve both compact and flat cells.
                score=(w*h if mode<2 else w*(h**.35),w)
                if winner is None or score<winner[0]:
                    winner=(score,dict(item_id=i,transformation=dict(rotation=angle,translation=[dx+v['tx'],dy+v['ty']])),moved)
        if winner is None:
            return None
        placed.append(winner[1])
        geom=winner[2] if geom is None else unary_union([geom,winner[2]])
    return _cell(data,placed,api)


def _fixed_rows(cell,rows,frac,height,end,log):
    """Optimize horizontal pitch for an exact row count and cumulative shear.

    Unlike M, the shift accumulates across every row and pitch is allowed to
    increase to gain a complete extra row within the sheet height.
    """
    if cell['h']>height+1e-9 or rows<1:
        return None
    dy=(height-cell['h'])/(rows-1) if rows>1 else height+GAP
    if dy<=1e-8:
        return None
    w,h,g=cell['w'],cell['h'],cell['g']
    def valid(pitch):
        base._check(end)
        for ky in range(0,min(rows,1+int(math.ceil((h+GAP)/dy)))):
            y=ky*dy
            shift=(ky*frac*pitch)%pitch
            nx=1+int(math.ceil((w+GAP)/pitch))
            for kx in range(-nx,nx+1):
                if ky==0 and kx<=0:
                    continue
                x=kx*pitch+shift
                if abs(x)>=w+GAP or y>=h+GAP:
                    continue
                base._check(end)
                log['deep_distance_tests']+=1
                if g.distance(affinity.translate(g,x,y))<GAP:
                    return False
        return True
    high=(w+GAP+1e-4)*2.1
    # Same-row contact gives a meaningful lower bound; all neighbors are checked.
    pitch=base._contact(valid,high,max((w+GAP)*.20,.001),end)
    if pitch is None:
        return None
    # Contact refinement returns safe+epsilon; explicitly retest after shear moves.
    if not valid(pitch):
        return None
    rr=[]
    for r in range(rows):
        phase=w/2+(r*frac*pitch)%pitch
        x=phase+math.ceil((w/2-phase)/pitch-1e-10)*pitch
        rr.append(dict(v=cell,x=x,y=h/2+r*dy,first=x+w/2))
    return dict(rows=rr,pitch=pitch,dy=dy,stagger=frac*pitch,angles=[cell['angle']])


def _expand(motif,count):
    copies=base._emit(motif,0,count,0.)
    out=[]
    for it in copies:
        dx,dy=it['transformation']['translation']
        for part in motif['rows'][0]['v']['parts']:
            p=copy.deepcopy(part)
            tr=p['transformation']['translation'];tr[0]+=dx;tr[1]+=dy
            out.append(p)
    return out


def search(data,blocks,items,target,deadline,seed,api,log,extras=None):
    start=time.perf_counter();deadline=min(deadline,start+23.75)
    mlog={}
    # Run baseline unchanged with its full native budget; retain it on every path.
    best=base.search(data,blocks,items,target,min(deadline,start+12.),seed,api,mlog,extras)
    log.update(ran=mlog.get('ran',False),reason='baseline_retained' if best else 'no_candidate',baseline=mlog,
               deep_motifs=0,deep_distance_tests=0)
    best_n=int(mlog.get('kits',target)) if best else 0
    best_len=float(mlog.get('length',float('inf')))
    best_fit=best is not None and best_len<=data['L']+1e-7
    pieces=data['pieces']
    log.update(kits=best_n,length=best_len)
    if any('radius' in p for p in pieces) or not pieces or len(pieces)>8:
        return best
    if not mlog.get('ran'):
        polygons=[Polygon(p['vertices']) for p in pieces]
        if any(not g.is_valid or g.area<=0 for g in polygons):
            return best
        if not any(len(p['vertices'])>=6 and g.area/g.convex_hull.area<.9 for p,g in zip(pieces,polygons)):
            return best
        log['ran']=True
    end=deadline-min(1.25,max(.15,(deadline-time.perf_counter())*.15))
    units=sum(int(p['quantity']) for p in pieces)
    if (units>10 and len(pieces)>1) or time.perf_counter()>=end:
        log['reason']='baseline_retained_large_kit' if best else 'large_kit'
        return best
    templates=[]
    if len(pieces)==1:
        v=_cell(data,[dict(item_id=0,transformation=dict(rotation=0.,translation=[0.,0.]))],api)
        templates.append((v,int(pieces[0]['quantity'])))
    else:
        # Incumbent whole-kit subset supplies a practically useful mixed motif.
        for seq in [items or []]+[b.get('items',[]) for b in blocks if b.get('k')==1]:
            need=Counter({i:int(p['quantity']) for i,p in enumerate(pieces)})
            selected=[]
            for it in seq:
                i=int(it['item_id'])
                if need[i]>0:
                    selected.append(copy.deepcopy(it));need[i]-=1
            if selected and not any(need.values()):
                templates.append((_cell(data,selected,api),1))
                break
    trials=[]
    try:
        if len(pieces)>1:
            for mode in (0,2):
                # Leave most remaining time for periodic searches.
                try:
                    kit=_kit(data,api,min(end,time.perf_counter()+1.35),mode,log)
                except base.Budget:
                    kit=None
                if kit is not None:
                    templates.append((kit,1))
        orientations=[0.,90.,45.,135.,15.,30.,60.,75.,105.,120.,150.,165.]
        # Fair coverage: every template receives early orientations before refinement.
        for ai,angle in enumerate(orientations):
            for cell,per_kit in templates:
                base._check(end)
                v=_rotate(cell,angle)
                if v['h']>data['W']:
                    continue
                basic=max(1,int((data['W']+GAP)/(v['h']+GAP)))
                row_counts=list(dict.fromkeys([basic,basic+1,basic+2,max(1,basic-1),basic+3,basic+4]))
                for rows in row_counts:
                    if rows>128 or (rows>1 and (data['W']-v['h'])/(rows-1)<v['h']*.17):
                        continue
                    for frac in (.5,1/3,2/3,.25,.75,0.):
                        base._check(end)
                        m=_fixed_rows(v,rows,frac,float(data['W']),end,log)
                        if m is None:
                            continue
                        log['deep_motifs']+=1
                        capacity=base._capacity(m,float(data['L']))
                        n=capacity//per_kit
                        fit=n>=target
                        n=n if fit else target
                        count=n*per_kit
                        if count*len(cell['parts'])>20000:
                            continue
                        length=base._length(m,count)
                        score=(1 if fit else 0,n if fit else 0,-length)
                        baseline_score=(1 if best_fit else 0,best_n if best_fit else 0,-best_len)
                        if score>baseline_score:
                            trials.append((score,m,count,n))
                            trials.sort(key=lambda t:t[0],reverse=True)
                            trials=trials[:5]
    except base.Budget:
        pass
    except (ValueError,ArithmeticError) as exc:
        log['deep_error']=str(exc)
    for score,m,count,n in trials:
        try:
            base._check(deadline)
            out=_expand(m,count)
            length=base._validate(data,out,n,api,deadline)
            if length is None or (n>target and length>data['L']+1e-7):
                continue
            fit=length<=data['L']+1e-7
            actual=(1 if fit else 0,n if fit else 0,-length)
            previous=(1 if best_fit else 0,best_n if best_fit else 0,-best_len)
            if actual>previous:
                best,best_n,best_len,best_fit=out,n,length,fit
                log['reason']='deep_improved'
                if extras is not None:
                    extras.append(copy.deepcopy(out[:min(len(out),32)]))
        except base.Budget:
            break
    log.update(kits=best_n,length=best_len,seconds=time.perf_counter()-start)
    return best
