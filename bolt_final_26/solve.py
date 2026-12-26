"""BOLT Wallpaper v2.6 adaptation to mixed-size final-round cutting plans."""
import argparse
import os
from collections import Counter
import json
import logging
from math import isfinite
from pathlib import Path
from time import monotonic
import bolt
import check
import geometry
import planner
import hybrid
from renest import renest

log=logging.getLogger('bolt-final')

class Portfolio:
    def __init__(self,data,mode,sets,length):
        self.data,self.mode,self.sets,self.length=data,mode,sets,length
        self.checker=check.MarkerChecker(data)
        self.sizes=self.checker.sizes
        self.area_lengths=[self.checker.area[s]/data['W'] for s in self.sizes]
        self.demands=tuple(self.checker.order.values())
        self.cost={}
        self.layout={}
        self.source={}
        self.stats=Counter()
        self.tried=set()

    def bound(self,r):
        return sum(x*y for x,y in zip(self.area_lengths,r))

    def allowed(self,r):
        return (len(r)==len(self.sizes) and 0<sum(r)<=self.sets and
                all(0<=x<=d for x,d in zip(r,self.demands)) and
                (self.length is None or self.bound(r)<=self.length+1e-7))

    def offer(self,r,points,source):
        if not points:return False
        try:
            value=self.checker.validate_marker(points,r,self.mode,self.sets,self.length)
        except ValueError as exc:
            log.debug('%s %s rejected: %s',source,r,exc)
            self.stats['rejected']+=1
            return False
        if self.length is not None and value>self.length+1e-7:return False
        if value+1e-7>=self.cost.get(r,float('inf')):return False
        self.cost[r],self.layout[r],self.source[r]=value,points,source
        self.stats[source]+=1
        return True

    def screen(self,r,seeds,bands=128):
        if not self.allowed(r):return
        self.tried.add(r)
        fast=geometry.Screen(self.data,r,self.mode)
        trials=[]
        for seed in seeds:
            L,pose=fast.trial(seed,bands)
            if pose is not None:trials.append((L,seed,pose))
        for L,seed,pose in sorted(trials,key=lambda v:v[0])[:2]:
            raw=fast.emit(pose)
            tag='slates' if seed%3==2 else 'front'
            if not self.offer(r,geometry.compact(raw),tag):
                self.offer(r,raw,tag)

    def direct(self,r,seconds,seed):
        self.stats['wp26_calls']+=1
        try:
            raw=bolt.pack(self.data,r,self.mode,seconds,seed)
        except (ValueError,RuntimeError,OverflowError) as exc:
            log.warning('wp26 %s: %s',r,exc)
            return
        if raw:
            self.offer(r,raw,'wp26')
            self.offer(r,geometry.compact(raw),'wp26_compact')

    def combine(self,r,limit=2):
        # P1 repeat or P2 half-turn. The same transformation applies to
        # a complete block, so per-set direction constraints stay intact.
        pairs=[]
        for a in self.cost:
            b=tuple(j-i for i,j in zip(a,r))
            if b in self.cost:pairs.append((self.cost[a]+self.cost[b],a,b))
        for L,a,b in sorted(pairs)[:limit]:
            if L>self.cost.get(r,float('inf'))*1.12:break
            for flip in ([False] if self.mode=='fixed' else [False,True]):
                raw=geometry.join(self.layout[a],self.layout[b],self.cost[a],self.data['W'],flip)
                self.offer(r,raw,'p2' if flip else 'p1')

    def repair_end(self,r,visit):
        # WP26 pinned-core idea. Free the rightmost pieces and some small
        # fillers, not entire kits. Set orientation is inherited from pins.
        layout=self.layout[r]
        end=self.cost[r]
        cut=end*(.86,.76,.66)[(visit-1)%3]
        pinned=[]
        for i,p in enumerate(layout):
            v=p['vertices']
            right=max(x for x,y in v)
            area=(right-min(x for x,y in v))*(max(y for x,y in v)-min(y for x,y in v))
            if right<=cut and (area>.015*self.data['W']**2 or (i+visit)%3):
                pinned.append(i)
        if not pinned or len(pinned)==len(layout):return
        self.stats['endcap_calls']+=1
        candidate=renest(self.data,layout,self.mode,locked=pinned,
                         sets=self.sets,length=self.length,trials=3)
        self.offer(r,candidate,'pinned_end')
        self.offer(r,geometry.compact(candidate),'end_compact')

    def assemble(self,plan):
        markers,placements=[],[]
        for mid,(r,spreads) in enumerate(sorted(plan.items()),1):
            markers.append(dict(marker_id=mid,spreads=list(map(int,spreads))))
            placements.extend(dict(p,marker_id=mid) for p in self.layout[r])
        return dict(markers=markers,placements=placements)

