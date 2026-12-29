"""Freeze two W2 installation kits, using the exact previously verified app images."""
import os,sys,json,zipfile
from pathlib import Path
import switch as sw
from verify import verify
os.umask(0o077)
here=Path(__file__).resolve().parent
repo=here.parents[2]
base=repo.parents[1]
kit=base/'logs/int01b-field/W2'
target=kit/'FINAL-R3'
assert kit.resolve()==kit and kit.stat().st_uid==os.getuid() and not kit.stat().st_mode&0o077
target.mkdir(mode=0o700,exist_ok=True)
assert target.resolve()==target and not target.stat().st_mode&0o077
evidence=json.loads((repo/'docs/integration/evidence/int01b-releases.json').read_bytes())
build=base/'firmware/petfeeder/build'
sense=(build/'deploy-DEMO-01-SENSE/petfeeder.bin').read_bytes()
sw.check_image('SENSE',sense)
r3=(build/'deploy-H05-B1-PWR-R3/bootloader/bootloader.bin').read_bytes()
assert len(r3)==22272 and sw.sha(r3)==sw.BOOT
assert sw.sha((build/'deploy-DEMO-01-SENSE/partition_table/partition-table.bin').read_bytes())==sw.TABLE_SHA
for mode in ['FULL','CORE']:
    src=kit/('INT01B-'+mode)
    m,app=verify(src)
    ev,=[x for x in evidence if x['classification']=='PRIVATE' and x['profile']==mode]
    assert all(m[k]==v for k,v in ev.items() if k!='zip_sha256')
    old=kit/f'PetFeeder-INT01B-{mode}-PRIVATE.zip'
    assert sw.sha(old.read_bytes())==ev['zip_sha256']
    with zipfile.ZipFile(old) as z:
        assert z.read('app.bin')==app and z.testzip() is None
    assert app==(repo/f'firmware/petfeeder/build/int01b/private-{mode}-w2/petfeeder.bin').read_bytes()
    dest=target/('INT01B-'+mode)
    dest.mkdir()
    sw.ROOT=dest
    m.update(build_bootloader_sha256=m['bootloader_sha256'],installed_bootloader_sha256=sw.BOOT,
             installed_bootloader_source='H05-B1-PWR-R3',installed_bootloader_bytes=22272,
             installed_bootloader_basis='W1-R1 confirmed, live comparison mandatory',
             deployment_tool='FINAL-R3',source_whitelist={k:dict(length=n,sha256=h,offset=sw.OFF,end_exclusive=sw.OFF+n)
               for k,(n,h) in sw.PINS.items() if (k,mode) in sw.ROUTES},recovery='SENSE',
             w1_archive_sha256='724478837342e3d92362978102d1cc8dde7e47a434843aa3a3f89801cce287f2')
    sw.save(dest/'release_manifest.json',m)
    for name in ['app.bin','D02-profile.json','identity.py','logs.py','stats.py','verify.py']:
        sw.put(dest/name,(src/name).read_bytes())
    for name in ['switch.py','README.md']:sw.put(dest/name,(here/name).read_bytes())
    # Include only the receive and binding helpers. The old independent CLI is superseded.
    helper=(here.parent/'windows/vis05_capture.py').read_text().split('def main():')[0]
    sw.put(dest/'vis05_capture.py',helper.encode())
    sw.put(dest/'sense.bin',sense)
    sw.put(dest/'verify.bat',b'@echo off\r\ncd /d "%~dp0"\r\npy -3 -B switch.py check\r\n')
    sw.put(dest/'SHA256SUMS',''.join(sw.sha(p.read_bytes())+'  '+p.name+'\n' for p in sorted(dest.iterdir())).encode())
    sw.package()
    archive=target/f'PetFeeder-INT01B-{mode}-PRIVATE-FINAL-R3.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dest.iterdir()):z.write(p,p.name)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None and all(z.read(n)==(dest/n).read_bytes() for n in z.namelist())
    digest=sw.sha(archive.read_bytes())
    sw.put(archive.with_suffix('.zip.sha256'),(digest+'  '+archive.name+'\n').encode())
    print(mode,len(app),sw.sha(app),archive.stat().st_size,digest)
