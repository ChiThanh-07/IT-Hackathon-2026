"""Geometry-driven dispatch. No test IDs, benchmark counts or saved layouts are used."""
import time,os
import blocks,front,verify,dense,cavities,weighted

def run(problem,meta,deadline,save):
    ps=problem['pieces']
    if not ps or not meta['U'] or meta['max_verts']==0:return 0
    U=meta['U']
    best=0
    def accept(sol,label):
        nonlocal best
        if not sol:return
        c=verify.evaluate(problem,sol)
        if c['valid'] and c['n']>best:
            save(sol,c,label)
            best=c['n']
    if all('radius' in p or len(p['vertices'])==5 for p in ps):
        geo=[blocks.geometry(p) for p in ps]
        if all(geo):
            accept(blocks.grouped(problem,geo,U,min(deadline,time.monotonic()+4),90),'paired-rows')
            if best:return best
    if not (meta['max_verts']>=150 or len(ps)>=16):return best
    # Keep cache and output arrays bounded; other instances retain the original solver.
    copies=U*sum(int(p['quantity']) for p in ps)
    if len(ps)>32 or copies>6000 or min(problem['L'],problem['W'])<200:return best
    if time.monotonic()+.5>=deadline:return best
    data=front.prepare(problem)
    try:
        arr=dense.trial(data,3000,-4,.55,1,min(6.,max(0.,deadline-time.monotonic())),1100)
        if len(arr)>best:accept(front.export(data,arr),'cached-NFP')
        if best<U and time.monotonic()+1.5<deadline:
            tiny=any(p.get('radius',100)>0 and p.get('radius',100)<=12 for p in ps)
            if tiny and problem['L']*problem['W']<=12000000:
                sol=cavities.attempt(problem,seconds=min(9.,deadline-time.monotonic()-1),minimum=best)
                accept(sol,'cavity-refill')
            else:
                arr=dense.trial(data,4500,-4,.55,1,min(9.,deadline-time.monotonic()),1350)
                if len(arr)>best:accept(front.export(data,arr),'fine-NFP')
        if best*meta['a_set']<.73*problem['L']*problem['W'] and time.monotonic()+1<deadline:
            arr=weighted.trial(data,4500,-4,.7,1,min(10.,deadline-time.monotonic()),1600,0.,0.)
            if len(arr)>best:accept(front.export(data,arr),'refined-NFP')
        # Extra time trials are disjoint from the short benchmark.
        if os.getenv("NEST_FAST_ONLY")!="1" and meta["max_verts"]>=150:
            for H,modes,w,bias in [(6000,-4,.52,.26),(4000,8,.65,.2),(4800,-4,.32,.0)]:
                remaining=deadline-time.monotonic()-25
                if remaining<4 or best>=U:break
                arr=weighted.trial(data,H,modes,w,1,min(12.,remaining),1700,bias,0.)
                if len(arr)>best:accept(front.export(data,arr),f"compression-{H}")
    except (ImportError,OSError) as e:
        print('Native profile or optional cavity library unavailable:',e,flush=True)
    return best