def _write(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    tmp.replace(path)

def solve(data,out,mode='free',layers=None,sets=None,length=None,seconds=90,seed=42,
          columns=48,ratio=None):
    t0=monotonic()
    deadline=t0+seconds-min(seconds*.1,max(0,float(os.getenv("BOLT_FINAL_RESERVE","0"))))
    if not isfinite(seconds) or seconds<1 or columns<1:raise ValueError('Invalid budget')
    check._limits(mode,sets,length,layers)
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    total=sum(data['order'].values())
    # Search horizon is distinct from a user-imposed cap. Recommendations
    # below report only the limits needed by each actual solution.
    active=[s for s,n in data['order'].items() if n]
    pieces=sum(p['quantity'] for p in data['pieces'] if p['size'] in active)
    mean_pieces=pieces/max(1,len(active))
    recommended_search=max(6,min(14,round(190/max(1,mean_pieces))))
    cap=min(total,sets or (sum(ratio) if ratio else recommended_search))
    pool=Portfolio(data,mode,cap,length)
    units=[tuple(int(i==j) for i in range(len(pool.sizes))) for j in range(len(pool.sizes))]
    def remain():return deadline-monotonic()
    if ratio is not None:
        r=tuple(ratio)
        if not pool.allowed(r):raise ValueError('Invalid or infeasible ratio')
        pool.screen(r,[0,1,2,seed],220)
        if r in pool.cost and remain()>2:pool.repair_end(r,1)
        if remain()>=1:pool.direct(r,int(remain()),seed)
        if r not in pool.cost:raise ValueError('No feasible marker found')
        one=pool.assemble({r:[1]})
        _write(out/'marker.json',one)
        meta=dict(scope='single marker only',sizes=pool.sizes,ratio=r,length_mm=pool.cost[r],
                  efficiency_pct=100*pool.bound(r)/pool.cost[r],engine=pool.source[r],elapsed_s=monotonic()-t0)
        _write(out/'marker_metrics.json',meta)
        return meta

    raw=planner.candidates(data,cap,length,budget=max(columns,len(units)))
    ratios=list(dict.fromkeys(units+[tuple(map(int,r)) for r in raw]))
    for i,r in enumerate(ratios):
        if i>=len(units) and monotonic()>t0+.25*seconds:break
        pool.screen(r,[0,2,seed+3*i] if sum(r)==1 else [0,2])
    # A cap on table length can make the first skyline infeasible.
    # Rescue singleton columns with WP26 before declaring the order unsolved.
    for i,r in enumerate(units):
        if r not in pool.cost and pool.allowed(r):
            pool.screen(r,range(3,10),256)
            if r not in pool.cost and remain()>2:
                pool.direct(r,min(8,max(2,int(remain()/max(2,len(units))))),seed+i)
    pairs=hybrid.residual_pairs(pool,limit=8)
    for _,_,b,_ in pairs:
        if remain()<seconds*.65:break
        if b not in pool.tried:pool.screen(b,[0,2,seed+7],160)
    def optimize():
        if not pool.cost:return []
        return planner.plans(data,dict(pool.cost),layers,count=3,seconds=min(2.0,max(.12,remain()*.045)))
    plans=optimize()+list(hybrid.pair_plans(pairs,pool,layers))
    if not plans and remain()>1:
        for r in ratios:
            if remain()<1:break
            if r not in pool.cost and pool.allowed(r):pool.screen(r,range(3,8),220)
        plans=optimize()
    if not plans:
        raise ValueError('No verified exact plan found under these limits. Feasibility remains unknown.')
    archive={}
    def remember(options):
        return hybrid.select(archive,options,pool)
    history=[]
    def trace(step,choices):
        history.append(dict(stage=step,elapsed_s=round(monotonic()-t0,3),
                            fabric_m=hybrid.cost(choices[0],pool)/1000,
                            verified_ratios=len(pool.cost)))
    plans=remember(plans)
    trace('initial',plans)
    def improve(choices,step,columns_to_generate):
        # Generate complementary markers and dual-priced alternatives
        # after each change of measured lengths, including WP26 compression.
        cutoff=monotonic()+max(0,min(remain()*.2,seconds*.055))
        new=hybrid.exchange_targets(choices[0],pool,columns_to_generate//2,pool.tried)
        proposals=planner.propose(data,dict(pool.cost),choices[0],cap,length,
                                  budget=columns_to_generate+len(pool.tried)-len(pool.cost))
        extra=hybrid.residual_pairs(pool,limit=4)
        new.extend(b for _,_,b,_ in extra if b not in pool.tried)
        new.extend(b for b in proposals if b not in pool.tried)
        for j,r in enumerate(dict.fromkeys(new)):
            if j>=columns_to_generate or monotonic()>cutoff:break
            pool.screen(r,[0,2,seed+31*j+len(history)],164)
            if monotonic()<cutoff:pool.combine(r,limit=1)
        fresh=list(hybrid.pair_plans(extra,pool,layers))
        fresh.extend(hybrid.exchange(p,pool,layers) for p in choices)
        if remain()>.5:fresh.extend(optimize())
        result=remember(fresh)
        trace(step,result)
        return result
    # If ratios are severely restricted, distinct valid spread partitions
    # can still be offered, without counting a permutation as a new plan.
    if len(plans)<3:
        alternatives=[]
        for opt in plans:
            for r,spreads in opt.items():
                n=max(spreads)
                if n<2:continue
                rest=list(spreads)
                rest.remove(n)
                for a in sorted({1,n//2,n//3}):
                    if a<=0:continue
                    alt=dict(opt)
                    alt[r]=sorted(rest+[n-a,a],reverse=True)
                    alternatives.append(alt)
        plans=remember(alternatives)
    # Keep a valid incumbent available while the more expensive searches run.
    def save(plans,final=False):
        results=[]
        for i,p in enumerate(plans,1):
            solution=pool.assemble(p)
            metrics=check.check(data,solution,mode,layers,sets,length)
            metrics['sources']=[pool.source[r] for r in sorted(p)]
            metrics['limits']=dict(layers=layers or max(max(k) for k in p.values()),
                                   sets=sets or max(map(sum,p)),length_mm=length or max(pool.cost[r] for r in p))
            metrics['file']=f'plan_{i}.json'
            _write(out/metrics['file'],solution)
            results.append(metrics)
        report=dict(mode=mode,sizes=pool.sizes,seed=seed,seconds_requested=seconds,
                    elapsed_s=monotonic()-t0,verified_ratios=len(pool.cost),statistics=dict(pool.stats),
                    complete=final,three_options=len(results)>=3,plans=results,
                    distinct_layer_plans=len({hybrid.signature(p) for p in plans}),
                    history=history,search_cap=cap,
                    savings_from_initial_m=history[0]['fabric_m']-results[0]['fabric_m'])
        report['suggested_ratio']=max(results[0]['markers'],key=lambda m:m['layers']*m['length_m'])['ratio']
        report['elapsed_min']=report['elapsed_s']/60
        _write(out/'report.json',report)
        log.info('%d plans, %d ratios, best %.3f m / %.3f%%, %.1fs',len(results),len(pool.cost),
                 results[0]['fabric_m'],results[0]['efficiency_pct'],report['elapsed_s'])
        return report
    save(plans)
    if remain()>1:plans=improve(plans,'column exchange',12)
    for r in list(dict.fromkeys(r for p in plans for r in p)):
        if remain()<1:break
        pool.combine(r)
    visits=Counter()
    iteration=0
    stale=0
    while remain()>=2.0:
        plans=remember(plans)
        # Marginal recoverable waste in millimetres of roll, weighted by
        # number of layers. Diversify across the best three plans.
        scores=Counter()
        for rank,p in enumerate(plans):
            for r,k in p.items():
                loss=max(.001,pool.cost[r]-pool.bound(r))
                scores[r]=max(scores[r],loss*sum(k)/(1+rank)/(1+visits[r])**1.6)
        if not scores:break
        r=max(scores,key=scores.get)
        # Explore high-volume alternatives outside the incumbent basis to
        # avoid permanently suppressing a mix that screened poorly.
        if (iteration%4==2 or stale>=2) and len(pool.cost)>len(scores):
            nearby=[a for a in pool.cost if a not in scores and not visits[a] and sum(a)>1]
            if nearby:
                r=max(nearby,key=lambda a:pool.bound(a)/pool.cost[a]*
                      (1+.05*min(1,min(d//x for d,x in zip(pool.demands,a) if x)*sum(a)/sum(pool.demands))))
        iteration+=1
        visits[r]+=1
        sub_seed=(seed+1009*iteration)%2000000000
        before=pool.cost.get(r,float('inf'))
        pool.screen(r,range(sub_seed,sub_seed+3),192+(iteration%3)*32)
        if remain()>3 and (visits[r]>1 or iteration%2==1):
            pool.repair_end(r,visits[r])
        share=scores[r]/max(.001,sum(scores.values()))
        window=min(int(remain()-.65),max(8,min(28,int(seconds*(.09+.20*share)))))
        if window<1:break
        pool.direct(r,window,sub_seed)
        # Re-price the same ratio in every plan; never throw away an
        # incumbent merely because MILP stopped at its time limit.
        gain=before-pool.cost[r]
        stale=stale+1 if gain<.01 else 0
        if remain()>1.2 and (gain>.01 or iteration%2==0):
            plans=improve(plans,f'wp26 round {iteration}',6 if stale<2 else 12)
            save(plans)
        if iteration>=max(4,int(seconds/2)):break
    plans=remember(optimize())
    plans=remember([hybrid.exchange(p,pool,layers) for p in plans])
    trace('final',plans)
    return save(plans,True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description='BOLT Wallpaper 2.6 / cutting plan')
    ap.add_argument('input',type=Path)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--mode',choices=['fixed','set','free'],default='free')
    ap.add_argument('--ratio',help='Single marker, e.g. S=2,M=1,L=1,XL=0')
    for k in ('sets','layers'):ap.add_argument('--'+k,type=int)
    ap.add_argument('--length',type=float,help='Table length cap in mm')
    ap.add_argument('--seconds',type=float,default=90)
    ap.add_argument('--columns',type=int,default=48)
    ap.add_argument('--seed',type=int,default=42)
    args=vars(ap.parse_args())
    file=args.pop('input')
    data=json.loads(file.read_text(encoding='utf-8-sig'))
    if args['out'] is None:args['out']=Path('runs')/(file.stem+'_'+args['mode'])
    if args['ratio'] is not None:
        mapped=dict(x.split('=') for x in args['ratio'].split(','))
        if not set(mapped)<=set(s for s,v in data['order'].items() if v):ap.error('Unknown size')
        args['ratio']=tuple(int(mapped.get(s,0)) for s,v in data['order'].items() if v)
    logging.basicConfig(level=logging.INFO,format='%(message)s')
    report=solve(data,**args)
    if 'plans' in report and not report['three_options']:
        log.warning('Fewer than 3 distinct verified options. See report.json.')
    print(args['out'].resolve())
