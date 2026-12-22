from analyze import *
from selector import choose
assert not quick
routes={}
for name in ['loss260','guard64']:
 for r in lines(root.parent/(name+'.jsonl')):
  raw=(home/r['input']).read_bytes()
  assert hashlib.sha256(raw).hexdigest()==r['sha256']
  routes[r['case_id']]=choose(json.loads(raw))
for p in pairs:
 p['chosen']=routes[p['case_id']]
 if p['chosen']=='H':
  for suffix in ['','_valid','_wall','_pct','_main','_tile','_cpu']:p['R'+suffix]=p['H'+suffix]
  p['delta']=0;p['pp']=0
save('replay_choices.csv',[dict(case_id=k,arm=v) for k,v in routes.items()])
sums=[summary('ALL',pairs),summary('LOSS',[p for p in pairs if p['cohort']!='guard'])]+[summary(n,v)for n,v in group(pairs,'cohort').items()]
save('replay.csv',sums)
print('REPLAY',C.Counter(routes.values()))
for r in sums:print(r)
print('negative',[(r['case_id'],r['seed'],r['delta']) for r in pairs if r['delta']<=-2])
