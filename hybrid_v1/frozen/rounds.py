"""Circle support for strip proposals, keeping exact disks for final acceptance."""
import math, time
import numpy as np

def outer(data):
    proxy=dict(data,pieces=[])
    for p in data['pieces']:
        r=p.get('radius')
        if r is None:proxy['pieces'].append(p);continue
        # Offset circumscribed polygon with axis-aligned support planes.
        q=dict(p);q.pop('radius')
        k=32
        R=r/math.cos(math.pi/k)
        q['vertices']=[[R*math.cos((2*j+1)*math.pi/k),R*math.sin((2*j+1)*math.pi/k)] for j in range(k)]
        proxy['pieces'].append(q)
    return proxy

def pack(data,n0,end,log):
    """Disk contact rows and exact corner/circle contacts, large disks first."""
    if any('radius' not in p for p in data['pieces']):return None
    L,W=data['L'],data['W']
    rs=sorted([(p['radius'],i,p['quantity']) for i,p in enumerate(data['pieces'])],reverse=True)
    q=sum(x[2] for x in rs)
    upper=min(1800//q, int(L*W/sum(math.pi*r*r*a for r,i,a in rs)))
    if upper<=n0 or 2*rs[0][0]>min(W,L):return None
    sep=1.0005
    best=None
    for vert in (False,True):
        X,Y=(W,L) if vert else (L,W)
        for pattern in ['even','hex','square']:
            if time.perf_counter()>=end:return best
            # Try a small ascending sequence so a near miss cannot consume all the time.
            for n in range(n0+1,upper+1):
                xyz=[];ids=[]
                for r,i,qty in rs:
                    D=2*r+sep;need=qty*n
                    if not xyz:
                        cols=1+int((X-2*r)//D)
                        if pattern=='even' and need<=cols:
                            xs=np.linspace(r,X-r,need)
                            for x in xs:xyz.append((float(x),r,r));ids.append(i)
                        else:
                            for j in range(need+1):
                                y=r+j*D*(math.sqrt(.75) if pattern=='hex' else 1.)
                                if y>Y-r+1e-8 or len(xyz)>=need:break
                                x=r+(j%2)*D*.5*(pattern=='hex')
                                while x<=X-r+1e-8 and len(xyz)<need:
                                    xyz.append((x,y,r));ids.append(i);x+=D
                        if len(xyz)<need:break
                        continue
                    for j in range(need):
                        if time.perf_counter()>=end:return best
                        a=np.array(xyz)
                        x,y,R=a[:,0],a[:,1],a[:,2]+r+sep
                        opts=[(r,r),(X-r,r),(r,Y-r),(X-r,Y-r)]
                        for edge in [r,Y-r]:
                            h=R*R-(edge-y)**2
                            ok=h>=0
                            for t in [-1,1]:opts.extend((float(u),edge)for u in x[ok]+t*np.sqrt(h[ok]))
                        for edge in [r,X-r]:
                            h=R*R-(edge-x)**2
                            ok=h>=0
                            for t in [-1,1]:opts.extend((edge,float(v))for v in y[ok]+t*np.sqrt(h[ok]))
                        if len(xyz)<=160:
                            u,v=np.triu_indices(len(x),1)
                            dx,dy=x[v]-x[u],y[v]-y[u]
                            d=np.hypot(dx,dy)
                            mask=(d<=R[u]+R[v])&(d>0)
                            u,v,dx,dy,d=(s[mask] for s in (u,v,dx,dy,d))
                            l=(R[u]**2-R[v]**2+d*d)/(2*d)
                            h=np.sqrt(np.maximum(0,R[u]**2-l*l))
                            for t in [-1,1]:opts.extend(zip(x[u]+(l*dx-t*h*dy)/d,y[u]+(l*dy+t*h*dx)/d))
                        for px,py in sorted(opts,key=lambda z:(z[1],z[0])):
                            if px>=r-1e-8 and px<=X-r+1e-8 and py>=r-1e-8 and py<=Y-r+1e-8 and np.all((x-px)**2+(y-py)**2>=R*R-1e-6):
                                xyz.append((float(px),float(py),r));ids.append(i);break
                        else:break
                    if ids.count(i)<need:break
                if len(ids)!=n*q:break
                if n>n0:
                    best=[dict(item_id=i,transformation=dict(rotation=0.,translation=[y,x] if vert else [x,y])) for (x,y,r),i in zip(xyz,ids)]
                    n0=n;log.update(disk_pattern=pattern,vertical=vert,kits=n)
    return best

