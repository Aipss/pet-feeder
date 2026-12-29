"""Read only the two handed-off headers in the dedicated integration worktree."""
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'tools/w2'))
import prepare_w2_private as c

def check(private=True):
    c.require((root/'.git').is_file() and c.git('branch','--show-current')=='task-00/integration'
              and Path(c.git('rev-parse','--show-toplevel')).resolve()==root,'integration worktree')
    c.check_files()
    if private:
        for path in (c.WIFI,c.CLOUD):
            c.require(path.is_file() and not path.stat().st_mode & 0o077,'private header missing or permissions')
        c.validate(c.WIFI.read_text(),c.CLOUD.read_text())

if __name__=='__main__':
    try:
        check(sys.argv[1:] != ['--preflight'])
    except (Exception,SystemExit):
        sys.exit('HOLD: integration identity, CA or private handoff invalid')
