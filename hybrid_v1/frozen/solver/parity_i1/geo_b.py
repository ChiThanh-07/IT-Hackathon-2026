"""Contact-event strip construction with geometric residual filling."""
import math
import time
from collections import Counter
from shapely.geometry import Polygon, box
from shapely import affinity
from shapely.ops import unary_union

GAP = 1.035

def search(data, incumbent, deadline, seed, api, log):
    def alive():
        return time.perf_counter() < deadline
    def item(i,a,x,y):
        return {'item_id':i,'transformation':{'rotation':float(a),'translation':[float(x),float(y)]}}
    def geom(i,a):
        g=Polygon(api.core.transform(data['pieces'][i]['vertices'],a,[0,0]))
        x,y,_,_=g.bounds
        return affinity.translate(g,-x,-y),x,y
    def near(a,b):
        x,y,X,Y=a.bounds; u,v,U,V=b.bounds
        return not (X+GAP<u or U+GAP<x or Y+GAP<v or V+GAP<y)
    bounds_cache = {}
    def valid(g,gs):
        x,y,X,Y=g.bounds
        for h in gs:
            key=id(h)
            entry=bounds_cache.get(key)
            if entry is None or entry[0] is not h:
                entry=(h,h.bounds); bounds_cache[key]=entry
            u,v,U,V=entry[1]
            if X+GAP<u or U+GAP<x or Y+GAP<v or V+GAP<y: continue
            if g.distance(h)<GAP-1e-7:return False
        return True
    L,W=float(data['L']),float(data['W'])
    pieces=data['pieces']
    concave=[i for i,p in enumerate(pieces) if Polygon(p['vertices']).area < Polygon(p['vertices']).convex_hull.area-1e-6]
    rectangular=[i for i,p in enumerate(pieces) if abs(Polygon(p['vertices']).area-Polygon(p['vertices']).envelope.area)<1e-6]
    if len(concave)!=1 or len(rectangular)!=len(pieces)-1:
        from interlock import mixed
        return mixed(data,incumbent,deadline,seed,api,log)
    ci=concave[0]; best=None; bestn=incumbent
    # Both sheet directions use the same horizontal contact construction.
    for turn in (0,90):
        if not alive(): break
        A,ax,ay=geom(ci,turn); B,bx,by=geom(ci,turn+180)
        width,height=A.bounds[2:]; pitch=width+GAP
        if len(A.exterior.coords)>42:
            from interlock import mixed
            return mixed(data,incumbent,deadline,seed,api,log)
        xs=sorted(set(round(x,7) for x,y in A.exterior.coords))
        ys=sorted(set(round(y,7) for x,y in A.exterior.coords))
        bxs=sorted(set(round(x,7) for x,y in B.exterior.coords))
        bys=sorted(set(round(y,7) for x,y in B.exterior.coords))
        # Vertex/edge contact events include the next translated strip member.
        dxs=sorted(set([0.] + [round(x-u+s+GAP,7) for x in xs for u in bxs for s in (0,pitch,-pitch) if 0<=x-u+s+GAP<=width]))
        dys=sorted(set(round(y-v+GAP,7) for y in ys for v in bys if GAP<=y-v+GAP<height))
        motifs=[]
        for dy in dys:
            for dx in dxs:
                if not alive(): break
                C=affinity.translate(B,dx,dy)
                if not valid(C,[A,affinity.translate(A,pitch,0),affinity.translate(A,-pitch,0)]): continue
                if not valid(C,[affinity.translate(C,pitch,0)]): continue
                motifs.append((pitch*(height+dy+GAP),dx,dy))
        motifs.sort()
        for _,dx,dy in motifs[:2]:
            ph=height+dy+GAP; rows=int((W+GAP)//ph)
            cols=int((L-(width+dx))//pitch)+1
            if rows<=0 or cols<=0 or rows*cols>15000: continue
            q=int(pieces[ci]['quantity'])
            upper=min(int(L*W/sum(Polygon(p['vertices']).area*int(p['quantity']) for p in pieces)),rows*cols*2//q)
            targets = [bestn+1] + list(range(upper,bestn+1,-1))
            for n in targets:
                if n <= bestn: continue
                if not alive(): break
                count=n*q
                if count%2: continue
                pairs=count//2
                counts=[pairs//rows+(r<pairs%rows) for r in range(rows)]
                if max(counts)>cols: continue
                out=[]; gs=[]; shelves=[]
                for r,c in enumerate(counts):
                    for k in range(c):
                        x=k*pitch; y=r*ph
                        out.extend([item(ci,turn,x-ax,y-ay),item(ci,turn+180,x+dx-bx,y+dy-by)])
                        gs.extend([affinity.translate(A,x,y),affinity.translate(B,x+dx,y+dy)])
                    edge=(c-1)*pitch+width+dx if c else 0
                    shelves.append((edge+GAP,r*ph,L,min(W,(r+1)*ph-GAP)))
                shelves.append((0,rows*ph,L,W))
                ok=True
                for ri in rectangular:
                    need=n*int(pieces[ri]['quantity']); placed=0
                    # Fill disjoint right and top strips, then exposed contact pockets.
                    for a in (0,90):
                        R,rx,ry=geom(ri,a); rw,rh=R.bounds[2:]
                        for x0,y0,x1,y1 in shelves:
                            yy=y0
                            while yy+rh<=y1+1e-8 and placed<need and alive():
                                xx=x0
                                while xx+rw<=x1+1e-8 and placed<need and alive():
                                    g=affinity.translate(R,xx,yy)
                                    if valid(g,gs):
                                        gs.append(g);out.append(item(ri,a,xx-rx,yy-ry));placed+=1
                                    xx+=rw+GAP
                                yy+=rh+GAP
                        if placed>=need:break
                    if 0 < need-placed <= int(pieces[ri]["quantity"]) and alive():
                        for a in (0,90):
                            R,rx,ry=geom(ri,a);rw,rh=R.bounds[2:]
                            # Polygon vertices expose notch openings absent from bounding boxes.
                            xx=sorted(set([0.]+[round(x+s,6) for g in gs[:count] for x,y in g.exterior.coords for s in (GAP,-rw-GAP) if 0<=x+s<=L-rw]))
                            yy=sorted(set([0.]+[round(y+s,6) for g in gs[:count] for x,y in g.exterior.coords for s in (GAP,-rh-GAP) if 0<=y+s<=W-rh]))
                            for y in yy:
                                if not alive() or placed>=need:break
                                for x in xx:
                                    if not alive() or placed>=need:break
                                    g=affinity.translate(R,x,y)
                                    if valid(g,gs):gs.append(g);out.append(item(ri,a,x-rx,y-ry));placed+=1
                            if placed>=need:break
                    if placed<need:ok=False;break
                if ok:
                    best,bestn=out,n
                    log['geo_b']={'kits':n,'pair_offset':[dx,dy],'pitch':[pitch,ph],'rows':counts}
                    if bestn>=upper-1: return best
    return best




