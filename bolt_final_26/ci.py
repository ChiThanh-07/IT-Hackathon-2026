"""One isolated solve per runner; validate and aggregate the exported JSON."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
import csv

from cases import BTC

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def run(a):
    from check import check
    name=BTC[a.index]
    src=Path('dataset')/(name+'.json')
    d=read(src)
    folder=Path('outputs')/name
    folder.mkdir(parents=True,exist_ok=False)
    cmd=[sys.executable,'bolt_final_26/solve.py',str(src),'--mode',a.mode,
         '--seconds',str(a.seconds),'--seed','42','--out',str(folder)]
    start=time.monotonic()
    cutoff=False
    try:
        subprocess.run(cmd,timeout=a.seconds,check=True)
    except subprocess.TimeoutExpired:
        cutoff=True
        print('Time limit reached, validating saved incumbent.')
    elapsed=time.monotonic()-start
    report=read(folder/'report.json')
    plans=[]
    for opt in report['plans']:
        metrics=check(d,read(folder/opt['file']),a.mode)
        plans.append((metrics['fabric_m'],opt['file'],metrics))
    _,file,m=min(plans,key=lambda x:x[0])
    row=dict(test=name,mode=a.mode,W=d['W'],plans=len(plans),best=file,
             efficiency_pct=m['efficiency_pct'],fabric_m=m['fabric_m'],waste_m=m['waste_m'],
             markers=m['marker_count'],spreads=m['spread_count'],seconds=round(elapsed,3),
             checkpoint_only=cutoff or not report['complete'],valid=True)
    print(json.dumps(row))
    (folder/'result.json').write_text(json.dumps(row,indent=2))
    if len(plans)<3:raise ValueError('Expected three plans')

def merge():
    rows=[read(p) for p in Path('merged').rglob('result.json')]
    by_name={r['test']:r for r in rows}
    total=sum(r['fabric_m']*r['W'] for r in rows)
    waste=sum(r['waste_m']*r['W'] for r in rows)
    pct=100*(1-waste/total) if total else 0.
    lines=['## BOLT Wallpaper 2.6 Finals', '',
        f'Validated {len(rows)}/{len(BTC)} · weighted coverage {pct:.4f}%','',
        '|Input|Mode|Plans|Fabric (m)|Waste (m)|Coverage|Seconds|Checkpoint only|',
        '|---|---|---:|---:|---:|---:|---:|---|']
    if rows:
        with open('summary.csv','w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=rows[0])
            w.writeheader()
            for name in BTC:
                if name not in by_name:
                    lines.append(f'|{name}|Missing|—|—|—|—|—|—|')
                    continue
                r=by_name[name]
                w.writerow(r)
                lines.append('|{test}|{mode}|{plans}|{fabric_m:.3f}|{waste_m:.3f}|{efficiency_pct:.3f}%|{seconds:.2f}|{checkpoint_only}|'.format(**r))
    msg='\n'.join(lines)+'\n'
    Path('summary.md').write_text(msg,encoding='utf8')
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as out:out.write(msg)
    if set(by_name)!=set(BTC) or len(rows)!=len(BTC) or any(r['plans']<3 for r in rows):
        raise ValueError('Incomplete benchmark')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--index',type=int)
    p.add_argument('--mode',choices=['fixed','set','free'],default='free')
    p.add_argument('--seconds',type=int,default=300)
    a=p.parse_args()
    if a.index is None:merge()
    else:run(a)
