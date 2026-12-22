"""Bounded angular/contact-row continuation; no changes to incumbent or solver."""
import importlib.util
import math
from pathlib import Path
import time
from collections import Counter

import numpy as np
from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

GAP = 1.0005


def _module(name):
    path = Path(__file__).resolve().parents[1] / 'geo53' / (name + '.py')
    if not path.is_file():return __import__(name)
    spec = importlib.util.spec_from_file_location('_angular_' + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _options(api, end):
    def options(p, q, x, y, u, v, angle, run, cross, check):
        # Angular phases follow radial extrema and actual edge directions.
        verts = np.asarray(p.exterior.coords[:-1])
        center = np.asarray(p.centroid.coords[0])
        radii = np.linalg.norm(verts-center, axis=1)
        phases = [180., 0.]
        if len(verts) >= 6 and radii.max() > radii.min()*1.08:
            tips = np.flatnonzero((radii >= np.roll(radii,1)) & (radii >= np.roll(radii,-1)))
            if len(tips) >= 3:
                phases.insert(0, 180./len(tips))
        edges = np.diff(np.vstack([verts,verts[:1]]), axis=0)
        ranked = np.argsort(-np.linalg.norm(edges,axis=1))[:3]
        for j in ranked:
            phases.append((180.-2*math.degrees(math.atan2(edges[j,1],edges[j,0]))) % 360.)
        phases = list(dict.fromkeys(round(a,6) for a in phases))[:5]
        out = []
        w,h = p.bounds[2:]
        if p.area > .98*w*h:
            return out
        for delta in phases:
            check()
            raw = Polygon(api.core.transform(list(p.exterior.coords[:-1]),delta,[0.,0.]))
            bx,by,bX,bY = raw.bounds
            partner = affinity.translate(raw,-bx,-by)
            qw,qh=bX-bx,bY-by
            pitch=max(w,qw)+GAP
            if max(w,qw)>run or max(h,qh)>cross:
                continue
            origin=api.core.transform([[x,y]],delta,[0.,0.])[0]
            # Nearby periodic images are enough because pitch exceeds both widths.
            floor=unary_union([affinity.translate(p,k*pitch,0) for k in (-1,0,1,2)])
            phases_x=[0.,pitch*.5]
            px=np.unique(verts[:,0])
            qx=np.unique(np.asarray(partner.exterior.coords)[:,0])
            for t in np.linspace(0,len(px)-1,min(3,len(px))).astype(int):
                phases_x.append(float((px[t]-qx[t%len(qx)])%pitch))
            for dx in dict.fromkeys(round(z,7) for z in phases_x):
                check()
                if time.perf_counter()>=end:
                    return out
                if max(w,dx+qw)>run:
                    continue
                dy=h+GAP
                # Conservative advancement cannot jump through a disconnected
                # forbidden interval, unlike monotonic binary contact searches.
                for _ in range(36):
                    check()
                    g=affinity.translate(partner,dx,dy)
                    clearance=floor.distance(g)-GAP
                    if clearance<=2e-6 or dy<=0:
                        break
                    dy=max(0.,dy-max(0.,clearance)*.999)
                g=affinity.translate(partner,dx,dy)
                if floor.distance(g)<GAP-1e-8:
                    continue
                height=max(h,dy+qh)
                if height>cross or height>=h+qh+GAP-.001:
                    continue
                span=max(w,dx+qw)
                reps=1+int(math.floor((run-span)/pitch))
                out.append(dict(cap=2*reps,cost=height+GAP,h=height,
                    poses=[(angle,-x,-y),(angle+delta,dx-origin[0]-bx,dy-origin[1]-by)],
                    pitch=pitch,reps=reps))
        return out
    return options


def _output(data, items, n, api, end):
    counts=Counter(it['item_id'] for it in items)
    if any(counts[i]!=n*int(p['quantity']) for i,p in enumerate(data['pieces'])):
        return None
    out=[]; geoms=[]; bounds=[]; radii=[]; seen=Counter()
    for it in items:
        if time.perf_counter()>=end:
            return None
        i=it['item_id']; p=data['pieces'][i]; t=it['transformation']
        row=dict(piece_id=str(p['id']),set_id=seen[i]//int(p['quantity']))
        seen[i]+=1
        if 'radius' in p:
            xy=list(map(float,t['translation'])); r=float(p['radius'])
            row['center']=xy; g=Point(xy); b=(xy[0]-r,xy[1]-r,xy[0]+r,xy[1]+r)
        else:
            vv=api.core.transform(p['vertices'],t['rotation'],t['translation'])
            row['vertices']=[[float(x),float(y)] for x,y in vv]
            g=Polygon(vv); r=0.; b=g.bounds
            if not g.is_valid:
                return None
        if b[0]<-1e-8 or b[1]<-1e-8 or b[2]>float(data['L'])+1e-8 or b[3]>float(data['W'])+1e-8:
            return None
        out.append(row); geoms.append(g); bounds.append(b); radii.append(r)
    bounds=np.asarray(bounds)
    for i,g in enumerate(geoms):
        if time.perf_counter()>=end:
            return None
        b=bounds[i]
        ids=np.flatnonzero((bounds[:,0]<b[2]+GAP)&(bounds[:,2]>b[0]-GAP)&
                           (bounds[:,1]<b[3]+GAP)&(bounds[:,3]>b[1]-GAP))
        for j in ids:
            if j>i and g.distance(geoms[j])-radii[i]-radii[j]<1.0001:
                return None
    return {'placements':out}


def search(data, doc, n, deadline, seed, api, log):
    start=time.perf_counter(); log.update(method='angular_contact_rows',ran=True,kits=n)
    if deadline-start<.15:
        return None
    rounds=_module('rounds'); strips=_module('geo_a')
    proxy=rounds.outer(data)
    # Reserve time for exact original-geometry acceptance, including disks.
    end=deadline-min(.6,max(.1,(deadline-start)*.12))
    detail={}; log['strips']=detail
    if all('radius' in p for p in data['pieces']):
        items=rounds.pack(data,n,end,detail)
    else:
        items=strips.search(proxy,n,end,seed,api,detail,interlock=_options(api,end))
    ans=None
    if items:
        count=Counter(it['item_id'] for it in items)
        kits=min(count[i]//int(p['quantity']) for i,p in enumerate(data['pieces']))
        if kits>n:
            ans=_output(data,items,kits,api,deadline)
            if ans is not None:
                log['kits']=kits
    log.update(elapsed_s=time.perf_counter()-start,accepted=ans is not None)
    return ans
