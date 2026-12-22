"""Shortest chain by kit count, terminal block and rotation, plus exact contact checks."""
import json,sys,time,math,os,traceback
from pathlib import Path as P
from v2_pool import folder,put
inp,start=sys.argv[1:];start=float(start)
sys.path[:0]=[str(P.cwd()/s)for s in ['vinh','checker','solver']]
from algorithms.tile_layout import Tile,_layout,_advance
from validate_layout import read_problem
from algorithms.raster_layout import improve_raster
from checker import check
from safety import margin_audit
data=json.loads(P(inp).read_bytes())
L,W,pieces=read_problem(data)
area=sum(p.quantity*p.area for p in pieces.values())
cap=min(int(L*W/area),3000//sum(p.quantity for p in pieces.values()))
clock=time.monotonic
log=dict(passes=0,mixed=0,accepted=0,rescue=False)
best=0;seed={'placements':[]};cache={};edges={}
def record():
    put('stats.json',log)
def accept(doc,source):
    global best,seed
    v=check(data,doc)
    if v['valid'] and v['n']>best and margin_audit(data,doc,required=1.0001)['margin_ok']:
        best=v['n'];seed=doc
        put('choice.json',doc)
        log.update(accepted=best,source=source)
        record()
def load():
    for p in sorted(folder().glob('[uv]*.json')):
        obj=json.loads(p.read_bytes())
        if p.name in cache and cache[p.name].extent<=obj['w']:continue
        doc=obj['layout']
        labels=sorted(set(r['set_id']for r in doc['placements']))
        if len(labels)!=obj['k']:continue
        label={s:i+1 for i,s in enumerate(labels)}
        for r in doc['placements']:r['set_id']=label[r['set_id']]
        t=Tile(obj['k'],obj['w'],doc,pieces,W)
        t.tag=p.stem
        cache[p.name]=t
    return sorted(cache.values(),key=lambda t:t.extent/t.sets)[:10]
def compose(lib,end):
    # A seam never overlaps more than half of either tile. Non-neighbours stay separated.
    states=[(t,v)for t in lib for v in (0,1)]
    transitions={}
    for i,(a,va)in enumerate(states):
        for j,(b,vb)in enumerate(states):
            key=(a,va,b,vb)
            if key not in edges and clock()<end:
                edges[key]=max(_advance(a,va,b,vb),a.extent-min(a.extent,b.extent)*.5+1.02)
            transitions[i,j]=edges.get(key,a.extent+1.02)
    dp=[{}for _ in range(cap+1)]
    for i,(t,v)in enumerate(states):
        if t.sets<=cap:dp[t.sets][i]=(0.,None)
    top=0;terminal=None
    for n in range(1,cap+1):
        if clock()>start+114:break
        for i,(off,prev)in dp[n].items():
            if off+states[i][0].extent>L+1e-7:continue
            if n>top or n==top and off+states[i][0].extent<width:
                top=n;terminal=i;width=off+states[i][0].extent
            for j,(t,_)in enumerate(states):
                m=n+t.sets
                if m<=cap and off+transitions[i,j]<dp[m].get(j,(math.inf,None))[0]:
                    dp[m][j]=(off+transitions[i,j],i)
    if not top:return
    path=[];n=top
    while n:
        t,v=states[terminal]
        off,terminal=dp[n][terminal]
        path.append((t,off,v));n-=t.sets
    path.reverse()
    tags=[t.tag for t,x,v in path]
    mixed=len(set(t[0]for t in tags))>1
    log.update(passes=log['passes']+1,options=list(cache),last=top,edges=len(edges))
    if mixed:log['mixed']=max(log['mixed'],top)
    if top>best:
        accept(_layout(*zip(*path)),'mixed' if mixed else 'chain_'+tags[0][0])
        if best==top:log['chain']=tags
    record()
try:
    last=None
    for tick in (69,83,99,109):
        while clock()<start+tick and not (folder()/'free').exists():time.sleep(.25)
        lib=load()
        ver=tuple((t.tag,t.extent)for t in lib)
        if lib and ver!=last:
            compose(lib,min(start+113,clock()+1.9));last=ver
        if tick==83 or (folder()/'free').exists() and not log['rescue']:
            if best*area<L*W*.74 and clock()<start+106:
                log['rescue']=True;record()
                try:
                    improve_raster(data,seed,{'n':best},deadline=min(clock()+5,start+112),
                        on_improvement=lambda pair:accept(pair[0],'raster'),multi_order=True)
                except Exception as e:log['raster_error']=repr(e)[:180]
                record()
        if (folder()/'free').exists() and (folder()/'finished').exists():break
        while clock()<start+tick and not (folder()/'finished').exists():time.sleep(.25)
    record()
except Exception:
    log['error']=traceback.format_exc()[-500:];record();raise

