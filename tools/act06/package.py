"""Run in Task A worktree with original project root and a fresh private output path."""
from pathlib import Path
import argparse
import json
import os
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

from registry import (check,registry,sha,validate,layout,check_config,APP,ELF,BOOT,
                      BOARD,RELEASES,ACT_ZIP,SENSE_ZIP,R1,W1)
from restore import save,record,verify

HERE=Path(__file__).resolve().parent
TASK=HERE.parents[1]
R1_NAME='PetFeeder-ACT05-R1-PCB-B.zip'


def sums(folder):
    lines=[sha(f.read_bytes())+'  '+f.relative_to(folder).as_posix()+'\n'
           for f in sorted(folder.rglob('*')) if f.is_file()]
    save(folder/'SHA256SUMS',''.join(lines).encode())


def zip_dir(source,dest):
    with ZipFile(dest,'x') as out:
        for file in sorted(source.rglob('*')):
            if file.is_file():
                name=file.relative_to(source).as_posix()
                out.writestr(ZipInfo(name),file.read_bytes(),compress_type=ZIP_DEFLATED)
    digest=sha(dest.read_bytes())
    save(Path(str(dest)+'.sha256'),(digest+'  '+dest.name+'\n').encode())
    print(digest,dest)


def release(path,pin):
    check(sha(path.read_bytes())==pin,'bad release '+path.name)
    with ZipFile(path) as z:
        check(len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None,'archive failed')
        files={k:z.read(k) for k in z.namelist()}
        for line in files['SHA256SUMS'].decode().splitlines():
            digest,name=line.split('  ',1)
            check(digest==sha(files[name]),'manifest mismatch '+name)
        return files


def archive(root,out):
    os.umask(0o077)
    out.mkdir()
    vault=out/'workstation'
    kit=out/'windows'
    vault.mkdir()
    kit.mkdir()
    builds=root/'firmware/petfeeder/build'
    key=builds/'act04-review.key'
    check(key.is_file() and not key.is_symlink() and key.stat().st_size>0 and
          key.stat().st_mode&0o077==0,'local key protection')
    data={}
    for name,pin in {**RELEASES,R1_NAME:R1,'PetFeeder-W1-rev400.zip':W1}.items():
        path=(TASK if pin==R1 else root)/'dist/windows_flash'/name
        if pin==W1:
            path=root/'logs/act06-input'/name
        data[name]=release(path,pin)
        save(vault/name,path.read_bytes())
    a,s,r=data[ACT_ZIP],data[SENSE_ZIP],data[R1_NAME]
    m=json.loads(r['manifest.json'])
    check(r['app.bin']==a['app.bin'] and sha(a['board.py'])==BOARD and a['board.py']==r['board.py']
          and bytes.fromhex(m['public_der']) in a['app.bin'],'R1 binding')
    images=registry()
    for name,sub,z,member in [('ACT04','act04',a,'app.bin'),('SENSE','DEMO-01-SENSE',s,'petfeeder.bin')]:
        d=builds/('deploy-'+sub)
        binary=z[member]
        validate(images[name],binary)
        check(binary==(d/'petfeeder.bin').read_bytes(),'different deployment')
        elf=sha((d/'petfeeder.elf').read_bytes())
        check(binary[176:208].hex()==elf and (name!='ACT04' or elf==ELF),'ELF mismatch')
        check_config((d/'sdkconfig').read_bytes())
        layout((d/'partition_table/partition-table.bin').read_bytes())
        boot=(d/'bootloader/bootloader.bin').read_bytes()
        check(boot[2:4]==b'\x02O' and (sha(boot)==BOOT if name=='ACT04' else boot==s['bootloader.bin']),
              'boot provenance')
        save(kit/images[name]['file'],binary)
        subdir=vault/name
        subdir.mkdir()
        for f in ['petfeeder.elf','bootloader/bootloader.bin','partition_table/partition-table.bin',
                  'sdkconfig','flash_args','project_description.json','flasher_args.json']:
            save(subdir/Path(f).name,(d/f).read_bytes())
        save(subdir/'app.bin',binary)
        for f in ('manifest.json','SHA256SUMS'):
            if f in z:
                save(subdir/('release-'+f),z[f])
    layout(s['partition-table.bin'])
    save(kit/'act.pt',s['partition-table.bin'])
    for f in sorted((builds/'act04').glob('sdkconfig.*')):
        if f.name!='sdkconfig.defaults' and f.is_file() and f.suffix!='.old':
            save(vault/'ACT04'/f.name,f.read_bytes())
    for f in ('sdkconfig.defaults','dependencies.lock','partitions.csv','components/servo/public.hpp'):
        save(vault/Path(f).name,(builds/'act04'/f).read_bytes())
    for tag in ['act04','act05']:
        dest=vault/('tools-'+tag)
        dest.mkdir()
        for f in sorted((TASK/'tools'/tag).iterdir()):
            if f.suffix in {'.py','.md','.sh','.patch','.cpp','.hpp','.inc'}:
                save(dest/f.name,f.read_bytes())
    for f in ['act05/review-record.md','act06/review-record.md']:
        save(vault/f.replace('/','-'),(root/'logs'/f).read_bytes())
    save(vault/'static.json',(HERE/'field.json').read_bytes())
    for f in ['act03-result.md','act04.md','act05.md']:
        save(vault/f,(TASK/'docs'/f).read_bytes())
    for f in ['manifest.json','pcb.py']:
        save(kit/f,r[f])
    for f in ['registry.py','restore.py','review.py','field.json','SENSE-IOT.template.json']:
        save(kit/f,(HERE/f).read_bytes())
    for f in ('W3_WINDOWS.md','W3_COMPATIBILITY.md','ELECTRICAL_REVIEW.md'):
        save(kit/f,(TASK/'docs/act06'/f).read_bytes())
    # Keep original request identifiers out of Git. Read both immutable archived requests.
    retired=set()
    for path in [TASK/'logs/act05-r1/20261230-005602-672670/review-request.zip',
                 root/'logs/act06/20261230-014910-358056/review-request.zip']:
        with ZipFile(path) as z:
            retired.add(json.loads(z.read('request.json'))['status']['boot'])
        save(vault/(path.parent.name+'.zip'),path.read_bytes())
    desc=json.loads((vault/'ACT04/project_description.json').read_bytes())
    check(desc['git_revision']=='v5.5.4' and desc['target']=='esp32s3','IDF or target')
    compiler,=list((builds/'deploy-act04/CMakeFiles').glob('*/CMakeCXXCompiler.cmake'))
    save(vault/'CMakeCXXCompiler.cmake',compiler.read_bytes())
    meta=dict(build=dict(idf=desc['git_revision'],project_version=desc['project_version'],
                         target=desc['target'],elf=ELF),
              images=images,release_zips={**RELEASES,R1_NAME:R1},w1_package=W1,
              r1_files={k:sha(v) for k,v in r.items()},retired_boots=sorted(retired),
              receipt=r'%LOCALAPPDATA%\PetFeeder\ACT04\installed.sha256',
              receipt_format='64 lowercase hex ASCII, no newline',motion='HOLD')
    for directory in (kit,vault):
        record(directory/'RECOVERY_MANIFEST.json',meta)
        sums(directory)
    verify(kit)
    return kit


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    kit=archive(args.root.resolve(),args.out.resolve())
    zip_dir(kit,args.out/'PetFeeder-ACT06-W3-Recovery.zip')
