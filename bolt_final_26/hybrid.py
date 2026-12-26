"""Integer-feasible marker generation and local exchanges for BOLT Finals."""
from collections import Counter
from itertools import combinations_with_replacement
from functools import reduce
from math import gcd
from planner import _spreads

def residual_pairs(pool, limit=12):
    """Complete a measured main marker with one proportional tail.
    If demand - k*a = g*u, a tail q*u repeated g/q times works for q | g.
    Do not assume a nominal utilization is achievable.
    """
    d=pool.demands
    rated={}
    for a,L in pool.cost.items():
        kmax=min(x//y for x,y in zip(d,a) if y)
        if kmax<1:continue
        # Very large orders: concentrate on the high-layer candidates.
        trials=range(kmax,0,-1) if kmax<=512 else sorted(
            set(range(kmax-50,kmax+1))|{max(1,kmax*i//120) for i in range(1,121)},reverse=True)
        for k in trials:
            residual=tuple(x-k*y for x,y in zip(d,a))
            g=reduce(gcd,residual)
            if not g:continue
            base=tuple(x//g for x in residual)
            if sum(base)>pool.sets:continue
            for q in range(1,min(g,pool.sets//sum(base))+1):
                if g%q:continue
                b=tuple(q*x for x in base)
                if b==a or not pool.allowed(b):continue
                h=g//q
                # Rank by a prediction only. Final cost uses measured layouts.
                predicted=pool.cost.get(b,pool.bound(b)/min(.89,.68+.03*sum(b)))
                score=L*k+predicted*h
                key=(a,k,b,h)
                rated[key]=score
    # Keep additional unseen complements even if many measured pairs exist.
    known=[]; new=[]; seen=set()
    for key in sorted(rated,key=rated.get):
        a,k,b,h=key
        if b in pool.cost:
            if len(known)<limit:known.append(key)
        elif b not in seen and len(new)<limit:
            new.append(key);seen.add(b)
        if len(known)>=limit and len(new)>=limit:break
    return known+new

def pair_plans(pairs,pool,layers):
    for a,k,b,h in pairs:
        if a in pool.cost and b in pool.cost and a!=b:
            yield {a:_spreads(k,layers),b:_spreads(h,layers)}

def exchange_targets(plan,pool,budget,excluded):
    """A+B -> C+D at equal layer depth. Generate only the missing D."""
    scores={}
    for a,b in combinations_with_replacement(plan,2):
        depth=sum(plan[a])//2 if a==b else min(sum(plan[a]),sum(plan[b]))
        if depth<1:continue
        for c,L in pool.cost.items():
            d=tuple(x+y-z for x,y,z in zip(a,b,c))
            if d in pool.cost or d in excluded or not pool.allowed(d):continue
            possible=(pool.cost[a]+pool.cost[b]-L-pool.bound(d))*depth
            if possible>0:scores[d]=max(scores.get(d,0),possible)
    return sorted(scores,key=scores.get,reverse=True)[:budget]

def exchange(plan,pool,layers,steps=10):
    """Steepest descent over measured pairs, preserving demand by construction."""
    k=Counter({r:sum(v) for r,v in plan.items()})
    for _ in range(steps):
        gain=1e-6
        move=None
        for a,b in combinations_with_replacement(k,2):
            h=k[a]//2 if a==b else min(k[a],k[b])
            if not h:continue
            for c,L in pool.cost.items():
                d=tuple(x+y-z for x,y,z in zip(a,b,c))
                if d not in pool.cost:continue
                delta=(pool.cost[a]+pool.cost[b]-L-pool.cost[d])*h
                if delta>gain:
                    gain=delta;move=(a,b,c,d,h)
        if move is None:break
        a,b,c,d,h=move
        k[a]-=h;k[b]-=h;k[c]+=h;k[d]+=h
        k=+k
    return {r:_spreads(n,layers) for r,n in k.items()}

def cost(plan,pool):
    return sum(pool.cost[r]*sum(k) for r,k in plan.items())

def signature(plan):
    return tuple(sorted((r,sum(v)) for r,v in plan.items()))

def select(archive,options,pool,number=3):
    """Prefer different marker mixes over cosmetic changes of spread partition."""
    for p in options:
        if not p:continue
        counts=tuple(sum(r[i]*sum(k) for r,k in p.items()) for i in range(len(pool.demands)))
        if counts!=pool.demands:raise ValueError('Internal order mismatch')
        key=tuple(sorted((r,tuple(sorted(k,reverse=True))) for r,k in p.items()))
        archive[key]=p
    ordered=sorted(archive.values(),key=lambda p:(cost(p,pool),sum(map(len,p.values())),len(p)))
    chosen=[];seen=set();alternates=[]
    for p in ordered:
        key=signature(p)
        if key not in seen:
            seen.add(key);chosen.append(p)
            if len(chosen)==number:return chosen
        else:alternates.append(p)
    return (chosen+alternates)[:number]
