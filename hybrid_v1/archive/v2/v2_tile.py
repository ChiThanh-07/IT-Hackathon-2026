"""Timed Vinh tile branch. Only uses CPU affinity assigned by the parent."""
import sys,os,time,json
from pathlib import Path as P
inp,dst,limit=sys.argv[1:]
dst=P(dst)
sys.path.insert(0,str(P.cwd()/'vinh'))
from algorithms.tile_layout import search_tiles,CAN_SQUEEZE
assert CAN_SQUEEZE
from v2_pool import wrap_tiles,folder
from algorithms import tile_layout
wrap_tiles(tile_layout)
data=json.loads(P(inp).read_bytes())
def keep(pair):
    doc,v=pair
    tmp=dst.with_suffix('.new')
    tmp.write_text(json.dumps(doc))
    tmp.replace(dst)
    print(time.monotonic(),v['n'],flush=True)
search_tiles(data,float(limit),keep,workers=len(os.sched_getaffinity(0)))


(folder()/'finished').touch()
