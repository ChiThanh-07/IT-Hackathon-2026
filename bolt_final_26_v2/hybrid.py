"""Integer-feasible marker generation and local exchanges for BOLT Finals."""
from collections import Counter
from itertools import combinations_with_replacement, product
from functools import reduce
from math import ceil, floor, gcd
from planner import _spreads

def structured_covers(demands, cap, area_lengths, max_length=None, limit=24):
    """Find clean 1- and 2-marker exact covers where every marker has large sets.
    Returns ranked (ratio_a, k_a, ratio_b, k_b) tuples; ratio_b is None for 1-marker covers.
    """
    d=tuple(int(x) for x in demands)
    m=len(d)
    total_d=sum(d)
    cap=min(int(cap),total_d)
    if m==0 or cap<=0:return []
    al=tuple(float(x) for x in area_lengths)
    total_bound=sum(x*y for x,y in zip(d,al))
    def bound(r):return sum(x*y for x,y in zip(r,al))
    def fits(r):
        s=sum(r)
        return (0<s<=cap and all(0<=x<=v for x,v in zip(r,d))
                and (max_length is None or bound(r)<=max_length+1e-7))

    best={}
    def record(a,ka,b,kb):
        sa=sum(a)
        sb=sa if b is None else sum(b)
        ba=bound(a)
        bb=ba if b is None else bound(b)
        if b is not None and (kb*bb,sb,kb)>(ka*ba,sa,ka):
            a,ka,b,kb,sa,sb,ba,bb=b,kb,a,ka,sb,sa,bb,ba
        min_s=min(sa,sb)
        weighted_s=(sa*ka*ba+(0. if b is None else sb*kb*bb))/max(1e-9,total_bound)
        balance=min(ba,bb)/max(1e-9,max(ba,bb))
        div_a=sum(1 for x in a if x>0)/max(1,m)
        div_b=div_a if b is None else sum(1 for x in b if x>0)/max(1,m)
        weighted_div=(div_a*ka*ba+(0. if b is None else div_b*kb*bb))/max(1e-9,total_bound)
        tail_pen=0. if min_s>=4 else (4-min_s)*4.0
        score=min_s+0.6*weighted_s+1.5*balance+4.5*weighted_div+(0.5 if b is None else 0.0)-tail_pen
        key=(a,None) if b is None else (min(a,b),max(a,b))
        prev=best.get(key)
        if prev is None or score>prev[0]:
            best[key]=(score,(a,ka,b,kb))

    # 1-marker exact GCD covers.
    g_all=reduce(gcd,d)
    base_all=tuple(x//g_all for x in d)
    if sum(base_all)<=cap:
        for q in range(min(g_all,cap//sum(base_all)),0,-1):
            if g_all%q:continue
            r=tuple(q*x for x in base_all)
            if fits(r):record(r,g_all//q,None,0)

    # Generate balanced high-set candidates (proportional + floor/ceil + neighbors + GCD/subsets).
    cands=set()
    hi_n=cap if max_length is None else min(cap,max(1,int(max_length/max(1e-9,total_bound/total_d))+1))
    lo_n=max(1,min(hi_n,max(4,hi_n-3)))
    ns=sorted(set(range(lo_n,hi_n+1))|{max(1,min(hi_n,max(4,hi_n//2)))})
    for n in ns:
        target=[n*v/total_d for v in d]
        if m<=6:
            for r in product(*({floor(v),ceil(v)} for v in target)):
                if fits(r):cands.add(r)
        r0=[int(v) for v in target]
        for i in sorted(range(m),key=lambda j:r0[j]-target[j])[:n-sum(r0)]:
            r0[i]+=1
        r0=tuple(r0)
        if fits(r0):cands.add(r0)
        for i in range(m):
            for delta in (-1,1):
                r=list(r0);r[i]+=delta;rt=tuple(r)
                if fits(rt):cands.add(rt)
            for j in range(m):
                if i==j:continue
                r=list(r0);r[i]+=1;r[j]-=1;rt=tuple(r)
                if fits(rt):cands.add(rt)
    # Subset-balanced candidates catch clean asymmetric 2-marker splits.
    if 2<=m<=6:
        for mask in range(1,(1<<m)-1):
            w=[d[i] if mask&(1<<i) else 0 for i in range(m)]
            sw=sum(w)
            for n in {hi_n,max(4,hi_n-2),max(4,hi_n//2)}:
                if n>cap or n>sw:continue
                r=[n*v//sw for v in w]
                for i in sorted(range(m),key=lambda j:r[j]-n*w[j]/sw)[:n-sum(r)]:
                    r[i]+=1
                rt=tuple(r)
                if fits(rt):cands.add(rt)

    # Sweep k_a downward for each candidate to find exact GCD tail marker b.
    for a in cands:
        kmax=min(v//x for v,x in zip(d,a) if x)
        if kmax<1:continue
        if kmax<=1024:
            trials=range(kmax,0,-1)
        else:
            tset=set(range(kmax,max(0,kmax-120),-1))
            tset.update(max(1,kmax*i//200) for i in range(1,201))
            if g_all>1:
                step=max(1,(kmax//g_all)//120)*g_all
                tset.update(range(kmax-(kmax%g_all),0,-step))
            trials=sorted((k for k in tset if 1<=k<=kmax),reverse=True)
        for ka in trials:
            rem=tuple(v-ka*x for v,x in zip(d,a))
            if not any(rem):
                record(a,ka,None,0)
                continue
            g=reduce(gcd,rem)
            base=tuple(x//g for x in rem)
            sb=sum(base)
            if sb>cap:continue
            for q in range(min(g,cap//sb),0,-1):
                if g%q:continue
                b=tuple(q*x for x in base)
                if b==a:
                    record(a,ka+g//q,None,0)
                    break
                if fits(b):
                    record(a,ka,b,g//q)
                    break

    return [cover for _,cover in sorted(best.values(),key=lambda item:item[0],reverse=True)[:limit]]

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
