"""Atomic block exchange, shared by separate interpreters. Coordinates are millimetres."""
import os,time,json,math
from pathlib import Path
def folder():return Path(os.environ['HV2_BANK'])
def put(name,obj):
    p=folder()/name
    t=p.with_suffix('.tmp')
    t.write_text(json.dumps(obj,default=float))
    t.replace(p)
def publish_u(data,blocks,api):
    for b in blocks:
        k=b['k']
        doc=api.sb.to_output(data,api.st.warm_doc(data,b['items'],k))
        put('u%d.json'%k,dict(k=k,w=b['length'],layout=doc))
def wrap_tiles(mod):
    orig=mod._solve_batch
    def solve(problem,pieces,jobs,seconds,workers,deadline):
        if (folder()/'free').exists():
            cpus=list(map(int,os.environ['HV2_CORES'].split(',')))
            os.sched_setaffinity(0,cpus)
            workers=len(cpus)
        tiles=orig(problem,pieces,jobs,seconds,workers,deadline)
        for t in tiles:
            p=folder()/('v%d.json'%t.sets)
            if p.exists() and json.loads(p.read_bytes())['w']<=t.extent:continue
            put(p.name,dict(k=t.sets,w=t.extent,layout=t.variants[0],placed=t.placed[0] if t.placed else []))
        return tiles
    mod._solve_batch=solve
def import_v(data,blocks,api,log,deadline):
    index={p['id']:i for i,p in enumerate(data['pieces'])}
    for path in sorted(folder().glob('v*.json')):
        if time.perf_counter()>deadline:break
        obj=json.loads(path.read_bytes())
        k=obj['k']
        if not obj['placed'] or k in blocks and blocks[k]['length']<=obj['w']:continue
        items=[dict(item_id=index[pid],transformation=dict(rotation=angle,translation=[x,y]))for pid,angle,x,y in obj['placed']]
        wide=dict(data,L=max(data['L'],math.ceil(obj['w']+1)))
        doc=api.st.warm_doc(wide,items,k)
        ok,v,_=api.parity.check_with_margin(wide,api.sb.to_output(wide,doc))
        if ok and v['n']==k:
            blocks[k]=dict(k=k,length=obj['w'],items=items,raw_solution=doc)
            log.append(k)
def schedule(data):
    p=data['pieces'];q=sum(x['quantity']for x in p)
    verts=sum(len(x.get('vertices',[]))*x['quantity']for x in p)
    disks=sum(x['quantity']for x in p if 'radius'in x)
    spans=[];thin=0
    for x in p:
        if 'radius'in x:spans.append(2*x['radius']);continue
        a,b=[max(v)-min(v)for v in zip(*x['vertices'])]
        spans.append(max(a,b))
        thin+=x['quantity']*(max(a,b)>8*min(a,b))
    # Complex boundaries need multiple tile search workers. Favor U for narrow shapes and disks.
    if q<=8 or disks*2>=q or thin*3>=q or max(spans)>8*min(spans):return 2
    if verts>1800 and verts/q<105:return 2
    return 1

