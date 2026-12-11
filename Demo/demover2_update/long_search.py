"""Verify and retain the best layout while searching for the next complete set."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import time

import conv
from strip_search import make_instance, convert_layout
from verify import check

ROOT = Path(__file__).resolve().parent
EXE = ".exe" if os.name == "nt" else ""
SPARROW = ROOT / "sparrow" / ("sparrow" + EXE)


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf8")
    tmp.replace(path)


def rotate_strip(instance):
    rotated = dict(instance, strip_height=instance["solution"]["strip_width"] + .03)
    sol = json.loads(json.dumps(instance["solution"]))
    height = instance["strip_height"]
    sol["strip_width"] = height + .03
    sol["layout"]["container_id"] = 0
    for part in sol["layout"]["placed_items"]:
        tf = part["transformation"]
        x, y = tf["translation"]
        tf["translation"] = [height-y+.015, x+.015]
        tf["rotation"] = (tf["rotation"]+90)%360
    rotated["solution"] = sol
    return rotated


def fit_length(result):
    return result["solution"]["strip_width"]


def convert_result(data, result, transverse):
    if not transverse:
        return convert_layout(data, result)
    rotated = rotate_strip(result)
    return convert_layout(data, rotated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target", type=int, default=0)
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--stop", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    area = sum(p["quantity"] * (math.pi*p["radius"]**2 if "radius" in p else
                 abs(sum(x*v-u*y for (x,y),(u,v) in zip(p["vertices"],p["vertices"][1:]+p["vertices"][:1]))/2))
                for p in data["pieces"])
    upper = math.floor(data["L"]*data["W"]/area)
    wanted = args.target or upper
    if not 1 <= wanted <= upper:
        raise SystemExit(f"Target must be between 1 and {upper}.")
    root = args.output.parent
    started = time.monotonic()
    deadline = started + args.seconds if args.seconds else math.inf
    stopping = lambda: args.stop.exists() or time.monotonic() >= deadline

    def wait(process):
        while process.poll() is None:
            if stopping():
                process.terminate()
                process.wait()
                break
            time.sleep(.25)
        return process.returncode

    best = 0
    print(f"Can tren U={upper}; muc tieu={wanted}", flush=True)
    if args.resume and args.resume.exists():
        score = check(args.input,args.resume)
        if score["valid"] and score["n"]>0:
            best=score["n"]
            save(args.output,json.loads(args.resume.read_text(encoding="utf8")))
            print(f"Da khoi phuc {best} bo hop le.",flush=True)
    if best == 0 and not stopping():
        inp,raw,out = root/"initial.txt", root/"initial-layout.txt",root/"initial.json"
        conv.to_txt(args.input,inp)
        env={k:v for k,v in os.environ.items() if not k.startswith("OCC_")}
        with (root/"initial.log").open("wb") as log:
            p=subprocess.Popen([str(ROOT/("nest"+EXE)),str(inp),str(raw),"20",str(args.seed)],
                               env=env, stderr=log,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            wait(p)
        if raw.exists():
            conv.to_json(args.input,raw,out)
            score=check(args.input,out)
            if score["valid"] and score["n"]>best:
                best=score["n"]
                save(args.output,json.loads(out.read_text(encoding="utf8")))
                print(f"Bo khoi tao: {best} bo hop le.",flush=True)
    if not SPARROW.exists():
        raise SystemExit("Missing sparrow/sparrow.exe")

    reference = {}
    round_id = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        while best < wanted and not stopping():
            target=best+1
            round_id+=1
            print(f"Lan thu {round_id}: tim dung {target} bo.",flush=True)
            def attempt(i):
                transverse=i==2
                orthogonal=i==0
                seed=args.seed+round_id*3+i
                directory=root/f"trial-{i}"
                directory.mkdir(exist_ok=True)
                source,out=directory/"in.json",directory/"output/final_hackathon.json"
                out.unlink(missing_ok=True)
                instance=reference.get(i)
                if instance is None or round_id%5==0:
                    instance=make_instance(data,target,orthogonal=orthogonal)
                    if transverse:instance["strip_height"]=data["L"]-.02
                source.write_text(json.dumps(instance),encoding="utf8")
                seconds=100 if round_id==1 else 150
                with (directory/"solver.log").open("wb") as log:
                    p=subprocess.Popen([str(SPARROW),"-i","in.json","-e",str(seconds),"-c","45",
                                        "--workers","1","-s",str(seed)],
                                       cwd=directory,stdout=log,stderr=subprocess.STDOUT,
                                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    wait(p)
                if not out.exists():
                    if not stopping():print(f"Nhanh {i+1} khong co ket qua.",flush=True)
                    return i,None,None
                result=json.loads(out.read_text(encoding="utf8"))
                print(f"{target} bo, nhanh {i+1}: kich thuoc toi uu {fit_length(result):.2f} mm.",flush=True)
                candidate=convert_result(data,result,transverse)
                candidate_file=directory/"candidate.json"
                save(candidate_file,candidate)
                score=check(args.input,candidate_file)
                return i,result,candidate if score["valid"] and score["n"]==target else None
            for i,result,candidate in pool.map(attempt,range(3)):
                if result is not None and (i not in reference or fit_length(result)<fit_length(reference[i])):
                    reference[i]=result
                if candidate is not None and best<target:
                    best=target
                    save(args.output,candidate)
                    print(f"Da luu {best} bo qua kiem tra.",flush=True)
            if best==target:
                reference.clear()
                round_id=0
    print(f"Ket thuc voi {best} bo hop le.",flush=True)


if __name__ == "__main__":
    main()

