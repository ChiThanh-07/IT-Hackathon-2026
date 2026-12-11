"""Large-neighbourhood packing with raster proposals and exact gap checks."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import time

import cv2
import numpy as np
from shapely import Polygon, STRtree
from shapely.geometry import box

from pockets import angles, check_geometry
from long_search import save

cv2.setNumThreads(1)
SAFE_GAP = 1.0001


class Search:
    def __init__(self, data, target, pitch, seed):
        self.data=data
        self.target=target
        self.pitch=pitch
        self.rng=np.random.default_rng(seed)
        self.L,self.W=data["L"],data["W"]
        self.canvas_shape=(int(self.W/pitch)+1,int(self.L/pitch)+1)
        self.pieces={p["id"]:p for p in data["pieces"]}
        self.demand={p["id"]:p["quantity"]*target for p in data["pieces"]}
        self.area={name:Polygon(p["vertices"]).area for name,p in self.pieces.items()}
        self.stencils={name:self.stencil(p) for name,p in self.pieces.items()}

    def stencil(self,p):
        vertices=np.asarray(p["vertices"])
        results=[]
        for angle in sorted(set(angles(vertices)+list(range(0,360,30)))):
            c=math.cos(math.radians(angle));s=math.sin(math.radians(angle))
            v=vertices @ [[c,s],[-s,c]]
            v-=v.min(axis=0)
            w,h=np.ceil(v.max(axis=0)/self.pitch).astype(int)+1
            if w>self.canvas_shape[1] or h>self.canvas_shape[0]:continue
            kernel=np.zeros((h,w),np.float32)
            cv2.fillPoly(kernel,[np.rint(v/self.pitch).astype(np.int32)],1)
            results.append((angle,v,kernel))
        return results

    def paint(self,mask,shape):
        p=np.asarray(shape.exterior.coords)
        cv2.fillPoly(mask,[np.rint(p/self.pitch).astype(np.int32)],1)

    def fit(self,name,mask,figures,candidates,pressure):
        tree=STRtree(figures)
        p=self.pitch
        results=[]
        chosen=self.stencils[name]
        if len(chosen)>14:
            base=[x for x in chosen if x[0]%90==0]
            rest=[x for x in chosen if x[0]%90!=0]
            chosen=base+[rest[i] for i in self.rng.choice(len(rest),10,replace=False)]
        for angle,v,kernel in chosen:
            hits=cv2.matchTemplate(mask,kernel,cv2.TM_CCORR)
            ys,xs=np.nonzero(hits<=5.2)
            if len(xs)==0:continue
            h,w=kernel.shape
            count=(pressure[ys+h,xs+w]-pressure[ys,xs+w]-
                    pressure[ys+h,xs]+pressure[ys,xs])/(w*h)
            scores=hits[ys,xs]*.65-count*4+xs*p/self.L*.35+self.rng.random(len(xs))*.42
            k=min(len(xs),candidates)
            indices=np.argpartition(scores,k-1)[:k]
            results.extend((float(scores[i]),int(xs[i]),int(ys[i]),v) for i in indices)
        results.sort(key=lambda x:x[0])
        for _,x,y,v in results:
            for ox,oy in ((0,0),(.28,0),(-.28,0),(0,.28),(0,-.28),(.28,.28),(-.28,-.28)):
                pts=v+[(x+ox)*p,(y+oy)*p]
                if (pts.min(axis=0)<0).any() or (pts.max(axis=0)>[self.L,self.W]).any():continue
                shape=Polygon(pts)
                if not tree.query(shape,predicate="dwithin",distance=SAFE_GAP).size:
                    return {"piece_id":name,"vertices":pts.tolist()},shape
        return None

    def build(self,base,deadline):
        items=list(base)
        counts=Counter(p["piece_id"] for p in items)
        shapes=[Polygon(p["vertices"]) for p in items]
        mask=np.zeros(self.canvas_shape,np.float32)
        for shape in shapes:self.paint(mask,shape.buffer(0.64))
        missing=[name for name,cap in self.demand.items() for _ in range(cap-counts[name])]
        keys={name:self.area[name]*(.86+self.rng.random()*.28) for name in self.area}
        missing.sort(key=keys.get,reverse=True)
        failures=0
        for name in missing:
            if time.monotonic()>=deadline:break
            if failures>=8:break
            pressure=cv2.integral(mask)
            result=self.fit(name,mask,shapes,220,pressure)
            if result is None:
                failures+=1
                continue
            item,shape=result
            shapes.append(shape)
            self.paint(mask,shape.buffer(.64))
            items.append(item)
        return items

    def score(self,items):
        return sum(self.area[p["piece_id"]] for p in items)

    def solve(self,start,deadline,checkpoint):
        check_geometry(self.data,start)
        best=list(start)
        best_score=self.score(best)
        current=best
        for it in range(100000):
            if time.monotonic()>deadline:break
            if len(best)==sum(self.demand.values()):return best
            if it==0:
                base=current
            else:
                point=self.rng.random(2)*[self.L,self.W]
                positions=np.array([np.asarray(p["vertices"]).mean(axis=0) for p in current])
                if it%4!=0:
                    point=positions[self.rng.integers(len(positions))]
                rank=np.linalg.norm((positions-point)/[1.0,self.rng.uniform(.55,1.7)],axis=1)
                remove=int(self.rng.integers(7,19))
                removed=set(np.argsort(rank)[:remove])
                base=[p for i,p in enumerate(current) if i not in removed]
            proposed=self.build(base,deadline)
            score=self.score(proposed)
            if score>self.score(current) or score>best_score-20000*self.rng.random():
                current=proposed
            if score>best_score:
                best,best_score=proposed,score
                save(checkpoint,{"placements":best})
                print(it,len(best),round(best_score/(self.L*self.W)*100,3),flush=True)
            elif it%10==0:
                current=best
                print(it,"best",len(best),flush=True)
        return best


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("start",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--target",type=int,required=True)
    p.add_argument("--seconds",type=int,default=600)
    p.add_argument("--seed",type=int,default=1)
    p.add_argument("--pitch",type=float,default=4)
    a=p.parse_args()
    d=json.loads(a.data.read_text())
    initial=json.loads(a.start.read_text())["placements"]
    model=Search(d,a.target,a.pitch,a.seed)
    deadline=time.monotonic()+a.seconds if a.seconds else math.inf
    parts=model.solve(initial,deadline,a.output.with_suffix(".partial.json"))
    if len(parts)==sum(model.demand.values()):
        counts=Counter()
        for z in parts:
            name=z["piece_id"]
            z["set_id"]=counts[name]//model.pieces[name]["quantity"]+1
            counts[name]+=1
        check_geometry(d,parts)
        save(a.output,{"placements":parts})
        print("ACHIEVED",a.target,flush=True)


if __name__=="__main__":
    main()
