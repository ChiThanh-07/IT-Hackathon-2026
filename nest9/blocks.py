"""Reversible polygon pairs and staggered disk rows, packed as rectangular groups."""
import math,random,json,time
from shapely import Polygon
import verify
G=1.002
def geometry(p):
    if 'radius' in p:
        r=p['radius'];return (2*r,2*r,0,0)
    z=p['vertices']
    if len(z)!=5:return None
    w,h=z[2];b,c=z[3]
    if not (z[0]==[0,0] and z[1]==[w,0] and z[4][0]==0 and 0<b<w and 0<c<z[4][1]<=h):return None
    pitch=w+G
    shift=w-b
    poly=Polygon(z)
    def feasible(top):
        for offset in (-shift,pitch-shift):
            if poly.distance(Polygon([(offset+w-x,top-y) for x,y in z]))<G:return False
        return True
    lo,hi=h,2*h+G
    for _ in range(22):
        mid=.5*(lo+hi)
        if feasible(mid):hi=mid
        else:lo=mid
    return w,h,shift,hi

def block(g,n,rows):
    w,h,offset,height=g
    if not height:
        pitch=w+G
        cols=(n+rows-1)//rows
        excess=cols*rows-n
        return (cols*pitch+(.5*pitch if rows>1 and excess<rows//2 else 0),pitch*(1+(rows-1)*math.sqrt(.75)))
    if rows==1:return n*(w+G),h+G
    cols=math.ceil(n/rows)
    return cols*(w+G)+(offset if n>rows*(cols-1)+rows//2 else 0),rows//2*(height+G)
def fill(g,n,rows):
    w,h,offset,height=g;cols=math.ceil(n/rows)
    if not height:
        pitch=w+G
        short=cols*rows-n>=rows//2
        for j in range(rows):
            for i in range(cols-(j%2 and short)):
                if n<=0:return
                yield ((i+.5*(j%2))*pitch+w*.5,j*pitch*math.sqrt(.75)+h*.5,1)
                n-=1
    else:
        short=rows>1 and n<=rows*(cols-1)+rows//2
        for j in range(rows):
            for i in range(cols-(j%2 and short)):
                if n<=0:return
                x=i*(w+G);y=(j//2)*(height+G)
                if j%2:yield (x+w+(w+G-offset if short else 0),y+height,-1)
                else:yield (x+(0 if short or rows==1 else offset),y,1)
                n-=1

def export(d,geo,layout):
    ps=d['pieces'];placed=[];count=[0]*len(ps)
    for x,y,k,n,rows,turn in layout:
        p=ps[k];w,h=block(geo[k],n,rows)
        for a,b,sgn in fill(geo[k],n,rows):
            def tr(u,v):
                return [x+h-G-v,y+u] if turn else [x+u,y+v]
            item=dict(piece_id=p['id'],set_id=1+count[k]//p['quantity'])
            if 'radius' in p:item['center']=tr(a,b)
            else:item['vertices']=[tr(a+sgn*u,b+sgn*v) for u,v in p['vertices']]
            placed.append(item);count[k]+=1
    return dict(placements=placed)
def pack(d,geo,target,rng,variant):
    L=d['L']+G;W=d['W']+G
    blocks=[]
    length=rng.uniform(720,2100)
    for k,p in enumerate(d['pieces']):
        n=p['quantity']*target
        w,h,offset,height=geo[k]
        rows=(2 if height else rng.choice([3,4,5,6,8]))
        if height and variant%3==1:rows=rng.choice([2,2,4])
        if not height:rows=min(rows,max(1,int(math.sqrt(n)/1.4)))
        count=max(1,round(n*w/(length*rows)))
        if len(geo)<4:count=max(count,int(n*w/(.85*L*rows))+1)
        for t in range(count,0,-1):
            m=n if t==1 else max(1,round(n/t/rows))*rows
            m=min(n,m)
            if not m:break
            r=min(rows,m) if not height else (rows if m>1 else 1)
            a,b=block(geo[k],m,r)
            if a>L or b>W:return
            blocks.append((a,b,k,m,r))
            n-=m
    blocks.sort(key=lambda b:-b[variant%2]*(1+rng.random()*.1))
    sky=[(0,L,0)]
    result=[]
    for a,b,k,m,r in blocks:
        best=None
        for turn in range(1+(variant%4!=0)):
            w,h=(b,a) if turn else (a,b)
            for i,(x,_,z) in enumerate(sky):
                if x+w>L+1e-7:break
                top=z;loss=0
                for l,u,v in sky[i:]:
                    if l>=x+w-1e-8:break
                    top=max(top,v);loss+=(min(u,x+w)-l)*v
                if top+h>W+1e-7:continue
                key=(top+h+1.6*(top-loss/w),x,top,w,h,turn)
                if best is None or key<best:best=key
        if best is None:return
        _,x,y,w,h,turn=best
        sky=[s for s in sky if s[1]<=x+1e-8]+[(x,x+w,y+h)]+[(max(l,x+w),u,z) for l,u,z in sky if u>x+w+1e-8]
        result.append((x,y,k,m,r,turn))
    return result
def split(d,geo,target):
    # Split along either axis. Optimise both rectangular fields in both orientations.
    if len(geo)!=2:return
    L,W=d['L']+G,d['W']+G
    candidates=[]
    for k,(w,h,s,t) in enumerate(geo):
        n=target*d['pieces'][k]['quantity']
        opts=[]
        for rows in range(1,min(n,1+int(L/min(w,h)*1.3))+1):
            if t and rows>1 and rows%2:continue
            a,b=block(geo[k],n,rows)
            for turn in (0,1):
                if a<=L and b<=W:opts.append((a,b,k,n,rows,turn))
                a,b=b,a
        candidates.append(opts)
    for a,b,i,n,r,t in candidates[0]:
        for u,v,j,m,s,k in candidates[1]:
            if a+u<=L:return [(0,0,i,n,r,t),(a,0,j,m,s,k)]
            if b+v<=W:return [(0,0,i,n,r,t),(0,b,j,m,s,k)]
def grouped(d,geo,U,end,loops=65):
    rng=random.Random(822)
    best=None;lo=0
    if len(geo)==2:
        for n in range(int(.92*U)+1,max(0,int(.65*U)),-1):
            layout=split(d,geo,n)
            if layout:
                best=layout;lo=n;break
    hi=min(U,int(.91*U)+1)
    if not lo:lo=max(0,int(.65*U)-1)
    while lo<hi and time.monotonic()<end:
        n=(lo+hi+1)//2
        for v in range(loops):
            if time.monotonic()>end:break
            layout=pack(d,geo,n,rng,v)
            if layout:
                lo=n;best=layout;break
        if lo<n:hi=n-1
    if best and len(geo)>2:
        for _ in range(3):
            rng=random.Random(822)
            if lo>=U:break
            for v in range(480):
                if time.monotonic()>=end:break
                layout=pack(d,geo,lo+1,rng,v)
                if layout:
                    best=layout;lo+=1;break
            else:break
            if time.monotonic()>=end:break
    if best:return export(d,geo,best)
