from pathlib import Path as P
import json,csv,statistics as st,collections as C,sys,hashlib,math
import numpy as np
root=P(__file__).resolve().parent
home=root.parents[1]
quick='--quick' in sys.argv
out=root/('QUICK' if quick else 'RESULTS');out.mkdir(exist_ok=True)
def table(f):return list(csv.DictReader((root.parent/f).open(encoding='utf-8-sig')))
def save(f,rows):
 with (out/f).open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def lines(p):return list(map(json.loads,p.read_text(encoding='utf8').splitlines()))
loss={x['case_id']:x for x in table('losses.csv')}
guard={x['case_id']:x for x in table('guard_baseline.csv')}
q={x['case_id'] for x in lines(root.parent/'quick24.jsonl')}
pairs=[];rows=[];issues=[]
for tag in ['stable01quick']+([] if quick else ['stable01rest']):
 d=home/tag;assert (d/'hashes.json').read_bytes()==(home/'stable01quick/hashes.json').read_bytes()
 hashes=json.loads((d/'hashes.json').read_bytes());assert hashes['checker/checker.py']=='532d81a27883ace0de6dfa7bacf23809ef32b1f6211a7ba75dbbecee38270f2b'
 assert hashes['solver/parity_i1/bin/robust']==hashlib.sha256((root/'build/R/engine').read_bytes()).hexdigest()
 for job,ms in json.loads((d/'plan.json').read_bytes()).items():
  p=d/job
  if not (p/'done').exists():
   issues.append((tag,job,'missing'));continue
  rr=lines(p/'rows.jsonl')
  if len(rr)!=2*len(ms):issues.append((tag,job,len(rr)));continue
  for i,m in enumerate(ms):
   k=m['case_id'];both=rr[2*i:2*i+2];assert [r['method'] for r in both]==m['order']
   for r in both:
    assert r['case_id']==k and r['seed']==m['seed'] and r['sha256']==m['sha256'] and r['budget']==120 and len(r['cpus'])==3 and r['cpus']==both[0]['cpus'] and r['run']==both[0]['run']
    if r['valid']:assert r['checker_valid'] and r['margin_ok'] and r['wall_s']<=120 and (p/r['layout']).is_file()
    rows.append(r)
   z={r['method']:r for r in both};h=z['H'];a=z['R']
   log=(p/f'{i}_R_tile.log').read_text('utf8',errors='replace')
   src=loss.get(k,guard.get(k));target=int(src.get('best',src['H']))
   pair=dict(case_id=k,group=m['group'],cohort='guard' if k in guard else 'public_only' if src['beats_H']=='Vinh_public' else 'matched',quick=k in q,seed=m['seed'],order=''.join(m['order']),tag=tag,batch=job,idx=i,ref=target,old=int(src['H']),H=h['n'],R=a['n'],delta=a['n']-h['n'],H_pct=h['utilization']*100,R_pct=a['utilization']*100,pp=100*(a['utilization']-h['utilization']),H_valid=h['valid'],R_valid=a['valid'],H_wall=h['wall_s'],R_wall=a['wall_s'],R_main=a['details'].get('u_n'),R_tile=a['details'].get('tile_n'),R_winner=a['details'].get('winner'),H_main=h['details'].get('u_n'),H_tile=h['details'].get('tile_n'),H_cpu=h['details'].get('u_cpu'),R_cpu=a['details'].get('u_cpu'),frame='frame ' in log,trace='Traceback' in log)
   pairs.append(pair)
if issues:print('incomplete',len(issues),issues[:5]);sys.exit(2)
assert {(p['case_id'],p['seed']) for p in pairs}=={(k,s) for k in (q if quick else loss.keys()|guard.keys()) for s in (42,43,44)}
assert len(pairs)==(72 if quick else 972)
save('pairs.csv',pairs);(out/'rows.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
def group(ps,f):
 d=C.defaultdict(list)
 for p in ps:d[p[f]].append(p)
 return d
cases=[]
for k,ps in group(pairs,'case_id').items():
 ps.sort(key=lambda p:p['seed']);a=ps[0]
 row={f:a[f] for f in ['case_id','group','cohort','quick','ref','old']}
 for name in ['H','R']:
  ns=[p[name] for p in ps]
  row[name]='/'.join(map(str,ns));row[name+'_min']=min(ns);row[name+'_avg']=st.mean(ns)
  row[name+'_gap']=max(0,a['ref']-min(ns));row[name+'_risk']=row[name+'_gap']/max(1,a['ref'])
 row['delta_min']=row['R_min']-row['H_min'];row['delta_total']=sum(p['delta'] for p in ps)
 cases.append(row)
save('cases.csv',sorted(cases,key=lambda r:r['delta_min']))
def summary(name,ps):
 ks=group(ps,'case_id');cs=[]
 for subset in ks.values():
  c={}
  for arm in 'HR':
   low=min(p[arm] for p in subset);ref=subset[0]['ref']
   c[arm+'_gap']=max(0,ref-low);c[arm+'_risk']=c[arm+'_gap']/max(1,ref)
  c['delta_min']=min(p['R'] for p in subset)-min(p['H'] for p in subset)
  cs.append(c)
 x=np.array([st.mean(r['pp'] for r in vv) for vv in ks.values()])
 lo,hi=np.quantile(np.random.default_rng(42001).choice(x,(5000,len(x))).mean(axis=1),[.025,.975])
 d=dict(name=name,n=len(cs),H=sum(r['H'] for r in ps),R=sum(r['R'] for r in ps),delta=sum(r['delta'] for r in ps),wins=sum(r['delta']>0 for r in ps),ties=sum(r['delta']==0 for r in ps),losses=sum(r['delta']<0 for r in ps),bad=sum(r['delta']<=-2 for r in ps),worst=min(r['delta'] for r in ps),pp=round(float(x.mean()),4),lo=round(float(lo),4),hi=round(float(hi),4))
 for a in 'HR':
  d[a+'_invalid']=sum(not p[a+'_valid'] for p in ps)
  d[a+'_wall']=round(st.mean(p[a+'_wall']for p in ps),2)
  d[a+'_below2']=sum(c[a+'_gap']>=2 for c in cs)
  d[a+'_all3']=sum(c[a+'_gap']==0 for c in cs)
  d[a+'_tail']=round(100*st.mean(sorted((c[a+'_risk'] for c in cs),reverse=True)[:math.ceil(len(cs)*.1)]),3)
 d['min_better']=sum(c['delta_min']>0 for c in cs);d['min_worse']=sum(c['delta_min']<0 for c in cs)
 return d
ss=[summary('ALL',pairs),summary('LOSS',[r for r in pairs if r['cohort']!='guard'])]+[summary(n,v) for n,v in group(pairs,'cohort').items()]+[summary(n,v) for n,v in group(pairs,'group').items()]
save('summary.csv',ss)
for r in ss[:2 if quick else 5]:print(r)
print('frame',sum(p['frame'] for p in pairs),'trace',sum(p['trace'] for p in pairs),'max_r',max(p['R_wall'] for p in pairs))
