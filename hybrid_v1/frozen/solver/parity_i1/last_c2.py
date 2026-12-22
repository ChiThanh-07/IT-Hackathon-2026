"""Last pass on validated blocks. Keep the initial checkpoint even if no tail fits."""
import time,math
def trim(data,blocks,n,ub,api,end,log):
 # For each left edge, find the earliest right edge holding all type quotas.
 # A subset of a valid tile preserves all internal separations.
 L=data['L'];gap=1.02;pieces=data['pieces']
 cap=min(ub,2500//sum(p['quantity']for p in pieces))
 if n>=cap:return None
 variants={}
 def store(k,x,w,items):
    if w<=L and (k not in variants or variants[k][0]>w):variants[k]=(w,x,items)
 for b in blocks:store(b['k'],0,b['length'],b['items'])
 for b in sorted(blocks,key=lambda x:x['k'],reverse=True):
    if b['k']<2 or time.perf_counter()>end:continue
    ext=[]
    for it in b['items']:
        p=pieces[it['item_id']];t=it['transformation']
        if 'radius' in p:
            x=t['translation'][0];a,z=x-p['radius'],x+p['radius']
        else:
            xs=api.core.transform(p['vertices'],t['rotation'],t['translation'])[:,0];a,z=float(xs.min()),float(xs.max())
        ext.append((a,z,it))
    starts=sorted(set(a for a,z,it in ext))
    ext.sort(key=lambda v:v[1])
    for x in starts:
        if time.perf_counter()>end:break
        by=[[]for p in pieces]
        for a,z,it in ext:
            if a>=x:by[it['item_id']].append((z,it))
        for k in range(1,min(len(g)//p['quantity'] for g,p in zip(by,pieces))+1):
            w=max(g[k*p['quantity']-1][0]for g,p in zip(by,pieces))-x
            if k not in variants or w<variants[k][0]-1e-6:
                store(k,x,w,[it for g,p in zip(by,pieces) for z,it in g[:k*p['quantity']]])
 if not variants:return None
 dp=[(-gap,0)]
 for j in range(1,cap+1):
    dp.append(min(((dp[j-k][0]+v[0]+gap,k)for k,v in variants.items() if k<=j),default=(math.inf,0)))
 j=max(i for i,(w,k)in enumerate(dp)if w<=L)
 log.update(trim_n=j,options=len(variants))
 if j<=n:return None
 ans=[];offset=0.;log['sequence']=[]
 while j:
    k=dp[j][1];w,x,items=variants[k];log['sequence'].append(k)
    for it in items:
        t=it['transformation'];u,v=t['translation']
        ans.append(dict(item_id=it['item_id'],transformation=dict(rotation=t['rotation'],translation=[u+offset-x,v])))
    offset+=w+gap;j-=k
 return ans

HOOK="""
                last=log['last_c2']=dict(before=best_n)
                try:
                    from last_c2 import trim
                    # Spend spare time on n+1 divisors and a complementary tile, not a repeat of every k.
                    available=work_deadline-time.perf_counter()-30.
                    if available>=10 and best_n<ub:
                        high=sum(len(p.get('vertices',[]))*p['quantity'] for p in data['pieces'])>1800
                        dense=max(blocks,key=lambda b:b['k']/b['length'])
                        aim=best_n+1
                        limit=min(max_pieces//npk,aim)
                        center=max(1,min(limit,round(56/npk)))
                        choices=[k for k in range(1,limit+1) if aim%k==0]
                        choices.sort(key=lambda k:(abs(k-center),-k))
                        picks=[]
                        for k in [aim%dense['k'],*choices,center,dense['k'],center+1,center-1]:
                            if 1<=k<=limit and k not in picks:picks.append(k)
                        picks=picks[:workers]
                        last.update(picks=picks,proxy=high and len(blocks)<2)
                        if picks:
                            pool,events=build_blocks_c1_i1(data,picks,time.perf_counter()+min(18.,available),
                               seed,folder,mode='B',round_tag='last',workers=workers,
                               use_i1a=use_i1a,use_i1b=use_i1b,
                               proxy_delta=PROXY_DEFAULT_DELTA if last['proxy'] else None)
                            last['events']=events
                            changes=[]
                            for k,b in pool.items():
                                if k not in blocks_by_k or b['length']<blocks_by_k[k]['length']:
                                    blocks_by_k[k]=b
                                    changes.append(k)
                            last['improved_k']=changes
                            if changes and time.perf_counter()<work_deadline-20:run_c2_and_adopt('last')
                    last['after_wave']=best_n
                    if time.perf_counter()<work_deadline-8:
                        extra=trim(data,blocks,best_n,ub,sys.modules[__name__],time.perf_counter()+.6,last)
                        if extra:
                            candidate=sb.to_output(data,st.warm_doc(data,extra,len(extra)//npk))
                            last['accepted']=update_incumbent(candidate,'trim_dp')
                    last['after']=best_n
                except Exception as exc:
                    last['error']=repr(exc)[:180]
"""

