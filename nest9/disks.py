import time, math
import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree
import verify

def improve(d,initial,U,end,save,seed=1):
    L,W=d['L'],d['W']
    pieces=[p for p in d['pieces'] for _ in range(p['quantity'])]
    radii=np.array([p['radius'] for p in pieces],float)
    m=len(pieces)
    if 2*radii.max()>min(L,W): return
    def offer(x,tag):
        sol={'placements':[dict(set_id=i//m+1,piece_id=pieces[i%m]['id'],center=c.tolist()) for i,c in enumerate(x)]}
        return save(sol,verify.evaluate(d,sol),tag)
    start={p['id']:i for i,p in enumerate(d['pieces'])}
    x=np.array([e['center'] for e in sorted(initial['placements'],key=lambda e:(e['set_id'],start[e['piece_id']]))]).reshape(-1,2)
    if radii.min()==radii.max():
        r=radii[0];a=2*r+1.
        for w,h in [(L,W),(W,L)]:
            for pitch in (a,(w-2*r)/max(1,math.floor((w-2*r)/a)),(w-2*r)/max(.5,math.floor((w-2*r)/a-.5)+.5)):
                if not a<=pitch<=a*1.42: continue
                dy=math.sqrt(a*a-(pitch/2)**2)
                grid=np.array([(u,r+j*dy) for j in range(1+int((h-2*r)/dy)) for u in np.arange(r+(j%2)*pitch*.5,w-r+1e-8,pitch)])
                if w!=L:grid=grid[:,::-1]
                grid=grid[:len(grid)//m*m]
                if len(grid)>len(x) and offer(grid,'hex'):x=grid
    rng=np.random.default_rng(seed)
    class Stop(Exception):pass
    while len(x)<m*U and time.monotonic()<end:
        r=np.tile(radii,len(x)//m+1)
        low=np.repeat(r[:,None],2,axis=1)
        high=[L,W]-low
        def loss(a):
            if time.monotonic()>=end:raise Stop
            pos=a.reshape(-1,2)
            i,j=cKDTree(pos).query_pairs(2*r.max()+1.002,output_type='ndarray').T
            v=pos[i]-pos[j]
            dist=np.sqrt(np.einsum('ij,ij->i',v,v)+1e-18)
            err=np.minimum(0.,dist-r[i]-r[j]-1.002)
            g=v*(err/dist)[:,None]
            grad=np.column_stack([np.bincount(i,b,len(pos))-np.bincount(j,b,len(pos)) for b in g.T])
            return .5*err.dot(err),grad.ravel()
        for k in range(5):
            a=rng.uniform(low,high)
            if len(x) and k<4:
                a[:len(x)]=x+rng.normal(0,k*3,x.shape)
                for idx in len(x)+np.argsort(-radii):
                    pts=rng.uniform(low[idx],high[idx],(128,2))
                    margin=np.linalg.norm(pts[:,None]-a[None,:len(x)],axis=2)-r[:len(x)]
                    a[idx]=pts[margin.min(axis=1).argmax()]
            try:
                o=minimize(loss,a.ravel(),jac=True,bounds=list(zip(low.ravel(),high.ravel())),method='L-BFGS-B',
                           options={'maxiter':400,'maxcor':6,'ftol':1e-13,'gtol':1e-6})
            except Stop:return
            if o.fun<1e-6 and offer(o.x.reshape(-1,2),'disk-relax'):
                x=o.x.reshape(-1,2);break
        else:return
