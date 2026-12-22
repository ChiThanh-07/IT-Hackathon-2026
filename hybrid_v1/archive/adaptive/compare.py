"""Paired benchmark. All candidates inherit identical observations and clock."""
from pathlib import Path as P
import os,sys,json,hashlib,time,math,shutil
import runner,inject
root=P.cwd()
sys.path[:0]=[str(root/'checker'),str(root/'solver')]
from checker import check_files,load_json_text,parse_instance
from safety import margin_audit
batch=sys.argv[1]
plan=json.loads(P('plan.json').read_bytes())
for k,h in json.loads(P('hashes.json').read_bytes()).items():
    assert hashlib.sha256(P(k).read_bytes()).hexdigest()==h,k
cores=sorted(os.sched_getaffinity(0))[:3]
assert len(cores)==3
out=root/'out'
entry=root/'solver/parity_i1/parity_i1.py'
basecode=entry.read_bytes()
analytic=entry.with_name("analytic.py")
original=analytic.read_bytes()
adap=original.decode("utf-8-sig").replace("\r\n","\n")

mark='    return best, meta\n\n\ndef solve('
poly=inject.patch(basecode)
disk=basecode.decode('utf-8-sig')
assert disk.count(mark)==1
disk=disk.replace(mark,"""    if out_p is not None and locals().get('n_n1')==best_n+1 and locals().get('p_n1'):
        out_p.with_suffix('.warm').write_text(json.dumps(p_n1,default=float))
"""+mark).encode()
def run(cmd,limit,key):
    return runner._run_solver([sys.executable,'-B',*map(str,cmd)],limit,cores,root,out/(key+'.log'))
def grade(p,z):
    return runner._grade(inp,data,p,z,check_files,margin_audit)
def extra(sol):
    log=sol.with_suffix('.extra')
    return json.loads(log.read_bytes()) if log.exists() else {'error':'missing suffix metrics'}
import subprocess,signal,traceback
# Executed after the verified FINALU runner preamble.
def good():
    return dict(status='OK',wall_s=0.,timeout=False,crashed=False,exit_code=0)
def vinhenv():
    return dict(os.environ,PYTHONPATH=str(root/'patched'))
