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
import subprocess,signal,traceback,v2_pool
def shared_entry(code):
    c=code.decode('utf-8-sig')
    a='                run_c2_and_adopt("r1")'
    assert c.count(a)==1
    c=c.replace(a,a+'''
                exchange=log['exchange']={'from_v':[],'before':best_n}
                try:
                    import v2_pool
                    v2_pool.publish_u(data,blocks,sys.modules[__name__])
                except Exception as exc:exchange['export_error']=repr(exc)''')
    a='                    last["after_wave"]=best_n'.replace('"',"'")
    assert c.count(a)==1
    c=c.replace(a,a+'''
                    try:
                        v2_pool.publish_u(data,blocks,sys.modules[__name__])
                        v2_pool.import_v(data,blocks_by_k,sys.modules[__name__],exchange['from_v'],min(work_deadline-14,time.perf_counter()+1.25))
                        if exchange['from_v'] and time.perf_counter()<work_deadline-16:
                            run_c2_and_adopt('shared')
                        exchange['after']=best_n
                    except Exception as exc:exchange['import_error']=repr(exc)''')
    compile(c,'shared','exec')
    return c.encode()
sharedpoly,shareddisk=shared_entry(poly),shared_entry(disk)
# Executed after the verified FINALU runner preamble.
def good():
    return dict(status='OK',wall_s=0.,timeout=False,crashed=False,exit_code=0)
def vinhenv():
    return dict(os.environ,PYTHONPATH=str(root/'patched'))
def launch_tiles(aff,path,deadline):
    with (out/(arm+'_tile.log')).open('w') as f:
        return subprocess.Popen(['taskset','-c',','.join(map(str,aff)),sys.executable,'-B',('hv_tile.py' if arm=='H' else 'v2_tile.py'),str(inp),str(path),str(deadline)],env=vinhenv(),stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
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
        dest=out/(arm+'.json')
        cores=allcores[:];details={};tile=None
        if arm=='V':
            # A separate interpreter isolates the team's patched wheel.
            z=runner._run_solver(['env','PYTHONPATH='+str(root/'patched'),sys.executable,'-B','vinh/solve_layout.py','--timed',str(inp),str(dest)],120,cores,root,out/'V.log')
            g=grade(dest,z)
            write_row();continue
        entry.write_bytes(((shareddisk if has_disk else sharedpoly) if arm=='B' else (disk if has_disk else poly)).replace(b'parity.should_run_c3(len_n1, float(data["L"]))',b'parity.should_run_c3(len_n1, float(data["L"]), max_excess=0.04)'))
        analytic.write_bytes(P('pace_kernel.py').read_bytes())
        os.environ['GEO53_METHOD']='G2' if has_disk else 'C'
        key=arm+'_base'
        base=root/key/(key+'.json');base.parent.mkdir()
        sol=base.with_name('g2.json') if has_disk else base
        t0=time.monotonic()
        if arm in ('H','B'):
            heavy=sum(len(p.get('vertices',[]))*p['quantity'] for p in data['pieces'])>1800
            u=2 if heavy or sum(p['quantity']for p in data['pieces'])<=8 else 1
            if arm=='B':
                u=v2_pool.schedule(data)
                bank=root/'bank';bank.mkdir()
                os.environ['HV2_BANK']=str(bank)
                os.environ['HV2_CORES']=','.join(map(str,allcores))
            else:
                for key2 in ('HV2_BANK','HV2_CORES'):os.environ.pop(key2,None)
            cores=allcores[:u];vp=root/(arm+'_tile.json')
            tile=launch_tiles(allcores[u:],vp,t0+(110 if arm=='B' else 113))
            if arm=='B':
                with (out/'mix.log').open('w') as fp:
                    mix=subprocess.Popen(['taskset','-c',str(allcores[0]),sys.executable,'-B','v2_mix.py',str(inp),str(t0)],env=vinhenv(),stdout=fp,stderr=subprocess.STDOUT,start_new_session=True)
        initial=run([root/'solver/solve.py','--input',inp,'--output',sol,'--seed',seed,'--budget','120','--early-exit-excess','0.04'],(112 if arm=="B" else 116) if tile else 120,key)
        before=initial.copy()
        mt=sol.with_suffix('.metrics.json')
        diag=json.loads(mt.read_bytes()) if mt.exists() else {}
        details['source']=diag.get('source')
        if has_disk and sol.exists():
            shutil.copyfile(sol,base)
            rem=(112 if arm=="B" else 116 if tile else 118.8)-(time.monotonic()-t0)
            if rem>3 and initial['status']=='OK':
                before=run(['tail.py',inp,base,sol,'C',seed,rem],rem,key+'_tail')
                details['tail']=extra(base)
        score=grade(base,before)
        target=root/(arm+'_ext.json')
        z=before.copy()
        if base.exists():
            shutil.copyfile(base,target)
            rem=(112 if arm=="B" else 116 if tile else 118.8)-(time.monotonic()-t0)
            if score['valid'] and rem>2.5:
                z=run(['extend.py',inp,base,target,'hetero_safe',score['n'],seed,rem],rem,arm+'_ext')
                details['extension']=extra(target)
        if not tile:
            if target.exists():shutil.copyfile(target,dest)
        else:
            if arm=='B':
                (bank/'free').touch()
                details['exchange']=diag.get('log',{}).get('exchange',{})
            details['tile_rc']=join_tiles(tile,t0+(112.5 if arm=="B" else 116.5))
            if arm=='B':
                details['mix_rc']=join_tiles(mix,t0+112.6)
                if (bank/'stats.json').exists():details['mix']=json.loads((bank/'stats.json').read_bytes())
            def candidate(path,incumbent):
                if arm=='B' and path.is_file() and incumbent>=0:
                    try:
                        # A complete kit needs exactly q placements. A tie keeps the verified output.
                        q=sum(p['quantity']for p in data['pieces'])
                        if len(json.loads(path.read_bytes())['placements'])//q<=incumbent:
                            details.setdefault('skipped_dominated',[]).append(path.name)
                            return dict(n=0,valid=False)
                    except Exception:pass
                return grade(path,good())
            cached=arm=='B' and score['valid'] and target.is_file() and target.read_bytes()==base.read_bytes()
            ug=score if cached else grade(target,good())
            vg=candidate(vp,ug['n'] if ug['valid'] else -1)
            details['reused_verified']=cached
            details.update(u_cpu=len(cores),u_status=z['status'],u_n=ug['n'],u_ok=ug['valid'],tile_n=vg['n'],tile_ok=vg['valid'])
            if vg['valid'] and (not ug['valid'] or vg['n']>ug['n']):
                shutil.copyfile(vp,dest);details['winner']='tile'
            elif ug['valid']:
                shutil.copyfile(target,dest);details['winner']='ultimate'
            if arm=='B' and (bank/'choice.json').exists():
                mg=candidate(bank/'choice.json',max(vg['n'],ug['n']) if dest.exists() else -1)
                details['mix_n']=mg['n']
                if mg['valid'] and mg['n']>max(vg['n'],ug['n']):
                    shutil.copyfile(bank/'choice.json',dest);details['winner']=details.get('mix',{}).get('source','pool')
            if dest.exists():z=good()
        elapsed=time.monotonic()-t0
        z['wall_s']=round(elapsed,4)
        if elapsed>120:z.update(status='TIMEOUT',timeout=True)
        g=grade(dest,z)
        write_row()

