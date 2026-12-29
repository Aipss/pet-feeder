import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent
OFF=0x10000
TABLE=0x9000
LIMIT=8000*1024

def require(condition,message):
    if not condition:raise RuntimeError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def tools():
    import esptool as esp
    require(getattr(esp,'__version__','')=='4.14.0','Select Python with esptool 4.14.0')
    from esptool.targets.esp32s3 import ESP32S3ROM
    import serial
    require(callable(serial.Serial),'pyserial missing')
    print('esptool',esp.__version__,'pyserial',getattr(serial,'VERSION','imported'))
    return esp,ESP32S3ROM

def write_one(module,stub,image):
    require(0<len(image)<=LIMIT and (len(image)+4095)//4096*4096<=LIMIT,'outside factory')
    f=io.BytesIO(image)
    f.name='verified-app.bin'
    args=SimpleNamespace(addr_filename=[(OFF,f)],erase_all=False,encrypt=False,encrypt_files=None,
        force=False,ignore_flash_encryption_efuse_setting=False,compress=True,no_compress=False,
        no_stub=False,flash_size='keep',flash_mode='keep',flash_freq='keep')
    stub.WRITE_FLASH_ATTEMPTS=1
    module.write_flash(stub,args)

def open_checked(rom):
    require(not rom.secure_download_mode,'restricted download mode')
    require(rom.get_security_info()['chip_id']==9,'not ESP32-S3')
    require(not rom.get_secure_boot_enabled() and not rom.get_flash_encryption_enabled(),'protected device; HOLD')
    return rom.run_stub()


D_PROFILE = "1aafa177f605e7147a9e69f25efa61e72436c245333ade658dd612f2a686104c"
TABLE_SHA = "0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e"
def profile():
    data=(ROOT/'D02-profile.json').read_bytes()
    require(sha(data)==D_PROFILE,'Use original private D02-FW profile.json as D02-profile.json')
    return json.loads(data)

def identify():
    from identity import identity
    require(os.name=='nt','Windows only')
    identity(profile()['usb_binding'])

from verify import verify, inspect
import time

def put(path,data):
    with path.open('xb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    require(path.read_bytes()==data,'backup verification')

def save(path,obj):
    put(path,(json.dumps(obj,indent=2)+'\n').encode())

def prepare(rollback=False):
    m,app=verify(ROOT)
    require(m['classification']=='PRIVATE' and m['private_config_selected'],'PRIVATE required')
    d=profile()
    policy=json.loads((ROOT/'approved.json').read_bytes())
    require(policy['w1_installed_sha256']==d['app'] and policy['boot_sha256']==d['boots']['deploy-act04']
            and policy['target_sha256']==m['app_file_sha256'],'pending W1 or W2 whitelist')
    receipt=(ROOT/'verified.json').read_bytes()
    require(sha(receipt)==policy['w1_receipt_sha256'] and json.loads(receipt)==dict(
        old=d['prior'],sense=d['app'],nvs_unchanged_before_reset=True),'W1 receipt')
    if not rollback:
        require(time.time()+600<m['token_expiry_epoch'],'configuration expired')
    else:
        recovery=(ROOT/'before-install'/'factory.bin').read_bytes()
        require(len(recovery)==LIMIT and sha(recovery[:d['size']])==d['app'],'invalid recovery')
        inspect(recovery[:d['size']])
        app=recovery[:d['size']]
    return d,m,app,policy

def transact(module,stub,plan,rollback,confirm):
    d,m,dst,policy=plan
    require(module.detect_flash_size(stub)=='16MB','flash size')
    stub.flash_set_parameters(16*1024*1024)
    folder=ROOT/('before-rollback' if rollback else 'before-install')
    snap={}
    for key,offset,n in [('boot',0,TABLE),('partition',TABLE,4096),('nvs',0xa000,20480),('factory',OFF,LIMIT)]:
        b=stub.read_flash(offset,n)
        require(len(b)==n and stub.flash_md5sum(offset,n).lower()==hashlib.md5(b).hexdigest(),'unstable read')
        snap[key]=b
    boot=snap['boot'][:d['boot_size']]
    table=snap['partition']
    require(sha(boot)==policy['boot_sha256'] and boot[2:4]==dst[2:4]==b'\x02O'
            and sha(table[:3072])==TABLE_SHA and table[3072:]==b'\xff'*1024,'loader or partition')
    factory=snap['factory']
    src=factory[:m['app_file_bytes'] if rollback else d['size']]
    require(sha(src)==(m['app_file_sha256'] if rollback else d['app']),'source mismatch')
    inspect(src)
    if not rollback and policy.get('w1_factory_sha256') is not None:
        require(sha(factory)==policy['w1_factory_sha256'],'factory mismatch')
    folder.mkdir()
    for key,data in snap.items():put(folder/(key+'.bin'),data)
    save(folder/'backup.json',{k:sha(v) for k,v in snap.items()})
    confirm('APP ONLY '+('RESTORE W1 ' if rollback else m['profile']+' ')+sha(dst)[:12])
    write_one(module,stub,dst)
    readback=stub.read_flash(OFF,len(dst))
    require(readback==dst,'app readback')
    for key,offset in [('boot',0),('partition',TABLE),('nvs',0xa000)]:
        require(stub.read_flash(offset,len(snap[key]))==snap[key],'protected area changed')
    report=dict(action='rollback' if rollback else 'install',source_app_sha256=sha(src),
                source_bytes=len(src),source_factory_sha256=sha(factory),app_file_sha256=sha(dst),
                readback_sha256=sha(readback),flash_offset=OFF,readback_length=len(dst),
                partition_sha256=sha(table[:3072]),installed_bootloader_sha256=sha(boot),
                bootloader_length=len(boot),nvs_unchanged_before_reset=True,
                firmware_version=inspect(dst)['firmware_version'],startup='PENDING',profile='W1' if rollback else m['profile'])
    if not rollback:report.update(git_commit=m['git_commit'],embedded_digest=m['embedded_digest'])
    save(folder/'readback.json',report)
    print('APP verified. No automatic reset. Await separate startup clearance.')
    return report

def finish(rows):
    m,_=verify(ROOT)
    r=json.loads((ROOT/'before-install/readback.json').read_bytes())
    require(not (ROOT/'before-rollback').exists() and r['action']=='install' and
            r['app_file_sha256']==r['readback_sha256']==m['app_file_sha256'] and
            r['readback_length']==m['app_file_bytes'] and r['git_commit']==m['git_commit'],'readback')
    status=None
    count=0
    online=ack=False
    for d in rows:
        if d['type']=='@S1':
            require(not d['fault_active'] and d['boot_id'] and
                    (not status or (status['boot_id']==d['boot_id'] and status['ms']<=d['ms'])),'fault or reboot')
            status=d
            online|=d['wifi']==5 and d['utc_valid']==1 and d['mqtt']==6 and d['mqtt_connections']>0
            ack|=d['accepted']>0
        if status and d['type']=='@D1':
            require(not d['pin1'] and not d['pin2'],'inhibit')
            if (d['hrev'],d['brev'])==(7,12) and all(d[k] for k in ['hc','bc','hv','bv']) and all(
                    d[k] is not None and 0<=d['ms']-d[k+'ms']<750 for k in ['h','b']):
                count+=1
    require(status and count>=3,'missing healthy samples')
    r.update(startup='SENSE_OBSERVED',boot_id=status['boot_id'],reset_reason=status['reset'],
             hopper_revision=7,bowl_revision=12,online_observed=bool(online),
             platform_ack_observed=bool(ack),inferences=status['inferences'],
             version_source='verified Flash APP descriptor')
    save(ROOT/'ACT06-R1-installed.json',r)
    print('Receipt recorded. Online observed',bool(online),'property ACK observed',bool(ack))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['preflight','install','rollback','startup'])
    parser.add_argument('--exclusive',action='store_true')
    args=parser.parse_args()
    rollback=args.action=='rollback'
    plan=prepare(rollback)
    if args.action=='preflight':
        print('Offline checks only. Actual source requires verified Flash reads.')
        return
    require(args.exclusive and sys.stdin.isatty() and os.name=='nt','Windows exclusive handover required')
    def confirm(s):
        require(input('Type '+s+' > ')==s,'cancelled')
    if args.action=='startup':
        from logs import capture,records
        confirm('W2 BOOT RELEASED')
        with (ROOT/'startup.jsonl').open('x',encoding='ascii') as out:
            def stream():
                for row in records(capture(120)):
                    print(json.dumps(row),file=out,flush=True)
                    yield row
            finish(stream())
        return
    module,chip=tools()
    confirm('00 RELEASED W1 RESET ALLOWED B-OUT SERVO-OUT')
    identify()
    rom=chip('COM17',115200)
    try:
        rom.connect(mode='default_reset',attempts=1,warnings=False)
        require(sha(bytes(rom.read_mac()).hex().upper().encode())==plan[0]['usb_binding'],'MAC mismatch')
        transact(module,open_checked(rom),plan,rollback,confirm)
    finally:
        rom._port.close()

if __name__=='__main__':
    try: main()
    except (Exception,KeyboardInterrupt) as error:
        sys.exit('HOLD no retry or reset. '+(str(error) if type(error)==RuntimeError else type(error).__name__))