def launch_tiles(aff,path,deadline):
    with (out/(arm+'_tile.log')).open('w') as f:
        return subprocess.Popen(['taskset','-c',','.join(map(str,aff)),sys.executable,'-B','hv_tile.py',str(inp),str(path),str(deadline)],env=vinhenv(),stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
def join_tiles(p,limit):
    try:return p.wait(timeout=max(0,limit-time.monotonic()))
    except subprocess.TimeoutExpired:
        try:os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        p.wait()
        return 'cut'
def write_row():
    row=dict(**m,method=arm,**z,**g,batch=batch,cpus=allcores,budget=120,run=os.environ['GITHUB_RUN_ID'],details=details,layout=arm+'.json' if dest.exists() else None)
    fh.write(json.dumps(row,default=str)+'\n');fh.flush()
    print(arm,g['n'],z['status'],z['wall_s'],flush=True)
original_engine=(root/"solver/parity_i1/bin/sparrow_i1").read_bytes()
allcores=cores[:]
os.sched_setaffinity(0,allcores)
with (out/'rows.jsonl').open('w') as fh:
 for i,m in enumerate(plan[batch]):
    cid=m['case_id'];seed=m['seed']
    inp=root/'in'/(cid+'.json')
    assert hashlib.sha256(inp.read_bytes()).hexdigest()==m['sha256']
    data=load_json_text(inp.read_text(encoding='utf-8-sig'))
    inst=parse_instance(data)
    has_disk=any('radius'in p for p in data['pieces'])
    for arm in m['order']:
        os.environ.pop('ROBUST_ARM',None)
        dest=out/(arm+'.json')
        cores=allcores[:];details={};tile=None
        if arm=='V':
            # A separate interpreter isolates the team's patched wheel.
            z=runner._run_solver(['env','PYTHONPATH='+str(root/'patched'),sys.executable,'-B','vinh/solve_layout.py','--timed',str(inp),str(dest)],120,cores,root,out/'V.log')
            g=grade(dest,z)
            write_row();continue
        entry.write_bytes((disk if has_disk else poly).replace(b'parity.should_run_c3(len_n1, float(data["L"]))',b'parity.should_run_c3(len_n1, float(data["L"]), max_excess=0.04)'))
        analytic.write_bytes(P('pace_kernel.py').read_bytes())
        os.environ['GEO53_METHOD']='G2' if has_disk else 'C'
        key=arm+'_base'
        base=root/key/(key+'.json');base.parent.mkdir()
        sol=base.with_name('g2.json') if has_disk else base
        t0=time.monotonic()
        if arm=='A':
            from selector import choose
            choice=choose(data)
        else:choice='H'
        assert choice in ('H','R')
        os.environ['ROBUST_ARM']=choice
        details['choice']=choice
        if arm in ('H','A'):
            heavy=sum(len(p.get('vertices',[]))*p['quantity'] for p in data['pieces'])>1800
            u=2 if heavy or sum(p['quantity']for p in data['pieces'])<=8 else 1
            if choice=='R':
                from policy import policy
                u=policy(data)
                code=entry.read_text()
                assert 'if workers>=2 and (compress_only or target_width is not None):' in code
                code=code.replace('if workers>=2 and (compress_only or target_width is not None):','if compress_only or target_width is not None:')
                code=code.replace('parity.atomic_write_json(out_p, to_write)', '''parity.atomic_write_json(out_p, to_write)
        try:
            tmp=Path("main_count.new")
            tmp.write_text(str(best_n))
            tmp.replace("main_count")
        except OSError:pass''')
                entry.write_text(code)
            exe=root/'solver/parity_i1/bin/sparrow_i1'
            exe.write_bytes((exe.parent/'robust').read_bytes() if choice=='R' else original_engine)
            cores=allcores[:u];vp=root/(arm+'_tile.json')
            tile=launch_tiles(allcores[u:],vp,t0+(110 if choice=='R' else 113))
        initial=run([root/'solver/solve.py','--input',inp,'--output',sol,'--seed',seed,'--budget','120','--early-exit-excess','0.04'],(111 if choice=='R' else 116) if tile else 120,key)
        before=initial.copy()
        mt=sol.with_suffix('.metrics.json')
        diag=json.loads(mt.read_bytes()) if mt.exists() else {}
        details['source']=diag.get('source')
        if has_disk and sol.exists():
            shutil.copyfile(sol,base)
            rem=((111 if choice=='R' else 116) if tile else 118.8)-(time.monotonic()-t0)
            if rem>3 and initial['status']=='OK':
                before=run(['tail.py',inp,base,sol,'C',seed,rem],rem,key+'_tail')
                details['tail']=extra(base)
        score=grade(base,before)
        target=root/(arm+'_ext.json')
        z=before.copy()
        if base.exists():
            shutil.copyfile(base,target)
            rem=((111 if choice=='R' else 116) if tile else 118.8)-(time.monotonic()-t0)
            if score['valid'] and rem>2.5:
                z=run(['extend.py',inp,base,target,'hetero_safe',score['n'],seed,rem],rem,arm+'_ext')
                details['extension']=extra(target)
        if not tile:
            if target.exists():shutil.copyfile(target,dest)
        else:
            details['tile_rc']=join_tiles(tile,t0+(112 if choice=='R' else 116.5))
            ug=grade(target,good());vg=grade(vp,good())
            if choice=='R' and base.exists() and (not ug['valid'] or score['valid'] and score['n']>ug['n']):
                bg=grade(base,good())
                if bg['valid'] and (not ug['valid'] or bg['n']>ug['n']):
                    shutil.copyfile(base,target);ug=bg
            details.update(u_cpu=len(cores),u_status=z['status'],u_n=ug['n'],u_ok=ug['valid'],tile_n=vg['n'],tile_ok=vg['valid'])
            if vg['valid'] and (not ug['valid'] or vg['n']>ug['n']):
                shutil.copyfile(vp,dest);details['winner']='tile'
            elif ug['valid']:
                shutil.copyfile(target,dest);details['winner']='ultimate'
            if dest.exists():z=good()
        elapsed=time.monotonic()-t0
        z['wall_s']=round(elapsed,4)
        if elapsed>120:z.update(status='TIMEOUT',timeout=True)
        g=grade(dest,z)
        write_row()

