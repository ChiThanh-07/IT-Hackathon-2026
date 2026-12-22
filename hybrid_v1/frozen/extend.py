"""Run exactly one optional continuation on the current C checkpoint."""
import time
start=time.perf_counter()
from pathlib import Path
import sys,os,importlib,json
root=Path.cwd()
sys.path[:0]=[str(root/'solver/parity_i1'),str(root/'solver'),str(root/'checker')]
import parity_i1 as api
inp,base,output,mode,n,seed,limit=sys.argv[1:]
out=Path(output);limit=float(limit);n=int(n)
g=dict(adopted=False,before=n,detail={})
try:
    data=json.loads(Path(inp).read_bytes())
    doc=json.loads(Path(base).read_bytes())
    branch=importlib.import_module(mode)
    end=start+min(8.6,limit-1.8)
    if time.perf_counter() < end:
        ans=branch.search(data,doc,n,end,int(seed),api,g['detail'])
        if ans is not None:
            if time.perf_counter()<start+limit-1.25:
                if any(x['set_id']==0 for x in ans['placements']):
                    for x in ans['placements']:x['set_id']+=1
                ok,v,a=api.parity.check_with_margin(data,ans)
                g.update(proposal=int(v.get('n',0)),passed=bool(ok))
                if ok and g['proposal']>n:
                    api.parity.atomic_write_json(out,ans)
                    g['adopted']=True
                elif not ok:g['reject']=str(v.get('errors',[]))[:200]
            else:g['skip']='late'
    else:g['skip']='clock'
except Exception as exc:
    import traceback
    g['error']=traceback.format_exc()[-800:]
g['elapsed']=time.perf_counter()-start
out.with_suffix('.extra').write_text(json.dumps(g,default=str))

