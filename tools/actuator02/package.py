"""Build an allowlisted Windows release; this tool never opens a device."""
import hashlib,json,subprocess,sys,zipfile,tempfile,shutil
from pathlib import Path
src=Path('tools/actuator02/windows')
sys.path.insert(0,str(src))
import deploy
log=Path('logs/actuator02')
base=Path('firmware/petfeeder/build/deploy-ACT02-GPIO-DIAG')
out=Path('dist/windows_flash/PetFeeder-ACT02-GPIO-DIAG.zip')
files={k:src/k for k in ['deploy.py','diagnostic.py','test_offline.py','flash.ps1','README.md','isolation.csv']}
files.update({'manifest.json':json.dumps(deploy.MANIFEST,indent=2).encode(),
              'bootloader.bin':base/'bootloader/bootloader.bin','gpio-diag.bin':base/'petfeeder.bin',
              'partition-table.bin':base/'partition_table/partition-table.bin',
              'example-sim.log':log/'SIM-transient.log','pad-map.pdf':Path('docs/r3-pad-map.pdf'),
              'audit.txt':log/'audit.txt'})
assert set(files)==deploy.FILES
sha=lambda data:hashlib.sha256(data).hexdigest()
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    candidate=root/out.name
    with zipfile.ZipFile(candidate,'w') as z:
        sums=[]
        for key,file in sorted(files.items()):
            data=file.read_bytes() if isinstance(file,Path) else file
            if key.endswith('.ps1'):
                data=data.replace(b'\n',b'\r\n')
            sums.append(sha(data)+'  '+key+'\n')
            z.writestr(zipfile.ZipInfo(key),data,compress_type=zipfile.ZIP_DEFLATED)
        z.writestr(zipfile.ZipInfo("SHA256SUMS"),''.join(sums))
    with zipfile.ZipFile(candidate) as z:
        assert not z.testzip()
        z.extractall(root)
    def run(*args,ok=True):
        r=subprocess.run([sys.executable,'-B',*args],cwd=root,timeout=20,text=True,capture_output=True)
        print(r.stdout,r.stderr,flush=True)
        assert (r.returncode==0)==ok
    run('deploy.py')
    run('test_offline.py')
    run('deploy.py','parse','example-sim.log')
    run('deploy.py','review','isolation.csv')
    with (root/'gpio-diag.bin').open('ab') as f: f.write(b'corrupt')
    run('deploy.py','verify',ok=False)
    print('PASS tamper refused and offline extraction checks')
    shutil.copyfile(candidate,out)
    digest=sha(out.read_bytes())
    Path(str(out)+'.sha256').write_text(digest+'  '+out.name+'\n',encoding='ascii')
    print(digest,out)
