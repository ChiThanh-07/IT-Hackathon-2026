"""Fill pockets in a partial strip layout, then assign complete product sets."""
from collections import Counter
import math

import numpy as np
from PIL import Image, ImageDraw
import cv2
cv2.setNumThreads(1)
from scipy.ndimage import maximum_filter
from shapely import Polygon, Point, STRtree
from shapely.geometry import box

from strip_search import convert_layout

GAP = 1.001


def geometry(piece, placement):
    if "radius" in piece:
        return Point(placement["center"]).buffer(piece["radius"], quad_segs=128)
    return Polygon(placement["vertices"])


def check_geometry(data, placements):
    types = {p["id"]: p for p in data["pieces"]}
    shapes = [geometry(types[p["piece_id"]], p) for p in placements]
    fabric = box(0, 0, data["L"], data["W"]).buffer(1e-6)
    if not all(fabric.covers(s) for s in shapes):
        raise ValueError("A strip placement extends beyond the cloth.")
    a, b = STRtree(shapes).query(shapes, predicate="dwithin", distance=1-1e-6)
    if np.any(a < b):
        raise ValueError(f"{np.count_nonzero(a < b)} pairs violate the 1 mm gap.")
    return shapes


def angles(vertices, orthogonal=False):
    choices = [0, 90, 180, 270]
    if orthogonal:
        return choices
    edges = np.roll(vertices, -1, axis=0)-vertices
    order = np.argsort(-np.linalg.norm(edges, axis=1))
    for x,y in edges[order[:3]]:
        for k in range(4):
            angle = (90*k-math.degrees(math.atan2(y,x))) % 360
            if all(abs(math.remainder(angle-old,360)) >= 2 for old in choices):
                choices.append(angle)
    return choices


def raster_shape(draw, shape, pitch):
    x,y = shape.exterior.xy
    draw.polygon(list(zip(np.asarray(x)/pitch,np.asarray(y)/pitch)), fill=1)
    for hole in shape.interiors:
        x,y=hole.xy
        draw.polygon(list(zip(np.asarray(x)/pitch,np.asarray(y)/pitch)), fill=0)


def fill_pockets(data, placements, target, seed, pitch=2.0):
    rng = np.random.default_rng(seed)
    shapes = check_geometry(data, placements)
    placements = list(placements)
    counts = Counter(p["piece_id"] for p in placements)
    missing = []
    for p in data["pieces"]:
        n = target*p["quantity"]-counts[p["id"]]
        if n < 0:
            raise ValueError("Too many copies.")
        if n:
            verts = np.asarray(p["vertices"]) if "vertices" in p else None
            size = Polygon(verts).area if verts is not None else math.pi*p["radius"]**2
            missing.append((size,p,n))
    base = Image.new("L",(int(data["L"]/pitch)+1,int(data["W"]/pitch)+1))
    draw = ImageDraw.Draw(base)
    for s in shapes:
        raster_shape(draw,s.buffer(GAP),pitch)
    mask = np.asarray(base,dtype=np.float32)
    initial = STRtree(shapes)
    inserted = []

    for _,p,n in sorted(missing,key=lambda x:-x[0]):
        candidates = []
        mask = np.asarray(base,dtype=np.float32)
        contact = maximum_filter(mask,size=max(3,int(17/pitch)))
        contact[:max(1,int(8/pitch)),:]=1
        contact[-max(1,int(8/pitch)):,:]=1
        contact[:,:max(1,int(8/pitch))]=1
        contact[:,-max(1,int(8/pitch)):]=1
        polygon = "vertices" in p
        source = np.asarray(p["vertices"] if polygon else list(Point(0,0).buffer(p["radius"]).exterior.coords))
        for a in sorted(set(angles(source)+list(range(0,360,15)))) if polygon else [0]:
            c,s = math.cos(math.radians(a)), math.sin(math.radians(a))
            v = source @ np.asarray([[c,s],[-s,c]])
            v -= v.min(axis=0)
            cols,rows = np.ceil(v.max(axis=0)/pitch).astype(int)+1
            if rows>mask.shape[0] or cols>mask.shape[1]:
                continue
            stencil = Image.new("L",(cols,rows))
            ImageDraw.Draw(stencil).polygon([tuple(z) for z in v/pitch],fill=1)
            kernel = np.asarray(stencil,dtype=np.float32)
            overlap = cv2.matchTemplate(mask,kernel,cv2.TM_CCORR)
            # A few raster overlaps can still be geometrically valid.
            yy,xx = np.nonzero(overlap<3.9)
            near=cv2.matchTemplate(contact,kernel,cv2.TM_CCORR)
            values=overlap[yy,xx]*0.4-near[yy,xx]/max(1,kernel.sum())*30
            values+=xx*pitch/1800+rng.uniform(0,0.9,len(xx))
            if len(xx)>35000:
                keep=np.argpartition(values,35000)[:35000]
                xx,yy,values=xx[keep],yy[keep],values[keep]
            candidates.extend((float(z),int(x),int(y),v) for x,y,z in zip(xx,yy,values))
        candidates.sort(key=lambda c:c[0])
        chosen=0
        for _,x,y,v in candidates:
            points=v+np.array([x*pitch,y*pitch])
            if (points.max(axis=0)>[data["L"]-1e-8,data["W"]-1e-8]).any():
                continue
            placement={"piece_id":p["id"],"set_id":counts[p["id"]]//p["quantity"]+1}
            if polygon:
                placement["vertices"]=points.tolist()
            else:
                placement["center"]=(points.min(axis=0)+p["radius"]).tolist()
            shape=geometry(p,placement)
            if initial.query(shape,predicate="dwithin",distance=GAP).size:
                continue
            if any(shape.distance(s)<GAP for s in inserted):
                continue
            inserted.append(shape)
            raster_shape(draw,shape.buffer(GAP),pitch)
            placements.append(placement)
            counts[p["id"]]+=1
            chosen+=1
            if chosen==n:
                break
        print(p["id"], chosen, "/", n, flush=True)

    return {"placements": placements}


if __name__=="__main__":
    import json,sys
    from pathlib import Path
    inp,event,ids,out=map(Path,sys.argv[1:5])
    d=json.loads(inp.read_text(encoding="utf-8-sig"))
    e=json.loads(event.read_text())
    mapping=json.loads(ids.read_text())
    for item in e["solution"]["layout"]["placed_items"]:
        item["item_id"]=mapping[item["item_id"]]
    partial=convert_layout(d,e)["placements"]
    target=int(sys.argv[5]) if len(sys.argv)>5 else 7
    seed=int(sys.argv[6]) if len(sys.argv)>6 else 1
    pitch=float(sys.argv[7]) if len(sys.argv)>7 else 2.5
    print("starting from",len(partial),"parts and strip length",e["solution"]["strip_width"],flush=True)
    result=fill_pockets(d,partial,target,seed,pitch)
    if result:
        out.write_text(json.dumps(result))
        from verify import check
        print(check(inp,out))

