"""Search the 10 demo tests for the first integer set count reaching 79%."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import time

from long_search import ROOT, SPARROW, convert_result, save
from strip_search import make_instance
from verify import check
from shapely.geometry import Polygon

IDS = (0,55,146,215,271,298,499,653,836,999)


def job(index, seed, budget, output):
    name=f"set_{index:06d}"
    definition=ROOT.parent/"train"/(name+".json")
    d=json.loads(definition.read_text(encoding="utf-8-sig"))
    unit=sum(p["quantity"]*(Polygon(p["vertices"]).area if "vertices" in p
            else math.pi*p["radius"]**2) for p in d["pieces"])
    ratio=unit/(d["L"]*d["W"])
    target=math.ceil(.79/ratio)
    peak=math.floor(.85/ratio)
    root=output/name/f"seed-{seed}"
    root.mkdir(parents=True,exist_ok=True)
    transverse=seed%3==0
    instance=make_instance(d,target,orthogonal=seed%3==1)
    if transverse:
        instance["strip_height"]=d["L"]-.02
    save(root/"input.json",instance)
    start=time.monotonic()
    with (root/"solver.log").open("wb") as f:
        subprocess.run([str(SPARROW),"-i","input.json","-e",str(budget*3//4),"-c",
                        str(budget-budget*3//4),"-s",str(seed),"--workers","1"],
                       cwd=root,stdout=f,stderr=subprocess.STDOUT,
                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    row=dict(test=name,seed=seed,target=target,within_band=target<=peak,expected=ratio*target,
             seconds=round(time.monotonic()-start,1),verified=False)
    candidate=root/"output/final_hackathon.json"
    if candidate.exists():
        external=json.loads(candidate.read_text(encoding="utf8"))
        row["extent_mm"]=external["solution"]["strip_width"]
        row["limit_mm"]=d["W"] if transverse else d["L"]
        sol=root/"placements.json"
        save(sol,convert_result(d,external,transverse))
        result=check(definition,sol)
        row.update(verified=result["valid"] and result["n"]==target,
                   valid_sets=result["n"],coverage=result["util"],errors=result["errors"])
    save(root/"result.json",row)
    print(json.dumps(row),flush=True)
    return row


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--seconds",type=int,default=150)
    cli.add_argument("--seeds",type=int,nargs="+",default=[1,2,3])
    cli.add_argument("--workers",type=int,default=3)
    cli.add_argument("--output",type=Path,default=ROOT/"target-results")
    args=cli.parse_args()
    if args.seconds<4 or args.workers<1:cli.error("Invalid time or worker count.")
    output=args.output.resolve()
    work=[(i,s,args.seconds,output) for s in args.seeds for i in IDS]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(lambda parameters:job(*parameters),work))
    save(output/"report.json",dict(rows=rows,seconds=args.seconds,seeds=args.seeds))


if __name__=="__main__":
    main()
