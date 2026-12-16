import json,sys,math
def centroid(P):
    A=cx=cy=0
    for i in range(len(P)):
        x0,y0=P[i];x1,y1=P[(i+1)%len(P)];c=x0*y1-x1*y0;A+=c;cx+=(x0+x1)*c;cy+=(y0+y1)*c
    A/=2;return cx/(6*A),cy/(6*A)
def to_txt(inp,out):
    d=json.load(open(inp));L=[f"{d['L']} {d['W']} {len(d['pieces'])}"]
    for p in d['pieces']:
        if 'radius' in p: L.append(f"{p['quantity']} 1 {p['radius']}")
        else:
            gx,gy=centroid(p['vertices']);L.append(f"{p['quantity']} 0 {len(p['vertices'])}")
            for x,y in p['vertices']:L.append(f"{x-gx:.9f} {y-gy:.9f}")
    open(out,'w').write("\n".join(L)+"\n")
def to_json(inp,sol,out):
    d=json.load(open(inp));lines=open(sol).read().split("\n");res=[]
    n=int(lines[0].split()[0]);sets={};
    for ln in lines[1:]:
        if not ln.strip():continue
        s,t,x,y,a=ln.split();s=int(s);t=int(t);x=float(x);y=float(y);a=float(a)
        p=d['pieces'][t];sets.setdefault(s,[])
        if 'radius' in p: res.append((s,{"set_id":s,"piece_id":p['id'],"center":[x,y]}))
        else:
            gx,gy=centroid(p['vertices']);c,sn=math.cos(a),math.sin(a)
            V=[[x+c*(vx-gx)-sn*(vy-gy),y+sn*(vx-gx)+c*(vy-gy)] for vx,vy in p['vertices']]
            res.append((s,{"set_id":s,"piece_id":p['id'],"vertices":V}))
    res.sort(key=lambda r:r[0]);
    # renumber sets 1..n
    ids=sorted(set(r[0] for r in res));mp={s:i+1 for i,s in enumerate(ids)}
    for s,r in res:r['set_id']=mp[s]
    json.dump({"placements":[r for s,r in res]},open(out,'w'))
if __name__=="__main__":
    if sys.argv[1]=="in":to_txt(sys.argv[2],sys.argv[3])
    else:to_json(sys.argv[2],sys.argv[3],sys.argv[4])
