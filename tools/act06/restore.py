"""W3. No serial imports, enumeration or reset on verify/plan."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from registry import (OFF, LIMIT, FLASH, APP, ELF, SENSE, TABLE, BOOT, BOARD, RELEASES, registry, validate, layout, check, sha)
import io
import subprocess
import time
from types import SimpleNamespace



def save(path, data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    check(path.read_bytes() == data, 'local write failed')


def record(path, obj):
    save(path, json.dumps(obj, indent=2, ensure_ascii=False).encode())


def load(path):
    return json.loads(path.read_bytes())


def checksums(directory, name):
    files = {}
    for line in (directory / name).read_text('utf-8-sig').splitlines():
        m = re.fullmatch(r'([a-fA-F0-9]{64}) [ *]([a-zA-Z0-9_.-]+)', line)
        check(m and m[2].lower() not in files, 'invalid checksum list')
        path = directory / m[2]
        check(path.is_file() and not path.is_symlink(), 'missing or linked file')
        digest = sha(path.read_bytes())
        check(digest == m[1].lower(), 'checksum mismatch')
        files[m[2].lower()] = digest
    return files


def verify(root=ROOT):
    files = checksums(root, 'SHA256SUMS')
    check(set(files) == {x.name.lower() for x in root.iterdir()
                         if x.is_file() and x.name != 'SHA256SUMS'}, 'unexpected file set')
    images = registry()
    check(load(root/'RECOVERY_MANIFEST.json')['images'] == images, 'registry mismatch')
    check({'restore.py','review.py','registry.py','pcb.py','field.json','act.pt','manifest.json',
           'app.bin','sense.bin','recovery_manifest.json'} <= files.keys(),'incomplete kit')
    for image in images.values():
        if image['release_status']=='RELEASED':
            validate(image,(root/image['file']).read_bytes())
    a = (root/'app.bin').read_bytes()
    m = load(root/'manifest.json')
    check(a[176:208].hex()==m['elf']==ELF and m['app']==APP and bytes.fromhex(m['public_der']) in a,
          'wrong R1 manifest')
    layout((root/'act.pt').read_bytes())
    return images


def plan(images, source, target):
    for key in (source,target):
        check(key in images and images[key]['release_status']=='RELEASED', key+' UNREGISTERED')
        check(images[key]['image_id']==key, 'wrong registry ID')
    check(source==target or target in images[source]['allowed_transitions'], 'transition refused')
    return images[source],images[target]


def history(state):
    check((state/'installed.sha256').read_bytes() == APP.encode(), 'original ACT04 receipt required')
    entries={f.name:sha(f.read_bytes()) for f in state.iterdir() if f.is_file()}
    for receipt in state.parent.glob('ACT05*/installed.sha256'):
        entries[receipt.parent.name+'/installed.sha256']=sha(receipt.read_bytes())
    return entries


# BOOT remains the ACT04 build artifact pin. Installed identity is independent.
R3 = '15c58e07fe33f0fc478f3589fc2003ae07a7f6ee7e3f3507590498a54d62b43a'
BOOT_SIZE = 22272
R3_NAME = 'H05-B1-PWR-R3'


def installed_boot(folder, files, boot, proof):
    check(len(boot)==0x9000 and boot[2:4]==bytes([2, 0x4f]), 'W1 boot region')
    active = boot[:BOOT_SIZE]
    digest = sha(active)
    check(digest in (BOOT, R3), 'unknown W1 bootloader')
    kind = R3_NAME if digest == R3 else 'ACT04'
    r1 = bool({'r3.boot', 'boot-proof.json'} & files.keys())
    expected = dict(old=APP, sense=SENSE, nvs_unchanged_before_reset=True)
    if r1:
        check(files.get('r3.boot') == R3 and 'boot-proof.json' in files,
              'incomplete W1-R1 boot evidence')
        check((folder/'r3.boot').stat().st_size == BOOT_SIZE, 'wrong R3 length')
        identity = dict(boot_source=kind, boot_sha256=digest,
                        boot_length=BOOT_SIZE, partition_sha256=TABLE)
        check(load(folder/'boot-proof.json') == identity, 'W1-R1 boot proof mismatch')
        size = registry()['SENSE']['app_size']
        expected.update(address=OFF, length=size, end_exclusive=OFF+size,
                        readback_equal=True, boot=identity)
    else:
        check(kind == 'ACT04', 'R3 requires W1-R1 evidence')
    reference = 'r3.boot' if kind == R3_NAME else 'act.boot'
    check(active == (folder/reference).read_bytes(), 'W1 boot mismatch')
    check(proof == expected and proof['nvs_unchanged_before_reset'] is True and
          (not r1 or proof['readback_equal'] is True), 'W1 completion not proven')
    return kind, r1


def backup(folder):
    # W1 snapshot writes BACKUP.sha256 before install writes verified.json.
    files = checksums(folder, 'BACKUP.sha256')
    pins = {'app.bin':APP, 'installed.sha256':sha(APP.encode()), 'act.pt':TABLE,
            'act.boot':BOOT, 'board.py':BOARD, **{k.lower():v for k,v in RELEASES.items()}}
    check(all(files.get(k)==v for k,v in pins.items()), 'missing or wrong W1 release/receipt')
    check({'device.json','factory.bin','boot.bin','partition.bin','nvs.bin','recovery.txt',
           'wrk.sha256'} <= files.keys(), 'incomplete W1 snapshot')
    check({p.name.lower() for p in folder.iterdir() if p.is_file()} ==
          set(files)|{'backup.sha256','verified.json'}, 'incomplete or unexpected W1 files')
    check((folder/'nvs.bin').stat().st_size==0x5000, 'short W1 NVS')
    check((folder/'partition.bin').read_bytes()==(folder/'act.pt').read_bytes().ljust(4096,b'\xff'),
          'W1 layout mismatch')
    boot=(folder/'boot.bin').read_bytes()
    proof=load(folder/'verified.json')
    kind,r1=installed_boot(folder,files,boot,proof)
    factory = (folder/'factory.bin').read_bytes()
    check(len(factory)==LIMIT and factory.startswith((folder/'app.bin').read_bytes()), 'bad factory')
    check(APP in (folder/'recovery.txt').read_text(), 'missing recovery reference')
    listing={line.split()[1]:line.split()[0] for line in (folder/'wrk.sha256').read_text().splitlines()
             if re.fullmatch(r'[0-9a-f]{64}  \S+',line)}
    base='firmware/petfeeder/build/deploy-'
    wanted={base+'act04/petfeeder.bin':APP,base+'DEMO-01-SENSE/petfeeder.bin':SENSE,
            base+'act04/partition_table/partition-table.bin':TABLE,
            base+'act04/bootloader/bootloader.bin':BOOT,
            **{'dist/windows_flash/'+k:v for k,v in RELEASES.items()}}
    if r1:
        wanted[base+'H05-B1-PWR-R3/bootloader/bootloader.bin']=R3
    check(listing==wanted, 'W1 workstation provenance')
    d=load(folder/'device.json')
    mac=d['mac']
    check(re.fullmatch('[0-9a-f]{12}',mac) and d==dict(mac=mac,chip='ESP32-S3',flash='16MB',
          port='COM17'), 'invalid W1 device')
    return dict(boot_source=kind, boot=files['boot.bin'], partition=files['partition.bin'], device=sha(mac.encode()),
                snapshot=sha((folder/'BACKUP.sha256').read_bytes()),
                verification=sha((folder/'verified.json').read_bytes()))


def check_transition(proof, source, target):
    if proof['boot_source'] == R3_NAME:
        check({source, target} <= {'ACT04', 'SENSE'}, 'unapproved R3 transition')


def read_all(stub):
    chunks = []
    for pos in range(0, FLASH, 0x100000):
        part = stub.read_flash(pos, 0x100000)
        check(len(part)==0x100000 and stub.flash_md5sum(pos,len(part)).lower()==
              hashlib.md5(part).hexdigest(), 'short or inconsistent flash read')
        chunks.append(part)
    return b''.join(chunks)


def transact(stub, write, images, source, target, app, w1, state, audit, confirm):
    src,dst=plan(images,source,target)
    validate(dst,app)
    proof=backup(w1)
    check_transition(proof, source, target)
    previous=history(state)
    check(sha(bytes(stub.read_mac()).hex().encode())==proof['device'], 'wrong chip')
    before=read_all(stub)
    check(sha(before[:0x9000])==proof['boot'], 'bootloader mismatch')
    check(sha(before[0x9000:0xa000])==proof['partition'], 'partition mismatch')
    same=before[OFF:OFF+len(app)]==app
    current=before[OFF:OFF+(len(app) if same else src['app_size'])]
    validate(dst if same else src,current)
    end=OFF+((len(app)+4095)//4096)*4096
    check(end<=OFF+LIMIT, 'partition overflow')
    audit.mkdir()
    save(audit/'previous.bin',current)
    save(audit/'flash-before.bin',before)
    evidence=dict(source=sha(current),target=sha(app),plan=[source,target],history=previous,w1=proof,
                  flash=sha(before),nvs=sha(before[0xa000:0xf000]),prefix=sha(before[:OFF]),
                  suffix=sha(before[end:]),erase_end=end)
    record(audit/'before.json',evidence)
    if not same:
        confirm('RESTORE '+source+' TO '+target+' APP ONLY')
        check(history(state)==previous and backup(w1)==proof, 'input changed')
        record(audit/'write-started.json',evidence)
        write(stub,app)
    check(stub.read_flash(OFF,len(app))==app, 'target readback failed')
    after=read_all(stub)
    check(after[OFF:OFF+len(app)]==app, 'APP changed')
    check(before[:OFF]==after[:OFF] and before[end:]==after[end:], 'non-target bytes changed')
    check(before==after if same else after[OFF+len(app):end]==b'\xff'*(end-OFF-len(app)),
          'unexpected erase tail')
    check(history(state)==previous and backup(w1)==proof, 'audit chain changed')
    status='ALREADY_TARGET' if same else 'RESTORED'
    record(audit/'readback.json',dict(result=status,app=sha(app),nvs=evidence['nvs'],
                                      before=sha((audit/'before.json').read_bytes())))
    stub.hard_reset()
    record(audit/'reset-requested.json',dict(result=status,target=target,preflight='REQUIRED',
                                             motion='HOLD'))
    return status


def write_one(esp,stub,app):
    # W1 install writer, in memory only. No filename, erase range or offset from the CLI.
    file=io.BytesIO(app)
    file.name='petfeeder.bin'
    args=SimpleNamespace(addr_filename=[(OFF,file)],no_stub=False,force=False,compress=True,
        no_compress=False,encrypt=False,encrypt_files=None,erase_all=False,flash_size='keep',
        flash_mode='keep',flash_freq='keep',ignore_flash_encryption_efuse_setting=False)
    stub.WRITE_FLASH_ATTEMPTS=1
    esp.write_flash(stub,args)


def confirm(text):
    check(input('Type exactly '+text+' > ')==text, 'cancelled')


def private(base):
    base.mkdir(exist_ok=True)
    check(not any(not (p/'reset-requested.json').is_file() for p in base.iterdir() if p.is_dir()),
          'incomplete W3 record, preserve and stop')
    sid=subprocess.check_output(['powershell.exe','-NoProfile','-Command',
        '[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value'],text=True,timeout=15).strip()
    check(re.fullmatch(r'S-1-[0-9-]+',sid),'Windows identity')
    subprocess.run(['icacls',str(base),'/inheritance:r','/grant:r','*'+sid+':(OI)(CI)F',
                    '*S-1-5-18:(OI)(CI)F'],check=True,timeout=15)
    return base/time.strftime('%Y%m%d-%H%M%S')


def open_checked(esp,rom,mac):
    check(rom.CHIP_NAME=='ESP32-S3' and not rom.secure_download_mode and
          bytes(rom.read_mac()).hex()==mac and not rom.get_flash_encryption_enabled()
          and not rom.get_secure_boot_enabled(), 'identity or security mismatch')
    stub=rom.run_stub()
    check(esp.detect_flash_size(stub)=='16MB','wrong flash')
    stub.flash_set_parameters(FLASH)
    return stub


def connect(images,source,target,w1,state,audit):
    import esptool
    from importlib.metadata import version
    from serial.tools.list_ports import comports
    check((3,10)<=sys.version_info[:2]<=(3,12) and version('esptool')=='4.9.0',
          'use W1 environment')
    app=(ROOT/images[target]['file']).read_bytes()
    validate(images[target],app)
    confirm('00 APPROVED W3 COM17 EXCLUSIVE B-OUT SERVO-OUT RESET')
    # W1 requires a native serial in addition to the ACT04 binding. Parse only
    # the pinned public digest. Never execute code from a private backup.
    board=(w1/'board.py').read_bytes()
    check(sha(board)==BOARD,'board helper changed')
    binding=re.search(rb'^BOARD="([0-9a-f]{64})"$',board,re.MULTILINE)
    check(binding,'missing original binding')
    ports=[p for p in comports() if p.device.upper()=='COM17']
    check(len(ports)==1 and (ports[0].vid,ports[0].pid)==(0x303a,0x1001),'USB identity')
    mac=re.sub('[:-]','',ports[0].serial_number or '').lower()
    check(sha(mac.upper().encode())==binding[1].decode() and
          sha(mac.encode())==backup(w1)['device'],'W1 USB mismatch')
    chip=esptool.detect_chip(port='COM17',baud=115200,connect_attempts=1)
    try:
        stub=open_checked(esptool,chip,mac)
        return transact(stub,lambda dev,data:write_one(esptool,dev,data),images,source,target,
                        app,w1,state,audit,confirm)
    finally:
        chip._port.close()


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('action',choices=['verify','plan','restore'],nargs='?',default='verify')
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--source')
    parser.add_argument('--target')
    parser.add_argument('--port',choices=['COM17'])
    args=parser.parse_args()
    images=verify()
    print('OFFLINE_VERIFIED package | WINDOWS_UNVERIFIED HARDWARE_UNVERIFIED')
    if args.action=='verify':
        return
    check(args.source and args.target,'explicit --source and --target required')
    src,dst=plan(images,args.source,args.target)
    print(args.source,src['app_size'],'->',args.target,dst['app_size'],'at 0x10000 only')
    if not args.backup:
        check(args.action=='plan','explicit --backup required')
        print('NO BACKUP CHECKED | HOLD')
        return
    proof=backup(args.backup)
    check_transition(proof, args.source, args.target)
    print('Installed bootloader:', proof['boot_source'])
    print('W1 backup consistent. Board not checked.')
    if args.action=='plan':
        return
    check(os.name=='nt' and args.port=='COM17' and sys.stdin.isatty(),'interactive Windows only')
    base=Path(os.environ['LOCALAPPDATA'])/'PetFeeder'
    check(not args.backup.is_symlink() and args.backup.resolve().parent==(base/'W1').resolve(),'expected W1 timestamp folder')
    state=base/'ACT04'
    history(state)
    print('W3: reset invalidates old sessions. B and MG996R must remain unplugged.')
    print(connect(images,args.source,args.target,args.backup,state,private(base/'W3')),
          'NEW PREFLIGHT REQUIRED | MOTION HOLD')


if __name__=='__main__':
    try:
        main()
    except (Exception,KeyboardInterrupt) as exc:
        sys.exit('HOLD | preserve records, no retry | '+str(exc))
