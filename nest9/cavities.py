"""Select cavities on an image, then confirm true center-to-boundary distances."""
import math,time
import numpy as np
import shapely
import front,dense

def inject(d,sol,guests,k):
    import cv2
    cv2.setNumThreads(1)
    L,W=d['L'],d['W']
    items=sol['placements']
    types={p['id']:p for p in d['pieces']}
    mask=np.ones((math.ceil(W)+1,math.ceil(L)+1),np.uint8)
    geo=[];radii=[]
    for pl in items:
        if 'center' in pl:
            r=types[pl['piece_id']]['radius']
            cv2.circle(mask,tuple(np.rint(pl['center']).astype(int)),round(r),0,-1)
            geo.append(shapely.Point(pl['center']));radii.append(r)
        else:
            cv2.fillPoly(mask,[np.rint(pl['vertices']).astype(np.int32)],0)
            geo.append(shapely.Polygon(pl['vertices']));radii.append(0)
    radii=np.array(radii)
    geo=np.array(geo,dtype=object)
    bounds=shapely.bounds(geo)+radii[:,None]*np.array([-1,-1,1,1])
    tree=shapely.STRtree(shapely.box(*bounds.T))
    mask[0,:]=mask[-1,:]=mask[:,0]=mask[:,-1]=0
    dist=cv2.distanceTransform(mask,cv2.DIST_L2,5)
    peaks=cv2.dilate(dist,np.ones((5,5),np.uint8))
    yi,xi=np.nonzero((dist==peaks)&(dist>=min(p['radius'] for p in guests)-1))
    if not len(xi):return False
    # Recheck all local maxima against true outlines including curved cavities.
    points=shapely.points(xi,yi)
    margin=max(p['radius'] for p in guests)+2
    i,j=tree.query(shapely.box(xi-margin,yi-margin,xi+margin,yi+margin))
    clear=np.minimum.reduce([xi,L-xi,yi,W-yi]).astype(float)+1.001
    np.minimum.at(clear,i,shapely.distance(points[i],geo[j])-radii[j])
    for p in sorted(guests,key=lambda p:-p['radius']):
        r=p['radius'];q=p['quantity'];left=q*k
        for idx in np.argsort(-clear):
            if clear[idx]<r+1.001:continue
            x=int(xi[idx]);y=int(yi[idx])
            items.append(dict(set_id=1+(q*k-left)//q,piece_id=p['id'],center=[x,y]))
            left-=1
            clear=np.minimum(clear,np.sqrt((xi-x)**2+(yi-y)**2)-r)
            if not left:break
        if left:return False
    return True

def attempt(d,H=4500,cut=12,mode=-4,weight=.55,seconds=9,minimum=0):
    guests=[p for p in d['pieces'] if p.get('radius',math.inf)<=cut]
    host=dict(d,pieces=[p for p in d['pieces'] if p not in guests])
    data=front.prepare(host)
    arr=dense.trial(data,H,mode,weight,1,seconds,1350)
    for n in range(len(arr),max(minimum,len(arr)-3),-1):
        sol=front.export(data,arr[:n])
        if not guests or inject(d,sol,guests,n):return sol
    return None
