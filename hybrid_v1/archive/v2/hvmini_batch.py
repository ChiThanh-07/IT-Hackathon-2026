"""One clean copy of the unchanged hv72a runner per input."""
import sys,json,shutil,subprocess,tempfile
from pathlib import Path as P
batch=sys.argv[1]
hashes=json.loads(P('hashes.json').read_bytes())
with P('out/rows.jsonl').open('w') as f:
 for i,m in enumerate(json.loads(P('plan.json').read_bytes())[batch]):
    with tempfile.TemporaryDirectory(dir='.') as work:
        w=P(work);(w/'in').mkdir();(w/'out').mkdir()
        for name in [*hashes,'hashes.json','in/'+m['case_id']+'.json']:
            p=w/name;p.parent.mkdir(exist_ok=True,parents=True);shutil.copy2(name,p)
        (w/'patched').symlink_to(P('patched').resolve(),target_is_directory=True)
        (w/'plan.json').write_text(json.dumps({batch:[m]}))
        result=subprocess.run([sys.executable,'-B','compare.py',batch],cwd=w)
        prefix=str(i)+'_'
        for path in (w/'out').iterdir():
            if path.name!='rows.jsonl' and path.is_file():shutil.copy2(path,P('out')/(prefix+path.name))
        result.check_returncode()
        rows=list(map(json.loads,(w/'out/rows.jsonl').read_text().splitlines()))
        assert [r['method']for r in rows]==m['order']
        for r in rows:
            if r['layout']:r['layout']=prefix+r['layout']
            f.write(json.dumps(r)+'\n')
        f.flush()

