"""Exact checker (shapely, double precision) following the contest rules."""
import json,sys,math,numpy as np
from shapely.geometry import Polygon,Point
from shapely import STRtree,box
EPS=1e-6;G=1.0
def check(inp,sol):
    return evaluate(json.loads(open(inp,encoding='utf-8-sig').read()),json.loads(open(sol,encoding='utf-8').read()))
def evaluate(d,solution):
    S=solution['placements'];L,W=d['L'],d['W']
    types={p['id']:p for p in d['pieces']};errs=[];shapes=[];radii=[];bounds=[];sets={}
    for k,pl in enumerate(S):
        p=types[pl['piece_id']];sets.setdefault(pl['set_id'],{}).setdefault(pl['piece_id'],0);sets[pl['set_id']][pl['piece_id']]+=1
        if 'radius' in p:
            c=pl['center'];r=p['radius'];r=float(r)
            if not all(map(math.isfinite,c)) or len(c)!=2: raise ValueError("invalid center")
            shapes.append(Point(c));radii.append(r);bounds.append((c[0]-r,c[1]-r,c[0]+r,c[1]+r))
            if c[0]-r<-EPS or c[0]+r>L+EPS or c[1]-r<-EPS or c[1]+r>W+EPS:errs.append(f"{k} out of fabric")
        else:
            P=np.array(p['vertices']);Q=np.array(pl['vertices'])
            if P.shape!=Q.shape or not np.isfinite(Q).all():errs.append(f"{k} vertex count");continue
            zp=P[:,0]+1j*P[:,1];zq=Q[:,0]+1j*Q[:,1];mp=zp.mean();mq=zq.mean()
            u=np.vdot(zp-mp,zq-mq);u=u/abs(u) if abs(u)>0 else 1;fit=(zp-mp)*u+mq
            dev=np.abs(fit-zq).max()
            if dev>EPS:errs.append(f"{k} deformed dev={dev}")
            F=np.c_[fit.real,fit.imag];shapes.append(Polygon(F));radii.append(0);bounds.append(shapes[-1].bounds)
            if F[:,0].min()<-EPS or F[:,0].max()>L+EPS or F[:,1].min()<-EPS or F[:,1].max()>W+EPS:errs.append(f"{k} out of fabric")
    mind=math.inf
    if shapes:
        import shapely
        b=np.asarray(bounds)
        tree=STRtree(box(*b.T))
        i,j=tree.query(box(*(b+np.array([-1.05,-1.05,1.05,1.05])).T))
        keep=i<j
        i,j=i[keep],j[keep]
        if len(i):
            g=np.array(shapes,dtype=object);r=np.array(radii)
            dd=shapely.distance(g[i],g[j])-r[i]-r[j]
            mind=float(dd.min())
            for z in np.flatnonzero(dd<G-EPS)[:5]:
                errs.append(f"gap {i[z]}-{j[z]} d={dd[z]:.9f}")
    if not math.isfinite(mind):mind=-1.
    for sid,c in sets.items():
        for p in d['pieces']:
            if c.get(p['id'],0)!=p['quantity']:errs.append(f"set {sid} incomplete {p['id']}")
    Ab=sum(p['quantity']*(math.pi*p['radius']**2 if 'radius' in p else Polygon(p['vertices']).area) for p in d['pieces'])
    n=len(sets) if not errs else 0
    return dict(valid=not errs,n=n,WA=L*W-n*Ab,util=n*Ab/(L*W),min_gap=mind,errors=errs[:5])
if __name__=="__main__":print(check(sys.argv[1],sys.argv[2]))
