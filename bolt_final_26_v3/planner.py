"""Restricted master with integer layer counts and adaptive marker proposals."""
from itertools import combinations
from math import gcd
from functools import reduce
import numpy as np
from scipy.optimize import milp, linprog, Bounds, LinearConstraint
from shapely import Polygon

def _data(data):
    sizes=[s for s,n in data['order'].items() if n>0]
    d=tuple(data['order'][s] for s in sizes)
    b=tuple(sum(Polygon(p['vertices']).area*p['quantity'] for p in data['pieces']
                if p['size']==s)/data['W'] for s in sizes)
    return d,b

def _pool(data,max_sets,max_length):
    d,b=_data(data)
    # Enumerate all small mixtures, sampling balanced and pure mixtures
    # beyond 14 sets to bound the work for unbounded orders.
    cap=min(max_sets,sum(d))
    def compositions(n,i=0):
        if i==len(d)-1:
            if n<=d[i]:yield (n,)
            return
        for j in range(min(n,d[i])+1):
            for tail in compositions(n-j,i+1):yield (j,)+tail
    pool=set()
    for n in range(1,min(14,cap)+1):pool.update(compositions(n))
    if cap>14:
        for n in sorted(set(np.linspace(15,cap,10,dtype=int).tolist())):
            for mask in range(1,1<<len(d)):
                weights=[v if mask&(1<<i) else 0 for i,v in enumerate(d)]
                if sum(weights)<n:continue
                r=[n*v//sum(weights) for v in weights]
                for i in sorted(range(len(r)),key=lambda j:r[j]-n*weights[j]/sum(weights))[:n-sum(r)]:
                    r[i]+=1
                pool.add(tuple(r))
    def estimate(r):return sum(x*y for x,y in zip(r,b))
    return d,{r:estimate(r) for r in sorted(pool) if max_length is None or estimate(r)<=max_length}

def candidates(data,max_sets,max_length,budget=48):
    from hybrid import structured_covers
    d,b=_data(data)
    _,lb=_pool(data,max_sets,max_length)
    if not lb:return []
    cap=min(max_sets,sum(d))
    # Alternate balanced, complementary pairs, single-size blocks and
    # near-demand ratios. Small residual columns are essential for exactness.
    chosen={}
    def take(r):
        if r in lb:chosen[r]=None
    for i in range(len(d)):
        take(tuple(int(i==j) for j in range(len(d))))
    denom=reduce(gcd,d)
    take(tuple(x//denom for x in d))
    # Guarantee top GCD-structured 1/2-marker exact covers are never truncated by budget.
    sc_budget=max(8,budget//2)
    sc_added=0
    for a,_,rb,_ in structured_covers(d,cap,b,max_length,limit=24):
        need=[r for r in (a,rb) if r is not None and r not in chosen]
        if sc_added and sc_added+len(need)>sc_budget:break
        for r in need:
            chosen[r]=None
            sc_added+=1
    def score(r):
        n=sum(r)
        mismatch=sum(abs(a/n-v/sum(d)) for a,v in zip(r,d))
        remainder=sum((v%a)/v for a,v in zip(r,d) if a)
        density=abs(lb[r]/max_length-.77) if max_length else 1/n
        return (mismatch+.75*density+.5*remainder,r)
    by_n={}
    for r in lb:by_n.setdefault(sum(r),[]).append(r)
    for n in sorted(by_n,reverse=True):
        if n>1:take(min(by_n[n],key=score))
    for i in range(len(d)):
        pure=[r for r in lb if r[i]==sum(r) and sum(r)>1]
        if pure:take(min(pure,key=score))
    for i,j in combinations(range(len(d)),2):
        pairs=[r for r in lb if r[i] and r[j] and r[i]+r[j]==sum(r)]
        if pairs:take(min(pairs,key=score))
    for r in by_n.get(2,[]):take(r)
    for r in sorted(lb,key=score):
        if len(chosen)>=budget:break
        take(r)
    return list(chosen)[:budget]

def propose(data,lengths,incumbent,max_sets,max_length,budget=12):
    # LP dual prices rank unseen columns. Estimated length is only used for
    # screening; the integer master always pays the measured geometry length.
    d,b=_data(data)
    _,lb=_pool(data,max_sets,max_length)
    A=np.array(list(lengths),float)
    L=np.array(list(lengths.values()))
    dual=linprog(L,A_eq=A.T,b_eq=d,method='highs')
    if not dual.success:return []
    price=dual.eqlin.marginals
    util=np.array([lb.get(r,sum(x*y for x,y in zip(r,b))) for r in lengths])/L
    scored=[]
    for r,bound in lb.items():
        if r in lengths:continue
        dist=np.sum(abs(A-r),axis=1)
        nearby=np.argsort(dist)[:4]
        eff=np.average(util[nearby],weights=1/(1+dist[nearby]))
        pred=bound/max(.05,eff)
        value=(np.dot(price,r)-pred)/pred
        adjacency=min(sum(abs(i-j) for i,j in zip(r,a)) for a in incumbent)
        scored.append((value+.025/(1+adjacency),r))
    return [r for _,r in sorted(scored,reverse=True)[:budget]]

def _spreads(k,limit):
    if not limit:return [k]
    q,r=divmod(k,limit)
    return [limit]*q+([r] if r else [])

def plans(data,lengths,max_layers,count=3,seconds=2.0):
    if not lengths:return []
    D=np.array([d for d in data['order'].values() if d>0],dtype=np.int64)
    ratios=list(lengths)
    A=np.array(ratios,dtype=np.int64).T
    L=np.array(list(lengths.values()),float)
    ub=np.array([min(int(d)//v for v,d in zip(r,D) if v) for r in ratios],float)
    eq=LinearConstraint(A,D,D)
    found={}
    def record(k):
        if k is None or not np.isfinite(k).all():return
        z=np.rint(k).astype(np.int64)
        if (z>=0).all() and np.array_equal(A@z,D):
            found[tuple(z)]=float(L@z)
    # Unit columns certify a fallback even if HiGHS has no incumbent at timeout.
    units={r.index(1):i for i,r in enumerate(ratios) if sum(r)==1}
    if len(units)==len(D):
        unit_cost=np.array([L[units[j]] for j in range(len(D))])
        # Generate different exact covers, then improve the best by MILP.
        savings=unit_cost@A-L
        order=sorted(range(len(ratios)),key=lambda j:-savings[j]/L[j])
        for forced in [None]+order:
            residual=D.copy()
            k=np.zeros(len(L),np.int64)
            if forced is not None:
                k[forced]=int(ub[forced])
                residual-=A[:,forced]*k[forced]
                if k[forced]==0:continue
            for j in order:
                if savings[j]<=1e-6:break
                copies=min(int(residual[i])//v for i,v in enumerate(ratios[j]) if v)
                if copies:
                    k[j]+=copies
                    residual-=copies*A[:,j]
            for j,i in units.items():k[i]+=residual[j]
            record(k)
    share=max(.04,seconds/max(1,count))
    banned=set()
    for step in range(max(1,count)):
        hi=ub.copy()
        if step and found:
            incumbent=min(found,key=found.get)
            choices=[j for j,v in enumerate(incumbent) if v and j not in banned]
            if not choices:break
            j=max(choices,key=lambda j:incumbent[j]*L[j])
            banned.add(j)
            hi[j]=max(0,incumbent[j]-max(1,incumbent[j]//4))
        sol=milp(L,integrality=1,bounds=Bounds(0,hi),constraints=eq,
                 options=dict(time_limit=share,mip_rel_gap=.00005,presolve=True))
        record(sol.x)
    result=[]
    for z in sorted(found,key=found.get)[:count]:
        result.append({r:_spreads(int(n),max_layers) for r,n in zip(ratios,z) if n})
    return result
