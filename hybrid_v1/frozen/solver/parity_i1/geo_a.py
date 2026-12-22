"""Quota-balanced homogeneous strips on a finite sheet (experimental)."""
import math
import time
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

GAP = 1.0002


class _Timeout(Exception):
    pass


def search(data, incumbent, deadline, seed, api, log, interlock=None):
    start = time.perf_counter()
    end = min(deadline, start + 5.0)
    log.update(ran=True, kits=0, strip_options=0, method='homogeneous_strip_dp')
    best = None
    best_n = int(incumbent)

    def check():
        if time.perf_counter() >= end:
            raise _Timeout()

    def item(i, a, x, y):
        return dict(item_id=i, transformation=dict(rotation=float(a), translation=[float(x), float(y)]))

    try:
        pieces = data['pieces']
        if not pieces or any('radius' in p or int(p['quantity']) <= 0 for p in pieces):
            return None
        shapes = [Polygon(p['vertices']) for p in pieces]
        if any(not p.is_valid or p.area <= 0 for p in shapes):
            return None
        quantities = [int(p['quantity']) for p in pieces]
        upper = min(20000, int(float(data['L']) * float(data['W']) /
                               sum(g.area*q for g,q in zip(shapes, quantities))))
        if upper <= best_n:
            return None

        # Minimal safe horizontal shift, with a known feasible upper endpoint.
        def contact(a, b):
            lo = 0.0
            hi = a.bounds[2] - b.bounds[0] + GAP
            for _ in range(22):
                check()
                mid = (lo + hi) * .5
                if a.distance(affinity.translate(b, xoff=mid)) >= GAP:
                    hi = mid
                else:
                    lo = mid
            return hi + 1e-7

        # All neighboring images whose bounding boxes could approach are checked.
        def periodic(g, pitch):
            width = g.bounds[2] - g.bounds[0]
            for k in range(1, int(math.ceil((width + GAP) / pitch)) + 1):
                check()
                if g.distance(affinity.translate(g, xoff=k*pitch)) < GAP:
                    return False
            return True

        for swapped in (False, True):
            check()
            run = float(data['W'] if swapped else data['L'])
            cross = float(data['L'] if swapped else data['W'])
            all_options = []
            for i, g in enumerate(shapes):
                options = []
                angles = [0., 90.]
                vertices = pieces[i]['vertices']
                # Edge-aligned orientations are generic and improve slender shapes.
                for j in range(len(vertices)):
                    a,b = vertices[j-1],vertices[j]
                    angle = (-math.degrees(math.atan2(b[1]-a[1], b[0]-a[0]))) % 180
                    if all(abs((angle-v+90)%180-90) > .01 for v in angles):
                        angles.append(angle)
                    if len(angles) >= 6:
                        break
                for angle in angles:
                    check()
                    # Use the exact production transformation convention.
                    p = Polygon(api.core.transform(pieces[i]['vertices'], angle, [0.,0.]))
                    x,y,X,Y = p.bounds
                    p = affinity.translate(p, -x, -y)
                    w,h = X-x,Y-y
                    if h > cross or w > run:
                        continue
                    motifs = [([(angle,-x,-y)], p)]
                    # A 180-degree partner exposes complementary slanted boundaries.
                    q = Polygon(api.core.transform(pieces[i]['vertices'], angle+180, [0.,0.]))
                    u,v,U,V = q.bounds
                    q = affinity.translate(q,-u,-v)
                    if interlock and angle in (0.,90.):
                        extra=interlock(p,q,x,y,u,v,angle,run,cross,check)
                        options.extend(extra)
                        log["contacts"]=log.get("contacts",0)+len(extra)
                    dx = contact(p,q)
                    pair = unary_union([p,affinity.translate(q,xoff=dx)])
                    motifs.append(([(angle,-x,-y),(angle+180,dx-u,-v)],pair))
                    for poses, motif in motifs:
                        check()
                        mw = motif.bounds[2]
                        if mw > run:
                            continue
                        pitch = contact(motif,motif)
                        if not periodic(motif,pitch):
                            pitch = mw + GAP
                        reps = 1 + int(math.floor((run-mw)/pitch))
                        capacity = reps*len(poses)
                        options.append(dict(cap=capacity, cost=h+GAP, h=h,
                                            poses=poses, pitch=pitch, reps=reps))
                # Discard dominated strip options before quota optimization.
                options.sort(key=lambda o:(o['cost'],-o['cap']))
                kept=[]
                max_cap=0
                for o in options:
                    if o['cap'] > max_cap:
                        kept.append(o)
                        max_cap=o['cap']
                if not kept:
                    all_options=[]
                    break
                all_options.append(kept)
                log['strip_options'] += len(kept)
            if len(all_options) != len(pieces):
                continue
            # Per-type unbounded covering DP; adding GAP to each strip permits
            # global summation, with the final trailing GAP removed exactly.
            dps=[[0.] for _ in pieces]
            choices=[[-1] for _ in pieces]
            def fit(n):
                total=0.
                for i,opts in enumerate(all_options):
                    required=n*quantities[i]
                    dp=dps[i]; chosen=choices[i]
                    while len(dp) <= required:
                        if len(dp)%64 == 0:
                            check()
                        k=len(dp)
                        val,idx=min((o['cost']+dp[max(0,k-o['cap'])], j)
                                    for j,o in enumerate(opts))
                        dp.append(val); chosen.append(idx)
                    total += dp[required]
                    if total > cross+GAP+1e-9:
                        return False
                return True
            low=best_n
            high=upper
            while low < high:
                check()
                mid=(low+high+1)//2
                if fit(mid):
                    low=mid
                else:
                    high=mid-1
            if low <= best_n or not fit(low):
                continue
            result=[]
            yoff=0.
            for i,opts in enumerate(all_options):
                need=low*quantities[i]
                while need > 0:
                    check()
                    opt=opts[choices[i][need]]
                    take=min(need,opt['cap'])
                    for j in range(take):
                        if j%64 == 0:
                            check()
                        a,x,y=opt['poses'][j%len(opt['poses'])]
                        x += (j//len(opt['poses']))*opt['pitch']
                        y += yoff
                        # Rotate the entire local sheet +90, then translate it.
                        if swapped:
                            result.append(item(i,a+90,cross-y,x))
                        else:
                            result.append(item(i,a,x,y))
                    need -= take
                    yoff += opt['cost']
            best=result
            best_n=low
            log.update(kits=low, strips_span=yoff-GAP, swapped=swapped)
    except _Timeout:
        log['timed_out']=True
    finally:
        log['elapsed_s']=round(time.perf_counter()-start,6)
    return best
