"""Integer-feasible marker generation and local exchanges for BOLT Finals."""
from collections import Counter
from itertools import combinations_with_replacement, product
from functools import reduce
from math import ceil, floor, gcd
from planner import _spreads

def structured_covers(demands, cap, area_lengths, max_length=None, limit=24, _fast=False):
    """Find clean 1- and 2-marker exact covers where every marker has large sets & high size diversity.
    Returns ranked (ratio_a, k_a, ratio_b, k_b) tuples; ratio_b is None for 1-marker covers.
    Strongly penalizes partial-size / pure-size tails (div_b < 0.75) so all-size balanced covers rank first.
    """
    d=tuple(int(x) for x in demands)
    m=len(d)
    total_d=sum(d)
    cap=min(int(cap),total_d)
    if m==0 or cap<=0 or total_d<=0:return []
    al=tuple(float(x) for x in area_lengths)
    total_bound=sum(x*y for x,y in zip(d,al))
    d_prop=tuple(v/total_d for v in d)
    active_m=sum(1 for v in d if v>0)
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
        denom_m=max(1,active_m)
        div_a=sum(1 for x in a if x>0)/denom_m
        div_b=div_a if b is None else sum(1 for x in b if x>0)/denom_m
        min_div=min(div_a,div_b)
        weighted_div=(div_a*ka*ba+(0. if b is None else div_b*kb*bb))/max(1e-9,total_bound)
        imb_a=sum(abs(x/max(1,sa)-p) for x,p in zip(a,d_prop))
        imb_b=imb_a if b is None else sum(abs(x/max(1,sb)-p) for x,p in zip(b,d_prop))
        weighted_imb=(imb_a*ka*ba+(0. if b is None else imb_b*kb*bb))/max(1e-9,total_bound)
        tail_pen=0. if min_s>=4 else (4-min_s)*4.5
        partial_pen=0.0
        all_size_bonus=0.0
        if active_m>=2:
            if min_div<0.75-1e-9:
                partial_pen=6.0+(0.75-min_div)*20.0
            elif min_div<1.0-1e-9:
                partial_pen=(1.0-min_div)*6.0
            else:
                all_size_bonus=3.0
        set_term=0.75*min(min_s,10)+0.45*min(weighted_s,12)
        score=(set_term+1.5*balance+4.5*weighted_div+all_size_bonus
               -2.2*weighted_imb+(1.0 if b is None else 0.0)-tail_pen-partial_pen)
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

    # Generate balanced high-set candidates across every set count from active_m..hi_n.
    cands=set()
    hi_n=cap if max_length is None else min(cap,max(1,int(max_length/max(1e-9,total_bound/total_d))+1))
    lo_n=max(1,min(hi_n,max(active_m,4)))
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

    # Full all-positive enumeration for <=4 active sizes (catches every clean all-size 2-marker cover).
    active_idx=[i for i,v in enumerate(d) if v>0]
    if not _fast and 2<=len(active_idx)<=4 and hi_n<=18:
        all_pos=[]
        am=len(active_idx)
        def _gen_pos(rem_n,pos,cur):
            if pos==am-1:
                idx=active_idx[pos]
                if 1<=rem_n<=d[idx]:
                    cur[idx]=rem_n
                    rt=tuple(cur)
                    if fits(rt):all_pos.append(rt)
                return
            idx=active_idx[pos]
            hi_v=min(rem_n-(am-1-pos),d[idx])
            for v in range(1,hi_v+1):
                cur[idx]=v
                _gen_pos(rem_n-v,pos+1,cur)
        buf=[0]*m
        for n in range(am,hi_n+1):
            _gen_pos(n,0,buf)
        if len(all_pos)>420:
            all_pos.sort(key=lambda r:sum(abs(x/sum(r)-p) for x,p in zip(r,d_prop)))
            all_pos=all_pos[:420]
        cands.update(all_pos)

    # Subset-balanced candidates catch clean asymmetric 2-marker splits (e.g. 3-size + 4-size).
    if 2<=m<=6:
        sub_ns={hi_n,max(4,hi_n-1),max(4,hi_n-2),max(4,hi_n//2)}
        for mask in range(1,(1<<m)-1):
            w=[d[i] if mask&(1<<i) else 0 for i in range(m)]
            sw=sum(w)
            if sw<=0:continue
            for n in sub_ns:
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


def tail_free_covers(demands, cap, area_lengths, max_length=None, limit=12):
    """Find clean all-size / >=75%-size 1-, 2-, and 3-marker exact covers.
    Returns ranked tuples of ((ratio, layers), ...) covering demands exactly.
    """
    d=tuple(int(x) for x in demands)
    m=len(d)
    total_d=sum(d)
    cap=min(int(cap),total_d)
    if m==0 or cap<=0 or total_d<=0:return []
    al=tuple(float(x) for x in area_lengths)
    total_bound=max(1e-9,sum(x*y for x,y in zip(d,al)))
    d_prop=tuple(v/total_d for v in d)
    active_m=max(1,sum(1 for v in d if v>0))
    def bound(r):return sum(x*y for x,y in zip(r,al))
    def fits(r):
        s=sum(r)
        return (0<s<=cap and all(0<=x<=v for x,v in zip(r,d))
                and (max_length is None or bound(r)<=max_length+1e-7))

    best={}
    def record_entries(entries):
        agg=Counter()
        for r,k in entries:
            if k>0:agg[r]+=k
        if not agg:return
        items=sorted(agg.items(),key=lambda kv:kv[1]*bound(kv[0]),reverse=True)
        min_s=min(sum(r) for r,_ in items)
        divs=[sum(1 for x in r if x>0)/active_m for r,_ in items]
        min_div=min(divs)
        w_div=sum(dv*k*bound(r) for dv,(r,k) in zip(divs,items))/total_bound
        w_imb=sum(sum(abs(x/max(1,sum(r))-p) for x,p in zip(r,d_prop))*k*bound(r) for r,k in items)/total_bound
        partial_pen=0.0
        if active_m>=2:
            if min_div<0.75-1e-9:partial_pen=6.0+(0.75-min_div)*20.0
            elif min_div<1.0-1e-9:partial_pen=(1.0-min_div)*5.0
        all_bonus=3.0 if (active_m>=2 and min_div>=1.0-1e-9) else 0.0
        tail_pen=0.0 if min_s>=4 else (4-min_s)*4.5
        score=(0.75*min(min_s,10)+4.5*w_div+all_bonus-2.0*w_imb
               -0.85*len(items)-tail_pen-partial_pen)
        key=tuple(sorted(agg.keys()))
        prev=best.get(key)
        if prev is None or score>prev[0]:
            best[key]=(score,tuple(items))

    # 1) Seed with clean 1/2-marker covers.
    sc2=structured_covers(d,cap,al,max_length=max_length,limit=max(limit,16))
    all_size_2=0
    for a,ka,b,kb in sc2:
        entries=[(a,ka)] if b is None else [(a,ka),(b,kb)]
        record_entries(entries)
        da=sum(1 for x in a if x>0)/active_m
        db=da if b is None else sum(1 for x in b if x>0)/active_m
        if min(da,db)>=1.0-1e-9 and min(sum(a),sum(a) if b is None else sum(b))>=4:
            all_size_2+=1

    # 2) If few all-size 2-marker covers exist, search clean 3-marker all-size covers.
    if active_m>=2 and all_size_2<4:
        anchors=[]
        hi_n=cap if max_length is None else min(cap,max(1,int(max_length/max(1e-9,total_bound/total_d))+1))
        for n in range(max(active_m,4),hi_n+1):
            target=[n*v/total_d for v in d]
            r0=[int(v) for v in target]
            for i in sorted(range(m),key=lambda j:r0[j]-target[j])[:n-sum(r0)]:
                r0[i]+=1
            rt=tuple(r0)
            if fits(rt) and all(rt[i]>0 for i in range(m) if d[i]>0):
                anchors.append(rt)
            if m<=4:
                for r in product(*({max(1 if d[i]>0 else 0,floor(v)),ceil(v)} for i,v in enumerate(target))):
                    if fits(r) and all(r[i]>0 for i in range(m) if d[i]>0):
                        anchors.append(r)
        anchors=list(dict.fromkeys(anchors))
        anchors.sort(key=lambda r:(sum(abs(x/sum(r)-p) for x,p in zip(r,d_prop)),-sum(r)))
        for a in anchors[:5]:
            kmax=min(v//x for v,x in zip(d,a) if x)
            if kmax<3:continue
            cand_ks=[]
            lo_k=max(1,int(0.30*kmax))
            hi_k=max(lo_k,kmax-1)
            for ka in range(hi_k,lo_k-1,-1):
                rem=tuple(v-ka*x for v,x in zip(d,a))
                if not all(rem[i]>0 for i in range(m) if d[i]>0):continue
                g=reduce(gcd,rem)
                if g>=5 or len(cand_ks)<4:
                    cand_ks.append((g,ka,rem))
            cand_ks.sort(key=lambda t:(t[0],t[1]),reverse=True)
            for _,ka,rem in cand_ks[:4]:
                for b,kb,c,kc in structured_covers(rem,cap,al,max_length=max_length,limit=4,_fast=True):
                    if b is None or c is None:continue
                    if min(sum(b),sum(c))<4:continue
                    if min(sum(1 for x in b if x>0),sum(1 for x in c if x>0))/active_m<0.75-1e-9:continue
                    record_entries([(a,ka),(b,kb),(c,kc)])

    return [entries for _,entries in sorted(best.values(),key=lambda item:item[0],reverse=True)[:limit]]


def tail_repair_ratios(plan, pool, cap, limit=6):
    """Given a Plan #1 with weak/fragmented/skyline tails, compute combined tail demand
    (plus optionally borrowing k layers from the dominant marker) and return ranked exact
    1-marker or 2-marker all-size replacement ratios to replace ALL weak tails cleanly.
    """
    if not plan or cap<=0:return []
    d=tuple(int(x) for x in pool.demands)
    m=len(d)
    total_d=max(1,sum(d))
    d_prop=tuple(v/total_d for v in d)
    active_m=max(1,sum(1 for v in d if v>0))
    spyrrow_set=getattr(pool,'spyrrow_ratios',set())
    use_cap=min(int(cap),int(pool.sets),total_d)

    layers_map={r:sum(v) for r,v in plan.items() if sum(v)>0}
    if not layers_map:return []
    fabric={r:pool.cost[r]*k for r,k in layers_map.items()}
    total_f=max(1e-9,sum(fabric.values()))
    eta={r:pool.bound(r)/max(1e-9,pool.cost[r]) for r in layers_map}
    div_map={r:sum(1 for x in r if x>0)/active_m for r in layers_map}

    dom_r=max(layers_map,key=lambda r:fabric[r])
    dom_eta=eta[dom_r]
    k_dom=layers_map[dom_r]

    weak_tails=[]
    for r in layers_map:
        if r==dom_r:continue
        is_skyline=(r not in spyrrow_set)
        is_weak=(dom_eta-eta[r]>0.018)
        is_partial=(active_m>=3 and div_map[r]<0.75-1e-9)
        is_frag=(len(layers_map)>=3 and fabric[r]<0.35*total_f)
        if is_skyline or is_weak or is_partial or is_frag:
            weak_tails.append(r)

    if not weak_tails:
        if len(layers_map)>=3:
            weak_tails=[r for r in layers_map if r!=dom_r]
        else:
            return []

    tail_dem=tuple(sum(r[i]*layers_map[r] for r in weak_tails) for i in range(m))
    if not any(tail_dem):return []

    scores={}
    def add_cand(r,bonus,partner_div=1.0,partner_min_s=6):
        if r in layers_map or not pool.allowed(r):return
        sr=sum(r)
        if sr>use_cap or sr<=0:return
        dr=sum(1 for x in r if x>0)/active_m
        min_d=min(dr,partner_div)
        imb=sum(abs(x/max(1,sr)-p) for x,p in zip(r,d_prop))
        unseen_bonus=2.2 if r not in spyrrow_set else 0.0
        if active_m>=2:
            if min_d<0.75-1e-9:
                div_term=-4.0-12.0*(0.75-min_d)
            elif min_d<1.0-1e-9:
                div_term=2.5*dr-1.5*(1.0-min_d)
            else:
                div_term=5.5*dr+3.0
        else:
            div_term=3.0
        size_term=0.65*min(sr,10)-max(0,4-min(sr,partner_min_s))*4.0
        sc=bonus+div_term+size_term-2.0*imb+unseen_bonus
        prev=scores.get(r)
        if prev is None or sc>prev:
            scores[r]=sc

    # 1) Exact 1-marker replacement by borrowing b_k layers from dominant marker dom_r.
    if k_dom<=600:
        b_trials=range(0,k_dom+1)
    else:
        bset=set(range(0,min(k_dom+1,80)))
        bset.update(range(max(0,k_dom-80),k_dom+1))
        bset.update(k_dom*i//160 for i in range(1,160))
        b_trials=sorted(bset)
    for bk in b_trials:
        aug=tuple(tail_dem[i]+bk*dom_r[i] for i in range(m))
        if not any(aug):continue
        g=reduce(gcd,aug)
        base=tuple(x//g for x in aug)
        sb=sum(base)
        if sb>use_cap:continue
        p_div=1.0 if bk==k_dom else div_map[dom_r]
        p_s=use_cap if bk==k_dom else sum(dom_r)
        found_q=0
        for q in range(min(g,use_cap//sb),0,-1):
            if g%q:continue
            cand=tuple(q*x for x in base)
            if cand!=dom_r and pool.allowed(cand):
                add_cand(cand,bonus=6.5,partner_div=p_div,partner_min_s=min(sum(cand),p_s))
                found_q+=1
                if found_q>=2:break

    # 2) Exact 2-marker structured covers for tail_dem, borrowed aug_dem, and full order.
    probe_dems=[tail_dem]
    for frac_k in (k_dom,k_dom//2,k_dom//3,(2*k_dom)//3):
        if frac_k>0:
            aug=tuple(tail_dem[i]+frac_k*dom_r[i] for i in range(m))
            if any(aug) and aug not in probe_dems:
                probe_dems.append(aug)
    if d not in probe_dems:
        probe_dems.append(d)

    for dem in probe_dems:
        dem_bonus=4.2 if dem==d else (3.8 if dem==tail_dem else 3.2)
        for a,ka,b,kb in structured_covers(dem,use_cap,pool.area_lengths,max_length=pool.length,limit=8):
            da=sum(1 for x in a if x>0)/active_m
            db=da if b is None else sum(1 for x in b if x>0)/active_m
            min_d=min(da,db)
            min_s=sum(a) if b is None else min(sum(a),sum(b))
            b_adj=dem_bonus+(1.2 if b is None else 0.0)
            add_cand(a,bonus=b_adj,partner_div=min_d,partner_min_s=min_s)
            if b is not None:
                add_cand(b,bonus=b_adj,partner_div=min_d,partner_min_s=min_s)

    # 3) Fallback 3-marker all-size covers if fewer than limit high-diversity ratios exist.
    good_cnt=sum(1 for r in scores if sum(1 for x in r if x>0)/active_m>=0.75-1e-9)
    if good_cnt<limit:
        for entries in tail_free_covers(d,use_cap,pool.area_lengths,max_length=pool.length,limit=6):
            min_d=min(sum(1 for x in r if x>0)/active_m for r,_ in entries)
            min_s=min(sum(r) for r,_ in entries)
            for r,_ in entries:
                add_cand(r,bonus=2.5,partner_div=min_d,partner_min_s=min_s)

    return sorted(scores,key=scores.get,reverse=True)[:limit]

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
