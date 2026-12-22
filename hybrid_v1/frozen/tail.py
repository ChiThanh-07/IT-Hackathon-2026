"""Apply a timed suffix to the shared, verified G2 prefix."""
import sys,json,os,time,math
from pathlib import Path as P
from collections import Counter
t0=time.perf_counter()
root=P.cwd()
sys.path[:0]=[str(root/'solver/parity_i1'),str(root/'solver'),str(root/'checker')]
import parity_i1 as api
import rounds
inp,sol,baseline,m,seed,remaining=sys.argv[1:]
end=t0+float(remaining)-2.
data=json.loads(P(inp).read_bytes())
doc=json.loads(P(baseline).read_bytes())
ok,v,aud=api.parity.check_with_margin(data,doc)
assert ok
best=v['n']
geo=dict(before=best,variant=m,detail={},adopted=False)
npk=sum(p['quantity'] for p in data['pieces'])
def tryit(items,who):
 global best,doc
 if not items or len(items)<=best*npk or time.perf_counter()>=end:return
 n=len(items)//npk
 assert Counter(it['item_id'] for it in items)==Counter({i:n*p['quantity'] for i,p in enumerate(data['pieces'])})
 result=api.sb.to_output(data,api.st.warm_doc(data,items,n))
 ok,val,au=api.parity.check_with_margin(data,result)
 if ok and val['n']==n:
  api.parity.atomic_write_json(P(sol),result)
  doc=result;best=n;geo.update(adopted=True,source=who)
 else:geo['reject']=who
try:
 pure=all('radius' in p for p in data['pieces'])
 geo['pure']=pure
 if pure and m in ('B','C'):
  tryit(rounds.pack(data,best,min(end,t0+2),geo['detail']),'disk_contact')
 proxy=rounds.outer(data)
 warm=P(baseline).with_suffix('.warm')
 kw={'warm_items':json.loads(warm.read_bytes()) if warm.exists() else None} if m=='C' else {}
 geo['warm']=bool(kw.get('warm_items'))
 if time.perf_counter()<end and not (pure and m=='B'):
  opts=__import__('geo_'+m.lower()).search(proxy,best,min(end,t0+{'A':6,'B':7,'C':12}[m]),int(seed),api,geo['detail'],**kw)
  tryit(opts,'strips_'+m)
except Exception as exc:geo['error']=repr(exc)[:300]
geo['seconds']=time.perf_counter()-t0
P(sol).with_suffix('.extra').write_text(json.dumps(geo,default=str))

