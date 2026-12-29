"""Run after C's handoff_private.py --apply in task-00/integration."""
from field_check import c, root, check
import os, subprocess as sp, sys

def build():
    os.umask(0o077)
    check()
    c.require(not c.git('status','--porcelain'),'clean commit required')
    base=root/'firmware/petfeeder/build/int01b'
    for name in ('FULL','CORE'):
        tmp=base/('tmp-'+name+'-w2')
        tmp.mkdir(parents=True)
        env=dict(os.environ,TMPDIR=str(tmp),XDG_CACHE_HOME=str(tmp),CCACHE_DISABLE='1',PYTHONDONTWRITEBYTECODE='1')
        sp.run(['timeout','600','bash','tools/integration/build.sh',name,'private','-w2'],cwd=root,env=env,check=True)
        print(name,'built. Verify release manifest before handover.')

if __name__=='__main__':
    try: build()
    except (SystemExit,Exception): sys.exit('HOLD: field validation or build failed')
