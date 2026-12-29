"""Offline extraction smoke test. No devices, servers or credentials."""
from pathlib import Path
import hashlib, subprocess, sys, tempfile, zipfile

root=Path('dist/actuator01')
with tempfile.TemporaryDirectory() as tmp:
    for p in sorted(root.glob('*.zip')):
        assert hashlib.sha256(p.read_bytes()).hexdigest()==Path(str(p)+'.sha256').read_text().split()[0]
        with zipfile.ZipFile(p) as z:
            assert not z.testzip()
            names=set(z.namelist())
            assert len(names)==len(z.namelist())
            for row in z.read('SHA256SUMS').decode().splitlines():
                sha,name=row.split('  ',1)
                assert hashlib.sha256(z.read(name)).hexdigest()==sha
                names.remove(name)
            assert names=={'SHA256SUMS'}
            print('PASS manifest',p,flush=True)
            if 'HOLD' in p.name:
                assert not any(k.endswith(('.bat','.ps1','.exe')) for k in z.namelist())
                continue
            assert not any(k.endswith(('.elf','.bin')) for k in z.namelist())
            z.extractall(tmp)
    def run(*args,answer=None,expected=0):
        result=subprocess.run([sys.executable,'-B',*args],cwd=tmp,input=answer,timeout=10,
                              text=True,capture_output=True)
        print(result.stdout,result.stderr)
        assert result.returncode==expected
        if expected:
            assert ('hash mismatch feeding.py' if args[-1]=='verify' else 'NO FIELD DATA') in result.stderr
        return result.stdout
    run('bench.py','verify')
    run('test_act.py')
    run('bench.py','status')
    run('bench.py','demo')
    run('bench.py','demo','--case','failed-close','--source','REMOTE')
    run('bench.py','trial','--us','1500','--ms','100',answer='STOP\n')
    run('bench.py','stop')
    run('bench.py','stats','templates/dispense.csv',expected=1)
    run('bench.py','diagnostic','tests/host.log')
    run('bench.py','replay','GPIO-DIAG','tests/host.log')
    with (Path(tmp)/'feeding.py').open('a') as f:
        f.write('\n# tampered\n')
    run('bench.py','verify',expected=1)
    print('PASS offline package and negative tests')
