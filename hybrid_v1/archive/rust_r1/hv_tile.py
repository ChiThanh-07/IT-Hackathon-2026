"""Timed Vinh tile branch. Only uses CPU affinity assigned by the parent."""
import sys,os,time,json
from pathlib import Path as P
inp,dst,limit=sys.argv[1:]
dst=P(dst)
sys.path.insert(0,str(P.cwd()/'vinh'))
from algorithms.tile_layout import search_tiles,CAN_SQUEEZE
assert CAN_SQUEEZE
data=json.loads(P(inp).read_bytes())
def keep(pair):
    doc,v=pair
    tmp=dst.with_suffix('.new')
    tmp.write_text(json.dumps(doc))
    tmp.replace(dst)
    print(time.monotonic(),v['n'],flush=True)
if os.environ.get('ROBUST_ARM')=='R':
    from policy import tile
    tile(data,dst,float(limit),len(os.sched_getaffinity(0)),search_tiles)
else:
    search_tiles(data,float(limit),keep,workers=len(os.sched_getaffinity(0)))

