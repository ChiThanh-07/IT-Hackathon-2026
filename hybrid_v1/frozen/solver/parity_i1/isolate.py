"""One deterministic route per input. Run all new search in a disposable process."""
import json, os, sys, math, time, subprocess, importlib
from pathlib import Path
def route(data):
    def rectangle(p):
        pts=p.get('vertices',())
        return len(pts)==4 and len({x for x,y in pts})==len({y for x,y in pts})==2
    ps=data['pieces']
    if all(rectangle(p) for p in ps):return 'R'
    if len(ps)<=3 and all('vertices' in p for p in ps):
        from shapely.geometry import Polygon
        for p in ps:
            if len(p['vertices'])>=6:
                g=Polygon(p['vertices'])
                if g.area<.9*g.convex_hull.area:return 'M'
    return 'D' if all('radius' in p for p in ps) else 'O'
def solve(data,blocks,items,target,deadline,seed,api,log):
    mode=route(data)
    log.update(mode=mode,ran=True)
    args=dict(data=data,blocks=[dict(k=b['k'],items=b['items'],length=b['length']) for b in blocks],
              items=items,target=target,deadline=deadline-.3,seed=seed)
    start=time.perf_counter()
    raw=json.dumps(args,allow_nan=False).encode()
    try:
        p=subprocess.run([sys.executable,str(Path(__file__).resolve())],input=raw,capture_output=True,
                         timeout=max(.01,deadline-time.perf_counter()+.4))
        if p.returncode:
            log.update(reason='child_error',rc=p.returncode,msg=p.stderr.decode(errors='replace')[-220:])
            return None
        result=json.loads(p.stdout)
        log.update(result['log'])
        return result['items']
    except subprocess.TimeoutExpired:
        log.update(reason='child_timeout')
        return None
    finally:
        log['child_s']=round(time.perf_counter()-start,4)
if __name__=='__main__':
    root=Path(__file__).resolve().parent
    sys.path[:0]=[str(root),str(root.parent),str(root.parent.parent/'checker')]
    import parity_i1 as api
    args=json.load(sys.stdin);log={}
    mode=route(args['data'])
    mod=importlib.import_module({'R':'rectfinal','M':'starfinal','D':'disks'}[mode])
    import contextlib
    with contextlib.redirect_stdout(sys.stderr):
        items=mod.search(**args,api=api,log=log)
    print(json.dumps(dict(log=log,items=items),allow_nan=False,default=lambda x:x.item() if hasattr(x,'item') else str(x)))

