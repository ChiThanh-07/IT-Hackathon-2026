from pathlib import Path as P
import hashlib,json,csv,collections as C,math,statistics as st
import numpy as np
from selector import choose
root=P(__file__).resolve().parent;home=root.parents[1];d=home/'adaptive160a';out=root/'PARTIAL';out.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def records(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
def save(name,rr):
 with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def group(rr,key):
 g=C.defaultdict(list)
 for r in rr:g[r[key]].append(r)
 return g
freeze=json.loads((root/'FREEZE.json').read_bytes())
assert sha(d/'hashes.json')=='372089336aad46e8ac4f056ff0b2020e40b53eb249e0f4b451d9c033b963a684'
hs=json.loads((d/'hashes.json').read_bytes())
assert sha(root/'selector.py')==hs['selector.py']==freeze['selector']
assert hs['checker/checker.py']=='532d81a27883ace0de6dfa7bacf23809ef32b1f6211a7ba75dbbecee38270f2b'
assert sha(d/'compare.py')==hs['compare.py'] and sha(root/'sample.jsonl')=='df3a85cf0f6ff9425c4e3120aee5b4db7ddba46b55eb6c8c55994cc106f74701'
sample={r['case_id']:r for r in records(root/'sample.jsonl')}
old={r['case_id']:r for r in records(home/'hvfull5010a/SUMMARY/rows.jsonl') if r['case_id'] in sample}
for name in ['loss260','guard64']:
 assert not set(sample).intersection(r['case_id'] for r in records(root.parent/(name+'.jsonl')))
choices={};data={}
for k,r in sample.items():
 p=home/r['input'];assert 'locked' not in r['input'].lower() and old[k].get('split','dev_val')=='dev_val'
 assert sha(p)==r['sha256']==old[k]['sha256'];data[k]=json.loads(p.read_bytes());choices[k]=choose(data[k])
plan=json.loads((d/'plan.json').read_bytes())
assert len(plan)==120 and all(len(batch)==4 for batch in plan.values())
runs={};pairs=[];raw=[];missing=[]
for file in d.iterdir():
 if not file.is_file() or file.suffix or file.name=='DISPATCH':continue
 m=json.loads(file.read_bytes())
 assert len(m['jobs'])==20
 for job in m['jobs']:runs[job]=(file.name,m['run'])
assert len(runs)==120 and len(set(runs.values()))==6
for job,ms in plan.items():
 b=d/job
 if not (b/'done').exists():missing.append(job);continue
 done=json.loads((b/'done').read_bytes());assert runs[job]==(done['owner'],done['run'])
 rows=records(b/'rows.jsonl');assert len(rows)%2==0 and len(rows)<=8
 for i,m in enumerate(ms[:len(rows)//2]):
  k=m['case_id'];rr=rows[2*i:2*i+2];assert [x['method']for x in rr]==m['order']
  assert rr[0]['cpus']==rr[1]['cpus'] and len(rr[0]['cpus'])==3
  z={x['method']:x for x in rr};a=z['A'];h=z['H']
  assert a['details']['choice']==choices[k] and h['details']['choice']=='H'
  p=dict(case_id=k,group=m['group'],route=choices[k],seed=m['seed'],order=''.join(m['order']),ref=old[k]['n'],H=h['n'],A=a['n'],delta=a['n']-h['n'],pp=100*(a['utilization']-h['utilization']),job=job,idx=i,repo=done['owner'],run=done['run'])
  for x in rr:
   arm=x['method'];assert int(x['run'])==done['run'] and x['case_id']==k and x['seed']==m['seed'] and x['sha256']==sample[k]['sha256'] and x['budget']==120 and x['group']==sample[k]['group']
   if x['valid']:assert x['checker_valid'] and x['margin_ok'] and x['wall_s']<=120 and (b/x['layout']).is_file()
   for key in ['valid','status','wall_s','utilization','min_gap_lb_mm']:p[arm+'_'+key]=x[key]
   for key in ['u_n','u_status','u_cpu','tile_n','tile_rc','winner','source']:p[arm+'_'+key]=x['details'].get(key)
   diag={}
   for l in reversed((b/f'{i}_{arm}_base.log').read_text('utf8',errors='replace').splitlines()):
    if l.startswith('{'):
     try:diag=json.loads(l);break
     except ValueError:pass
   for key in ['n_after_c2r1','excess_n1_after_c2r1','early_exit_triggered','c3_ran']:p[arm+'_'+key]=diag.get(key)
   raw.append(x)
  pairs.append(p)
if missing:print('pending',len(missing),'pairs',len(pairs));raise SystemExit(2)

observed={(p['case_id'],p['seed']) for p in pairs}
assert len(pairs)==len(observed)
save('missing',[r for ms in plan.values()for r in ms if (r['case_id'],r['seed']) not in observed])
print('pairs',len(pairs),'seeds per ID',C.Counter(map(len,group(pairs,'case_id').values())))
save('pairs',pairs)
(out/'rows.jsonl').write_text(''.join(json.dumps(r)+'\n'for r in raw),'utf8')
def cases(ps):
 cs=[]
 for k,rr in group(ps,'case_id').items():
  rr.sort(key=lambda p:p['seed']);a=rr[0];c={n:a[n]for n in ['case_id','group','route','ref']}
  for arm in 'HA':
   ns=[r[arm]for r in rr];c[arm]='/'.join(map(str,ns));c[arm+'_min']=min(ns)
   c[arm+'_gap']=max(0,c['ref']-min(ns));c[arm+'_risk']=c[arm+'_gap']/max(c['ref'],1)
  c.update(delta_min=c['A_min']-c['H_min'],worst=min(p['delta']for p in rr),delta=sum(p['delta']for p in rr),pp=st.mean(p['pp']for p in rr),losses=sum(p['delta']<0 for p in rr))
  cs.append(c)
 return cs
cs=sorted(cases([p for p in pairs if len(group(pairs,'case_id')[p['case_id']])==3]),key=lambda c:(c['worst'],c['delta']));save('cases',cs)
def summary(name,ps):
 a=cases(ps);x=np.array([r['pp'] for r in a]);lo,hi=np.quantile(np.random.default_rng(20261219).choice(x,(10000,len(x))).mean(axis=1),[.025,.975])
 r=dict(name=name,ids=len(a),pairs=len(ps),delta=sum(p['delta'] for p in ps),wins=sum(p['delta']>0 for p in ps),ties=sum(p['delta']==0 for p in ps),losses=sum(p['delta']<0 for p in ps),severe=sum(p['delta']<=-2 or not p['A_valid'] for p in ps),reverse=sum(p['delta']>=2 for p in ps),worst=min(p['delta']for p in ps),pp=round(x.mean(),4),lo=round(lo,4),hi=round(hi,4),better_floor=sum(t['delta_min']>0 for t in a),worse_floor=sum(t['delta_min']<0 for t in a),always_loses=sum(t['losses']==3 for t in a))
 for arm in 'HA':
  r[arm]=sum(p[arm] for p in ps)
  r[arm+'_pct']=round(100*st.mean(p[arm+'_utilization']for p in ps),4)
  r[arm+'_invalid']=sum(not p[arm+'_valid'] for p in ps)
  r[arm+'_wall']=round(st.mean(p[arm+'_wall_s']for p in ps),3)
  r[arm+'_tail']=round(100*st.mean(sorted([t[arm+'_risk'] for t in a],reverse=True)[:math.ceil(len(a)*.1)]),3)
  r[arm+'_bad_ref']=sum(t[arm+'_gap']>=2 for t in a)
 return r
ss=[summary('ALL',pairs),summary('NestBench',[r for r in pairs if r['group']!='BTC']),summary('BTC',[r for r in pairs if r['group']=='BTC'])]
for key in ['route','seed','order','group']:
 for name,ps in sorted(group(pairs,key).items()):ss.append(summary(key+'_'+str(name),ps))
save('summary',ss)
bad=[r for r in pairs if r['delta']<=-2 or not r['A_valid']]
for r in ss[:5]:print(r['name'],r['ids'],r['pairs'],r['delta'],r['wins'],r['ties'],r['losses'],r['pp'],r['H_invalid'],r['A_invalid'])
print('bad',[(p['case_id'],p['seed'],p['route'],p['H'],p['A']) for p in bad])

print('full3',len(cs))
for p in bad: print(p['case_id'],p['group'],p['H_u_n'],p['H_tile_n'],p['A_u_n'],p['A_tile_n'])
if bad:save('severe',bad)
