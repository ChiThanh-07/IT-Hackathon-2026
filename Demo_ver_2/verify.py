"""Exact checker (shapely, double precision) following the contest rules."""
import json,sys,math,numpy as np
from shapely.geometry import Polygon,Point
from shapely import STRtree
EPS=1e-6;G=1.0
def check(inp,sol):
    d=json.load(open(inp));S=json.load(open(sol))['placements'];L,W=d['L'],d['W']
    types={p['id']:p for p in d['pieces']};errs=[];shapes=[];sets={}
    for k,pl in enumerate(S):
        p=types[pl['piece_id']];sets.setdefault(pl['set_id'],{}).setdefault(pl['piece_id'],0);sets[pl['set_id']][pl['piece_id']]+=1
        if 'radius' in p:
            c=pl['center'];r=p['radius'];shapes.append(Point(c).buffer(r,quad_segs=256))
            if c[0]-r<-EPS or c[0]+r>L+EPS or c[1]-r<-EPS or c[1]+r>W+EPS:errs.append(f"{k} out of fabric")
        else:
            P=np.array(p['vertices']);Q=np.array(pl['vertices'])
            if len(P)!=len(Q):errs.append(f"{k} vertex count");continue
            zp=P[:,0]+1j*P[:,1];zq=Q[:,0]+1j*Q[:,1];mp=zp.mean();mq=zq.mean()
            u=np.vdot(zp-mp,zq-mq);u=u/abs(u);fit=(zp-mp)*u+mq
            dev=np.abs(fit-zq).max()
            if dev>EPS:errs.append(f"{k} deformed dev={dev}")
            F=np.c_[fit.real,fit.imag];shapes.append(Polygon(F))
            if F[:,0].min()<-EPS or F[:,0].max()>L+EPS or F[:,1].min()<-EPS or F[:,1].max()>W+EPS:errs.append(f"{k} out of fabric")
    tree=STRtree(shapes);mind=1e9
    for i,s in enumerate(shapes):
        for j in tree.query(s.buffer(G+1e-3)):
            if j<=i:continue
            dd=s.distance(shapes[j]);mind=min(mind,dd)
            if dd<G-EPS:errs.append(f"gap {i}-{j} d={dd:.6f}")
    for sid,c in sets.items():
        for p in d['pieces']:
            if c.get(p['id'],0)!=p['quantity']:errs.append(f"set {sid} incomplete {p['id']}")
    Ab=sum(p['quantity']*(math.pi*p['radius']**2 if 'radius' in p else Polygon(p['vertices']).area) for p in d['pieces'])
    n=len(sets) if not errs else 0
    return dict(valid=not errs,n=n,WA=L*W-n*Ab,util=n*Ab/(L*W),min_gap=mind,errors=errs[:5])
if __name__=="__main__":print(check(sys.argv[1],sys.argv[2]))
