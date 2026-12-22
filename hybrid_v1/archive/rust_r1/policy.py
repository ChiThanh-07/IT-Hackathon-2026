"""Experimental geometry policies, no input identifiers or stored layouts."""
import math,time,json,os
from pathlib import Path
def policy(data):
    ps=data['pieces'];n=sum(p['quantity'] for p in ps)
    detailed=max(len(p.get('vertices',[])) for p in ps)>=80
    complexity=sum(len(p.get('vertices',[]))*p['quantity'] for p in ps)
    many=n>=30 or len(ps)>=15
    frame=any(len(p.get('vertices',[]))==8 for p in ps) and len(ps)==2
    return 2 if detailed or many or frame or n<=8 or complexity>1800 else 1

def frame_layout(data):
    # Two orthogonal four-frame motifs, followed by rectangle-safe packing
    # of slender guests into free strips in the tile.
    ps=data['pieces']
    if len(ps)!=2:return
    host,guest=sorted(ps,key=lambda p:len(p.get('vertices',[])),reverse=True)
    if len(host.get('vertices',[]))!=8 or host['quantity']!=1 or not guest.get('vertices'):return
    import shapely as sh
    from shapely.geometry import Polygon,box
    from shapely.affinity import rotate,translate
    L,W=data['L'],data['W'];gap=1.055
    def norm(p):return translate(p,-p.bounds[0],-p.bounds[1])
    p=norm(Polygon(host['vertices']));q=norm(Polygon(guest['vertices']))
    a,b=p.bounds[2:];w,h=q.bounds[2:]
    if w<h:q=norm(rotate(q,90));w,h=h,w
    if h>0.06*w or a<b:return
    t=p.exterior.coords[2][0]-p.exterior.coords[3][0]
    if t<=0 or not p.equals(box(0,0,a,b).difference(box(t,t,a-t,b+1))):return
    d=t+gap;u=a-b
    candidates=[[(0,u-d,0),(d,u,-90),(2*d,2*u-d,180),(u+d,0,90)],
                [(0,0,0),(0,W-b,180),(d,d,-90),(u-d,W-d-a,90)]]
    best=None;limit=time.monotonic()+1.5
    for spec in candidates:
        frames=[translate(norm(rotate(p,r)),x,y) for x,y,r in spec]
        if any(x.bounds[0]<0 or x.bounds[1]<0 or x.bounds[3]>W or any(x.distance(y)<1.02 for y in frames[:i]) for i,x in enumerate(frames)):continue
        width=max(x.bounds[2] for x in frames)
        reps=math.floor((L+gap)/(width+gap))
        if not reps:continue
        free=box(0,0,width,W).difference(sh.union_all([x.buffer(gap,join_style='mitre') for x in frames]))
        ys=sorted({0.,W,*[y for x in frames for _,v in x.exterior.coords for y in (v-gap,v+gap) if 0<y<W]})
        guests=[];needed=4*guest['quantity'];last=-gap
        for y0,y1 in zip(ys,ys[1:]):
            if time.monotonic()>limit:break
            y=max(y0+0.001,last+gap)
            if y+h>y1:continue
            from shapely.geometry import LineString
            seg=free.intersection(LineString([(0,(y0+y1)/2),(width,(y0+y1)/2)]))
            for part in sh.get_parts(seg):
                if part.is_empty:continue
                left,_,right,_=part.bounds
                x=left+0.001
                while x+w<right and len(guests)<needed:
                    z=y
                    while z+h<y1 and len(guests)<needed:
                        if free.covers(box(x,z,x+w,z+h)):
                            guests.append(translate(q,x,z));last=max(last,z+h)
                        z+=h+gap
                    x+=w+gap
            if len(guests)==needed:break
        if len(guests)!=needed or (best and best[0]>=reps):continue
        rows=[dict(set_id=4*i+j//piece["quantity"],piece_id=piece['id'],vertices=[[x+i*(width+gap),y] for x,y in list(shape.exterior.coords)[:-1]]) for i in range(reps) for piece,shapes in [(host,frames),(guest,guests)] for j,shape in enumerate(shapes)]
        best=(reps,dict(placements=rows))
    return best and best[1]

def tile(data,dst,deadline,workers,search_tiles):
    import traceback
    from validate_layout import validate_layout
    best=0
    def keep(pair):
        nonlocal best
        sol,v=pair
        if not v.get('valid') or v['n']<=best:return
        tmp=dst.with_suffix('.new');tmp.write_text(json.dumps(sol));tmp.replace(dst)
        best=v['n'];print('tile',best,flush=True)
    def known():
        try:return max(best,int(Path('main_count').read_text()))
        except (OSError,ValueError):return best
    try:
        frame=frame_layout(data)
        if frame:
            v=validate_layout(data,frame);keep((frame,v));print('frame',v.get('n'),flush=True)
        if sum(p['quantity'] for p in data['pieces'])<=8:
            from algorithms.raster_layout import improve_raster
            from solve_layout import solve_with_report
            start=solve_with_report(data);keep(start)
            keep(improve_raster(data,*start,deadline=min(deadline,time.perf_counter()+6),on_improvement=keep,multi_order=True))
    except Exception:traceback.print_exc()
    search_tiles(data,deadline,keep,workers=workers,known_count=known)

