"""Run only when called explicitly. Default list excludes the extra development file."""
import argparse,csv,json,logging,traceback
from pathlib import Path
from datetime import datetime
from solve import solve
from check import check

from cases import BTC
ROOT=Path(__file__).resolve().parent
DEFAULT=ROOT.parent.parent/'dataset-FinalHackathon'

def main():
    ap=argparse.ArgumentParser(description='Batch BOLT 2.6 Finals')
    ap.add_argument('--data',type=Path,default=DEFAULT)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--only',nargs='+',help='one or more input stems')
    ap.add_argument('--mode',choices=['fixed','set','free','all'],default='free')
    ap.add_argument('--seconds',type=float,default=90)
    ap.add_argument('--layers',type=int)
    ap.add_argument('--sets',type=int)
    ap.add_argument('--length',type=float)
    ap.add_argument('--columns',type=int,default=48)
    ap.add_argument('--seed',type=int,default=42)
    a=ap.parse_args()
    out=a.out or ROOT/'runs'/datetime.now().strftime('%Y%m%d_%H%M%S')
    out.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,format='%(message)s')
    fields=['mode','input','valid','plans','fabric_m','waste_m','efficiency_pct','elapsed_s','markers','spreads','error']
    with (out/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for mode in (('fixed','set','free') if a.mode=='all' else (a.mode,)):
            used=net=elapsed=0.
            failed=0
            for name in a.only or BTC:
                stem=Path(name).stem
                print(mode,stem,flush=True)
                folder=out/mode/stem
                row=dict(mode=mode,input=stem,valid=False)
                try:
                    data=json.loads((a.data/(stem+'.json')).read_text(encoding='utf-8-sig'))
                    report=solve(data,folder,mode,a.layers,a.sets,a.length,a.seconds,a.seed,a.columns)
                    results=[check(data,json.loads((folder/r['file']).read_text(encoding='utf8')),
                                   mode,a.layers,a.sets,a.length) for r in report['plans']]
                    best=results[0]
                    row.update(valid=True,plans=len(results),markers=best['marker_count'],
                               spreads=best['spread_count'],elapsed_s=report['elapsed_s'],
                               **{k:best[k] for k in ('fabric_m','waste_m','efficiency_pct')})
                    used+=best['fabric_m']*data['W']
                    net+=(best['fabric_m']-best['waste_m'])*data['W']
                    elapsed+=report['elapsed_s']
                    if len(results)<3:row['error']='Fewer than three feasible plans returned'
                except Exception as err:
                    failed+=1
                    row['error']=str(err)
                    traceback.print_exc()
                w.writerow(row)
                f.flush()
            pct=round(100*net/used,6) if used>0 else None
            print('Aggregate',mode,'invalid',failed,'efficiency',pct,'elapsed',round(elapsed,2),flush=True)
            w.writerow(dict(input='TOTAL',mode=mode,elapsed_s=elapsed,efficiency_pct=pct,error=f'{failed} invalid'))
    print(out.resolve())

if __name__=='__main__':main()
