from pathlib import Path as P
import json,csv,hashlib,collections
root=P(__file__).resolve().parent;home=root.parents[1]
freeze=json.loads((root/'FREEZE.json').read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def lines(p):return list(map(json.loads,p.read_text('utf8').splitlines()))
prior=set();used=set()
for file in home.glob('*/plan.json'):
 if file.parent.name in ['hvfull5010a','hvfull5010repair42a','nestg242','adaptive160a']:continue
 for arr in json.loads(file.read_bytes()).values():
  for r in arr:
   if isinstance(r,dict):
    prior.add(r.get('case_id',r.get('id')));used.add(r.get('sha256'))
for file in ['loss260','guard64']:
 for r in lines(root.parent/(file+'.jsonl')):
  prior.add(r['case_id']);used.add(r['sha256'])
prior.update(r['case'] for r in lines(home.parent/'REF/rows.jsonl'))
paths={P(s).stem:'source/'+s[1:] for s in (home/'allow.txt').read_text(encoding='utf-8-sig').splitlines()}
btc={r['case'] for r in csv.DictReader((home.parent/'ULTIMATE/BTC790.csv').open(encoding='utf-8-sig'))}
assert len(btc)==790
paths.update({k:'../../../../bench/data/btc/'+k+'.json' for k in btc})
pool=collections.defaultdict(list)
for r in lines(home/'hvfull5010a/SUMMARY/rows.jsonl'):
 k=r['case_id']
 if k not in paths or k in prior or r['sha256'] in used or r.get('split','dev_val')!='dev_val':continue
 pool[r['group']].append(k)
assert len(pool)==32
print(len(prior),min(map(len,pool.values())))
records=[];seen=set()
for group,ks in sorted(pool.items()):
 count=36 if group=='BTC' else 4
 for k in sorted(ks,key=lambda k:sha(('stable-eval-a/'+k).encode())):
  assert 'locked' not in paths[k].lower()
  raw=(home/paths[k]).read_bytes();digest=sha(raw)
  norm=sha(json.dumps(json.loads(raw),sort_keys=True).encode())
  if digest in used or norm in seen:continue
  used.add(digest);seen.add(norm);records.append(dict(case_id=k,input=paths[k],sha256=digest,group=group,seeds=freeze['seeds']))
  count-=1
  if not count:break
 assert count==0,group
assert len(records)==160 and not prior.intersection(r['case_id'] for r in records)
for k in prior.intersection(paths):
 if not k:continue
 assert 'locked' not in paths[k].lower()
 assert sha(json.dumps(json.loads((home/paths[k]).read_bytes()),sort_keys=True).encode()) not in seen
p=root/'sample.jsonl';content=''.join(json.dumps(r)+'\n' for r in records)
if p.exists():assert p.read_text()==content
else:p.open('x').write(content)
print(len(records),sha(p.read_bytes()))
