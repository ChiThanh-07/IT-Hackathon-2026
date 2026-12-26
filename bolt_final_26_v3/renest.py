"""Re-nest a marker after manual edits. Pin/angle indices are zero-based within it."""
from collections import Counter
import numpy as np
import shapely as sh
from check import MarkerChecker
from geometry import arrays,lib

def renest(data,placements,mode,locked=(),angles=None,sets=None,length=None,trials=12):
    chk=MarkerChecker(data)
    n=len(placements)
    angles=angles or {}
    locked=set(locked)
    if not n or not locked.union(angles).issubset(range(n)):
        raise ValueError('Invalid placement index')
    if angles and mode!='free':raise ValueError('Manual angles require free mode')
    if any(x not in (0,180) for x in angles.values()):raise ValueError('Expected 0 or 180')
    sizes={p['set_id']:p['size'] for p in placements}
    ids={k:i for i,k in enumerate(sizes)}
    ratio=tuple(Counter(sizes.values())[s] for s in chk.sizes)
    sid=np.array([ids[p['set_id']] for p in placements],np.int32)
    pinned=np.array([int(i in locked) for i in range(n)],np.int32)
    force=np.array([angles.get(i,-180)//180 for i in range(n)],np.int32)
    verts=[chk.templates[p['size'],p['piece_id']] for p in placements]
    nv,xy=arrays(verts)
    W=data['W']
    bands=256
    blocked=np.zeros((n,bands,2))
    y=np.linspace(0,W,bands+1)
    for i in locked:
        b=np.asarray(placements[i]['vertices'],float)
        if b.shape!=verts[i].shape or not np.isfinite(b).all():raise ValueError('Invalid pin')
        sign=int(np.ptp(b+verts[i],axis=0).max()<np.ptp(b-verts[i],axis=0).max())
        if force[i]>=0 and force[i]!=sign:raise ValueError('Angle conflicts with pinned position')
        if mode=='set':
            same=sid==sid[i]
            if np.any((force[same]>=0)&(force[same]!=sign)):raise ValueError('Inconsistent pinned set')
            force[same]=sign
        poly=sh.Polygon(b)
        x0,y0,x1,y1=poly.bounds
        strips=sh.box(x0-1,y[:-1],x1+1,y[1:])
        bounds=sh.bounds(sh.intersection(poly,strips))
        blocked[i]=np.nan_to_num(bounds[:,[0,2]])
    best=None
    cost=float('inf')
    def accept(points):
        nonlocal best,cost
        try:L=chk.validate_marker(points,ratio,mode,sets,length)
        except ValueError:return
        if L<cost:best,cost=points,L
    if not angles:accept(placements)
    for seed in range(trials):
        poses=np.zeros((n,3))
        lib().nest(n,W,bands,('fixed','set','free').index(mode),seed,
                   *(v.ctypes.data for v in (nv,xy,sid,poses,pinned,force,blocked)))
        trial=[p if i in locked else dict(p,vertices=(verts[i]*poses[i,0]+poses[i,1:]).round(9).tolist())
               for i,p in enumerate(placements)]
        accept(trial)
    if best is None:raise ValueError('No feasible re-nesting found for the given pins and limits')
    return best
