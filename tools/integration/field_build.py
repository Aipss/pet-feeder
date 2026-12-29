"""Isolate a local release in an ignored owner-only directory. Never export secrets."""
import os, sys, shutil, subprocess as sp
from pathlib import Path
from field_check import root, c

def git(base,*args):
    return sp.check_output(['git','-C',base,*args],text=True).strip()

def build():
    os.umask(0o077)
    repo=Path(git(root,'rev-parse','--path-format=absolute','--git-common-dir')).parent
    base=repo/'logs/int01b-field'
    c.require(base.resolve()==base and git(repo,'check-ignore','logs/int01b-field/repo'),'private directory')
    c.require(c.git('branch','--show-current')=='task-00/integration','wrong worktree')
    entries=git(root,'worktree','list','--porcelain').split('\n\n')
    (src,)=[Path(v.splitlines()[0][9:]) for v in entries if 'branch refs/heads/task-c/sense-iot' in v.splitlines()]
    sp.run(['git','-C',src,'merge-base','--is-ancestor','d5a98e77aa56081ac4790a7d4559ea12b03b19f3','HEAD'],check=True)
    sp.run([sys.executable,'-B','tools/w2/prepare_w2_private.py','--check'],cwd=src,
           stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=30,check=True)
    base.mkdir(mode=0o700,exist_ok=True)
    c.require(base.stat().st_uid==os.getuid() and not base.stat().st_mode&0o077,'unsafe permissions')
    job=base/c.git('rev-parse','HEAD')
    job.mkdir()
    dest=job/'wt'
    git(root,'clone','--quiet','--no-hardlinks','--single-branch','-b','task-00/integration','--bare',str(root),str(job/'git'))
    git(job/'git','worktree','add','-q',str(dest),'task-00/integration')
    c.require(git(dest,'rev-parse','HEAD')==job.name,'commit changed')
    deps=Path('firmware/petfeeder/managed_components')
    shutil.copytree(root/deps,dest/deps)
    for f in [c.CA,c.WIFI,c.CLOUD]:
        rel=f.relative_to(root)
        p=src/rel
        c.require(p.resolve()==p and p.is_file() and (f==c.CA or
            (p.stat().st_uid==os.getuid() and not p.stat().st_mode&0o077)),'unsafe source')
        c.require(git(dest,'check-ignore',str(rel))==str(rel) and not git(dest,'ls-files',str(rel)),'tracking')
        with (dest/rel).open('xb') as out:
            out.write(p.read_bytes())
    sp.run([sys.executable,'-B','tools/integration/field_check.py'],cwd=dest,check=True)
    jobs=[]
    for profile in ['CORE','FULL']:
        tmp=job/profile
        tmp.mkdir()
        env=dict(os.environ,TMPDIR=str(tmp),XDG_CACHE_HOME=str(tmp),CCACHE_DISABLE='1',PYTHONDONTWRITEBYTECODE='1')
        jobs.append(sp.Popen(['timeout','660','bash','tools/integration/build.sh',profile,'private'],
                             env=env,cwd=dest,stdout=sp.DEVNULL,stderr=sp.DEVNULL))
    for p in jobs:
        if p.wait(): raise RuntimeError('private build')
    print('PRIVATE builds complete. Offline verification required.')

if __name__=='__main__':
    try: build()
    except (SystemExit,Exception): sys.exit('HOLD: field handoff or build failed')
