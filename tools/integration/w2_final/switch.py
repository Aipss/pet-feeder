"""Windows W2 FINAL-R3 only. Use from the sealed package."""
import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timezone
import time

if not (Path(__file__).resolve().parent/"verify.py").exists():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"windows"))
from verify import verify, inspect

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
    require(getattr(esp,'__version__','') in ('4.9.0','4.14.0'),'Use esptool 4.9.0 or 4.14.0')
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

def put(path,data):
    with path.open('xb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    require(path.read_bytes()==data,'backup verification')

def save(path,obj):
    put(path,(json.dumps(obj,indent=2)+'\n').encode())

BOOT = '15c58e07fe33f0fc478f3589fc2003ae07a7f6ee7e3f3507590498a54d62b43a'
OLD = '18f0d567c646fb0168db831c619a0cf7696080fdc0b597b2878bb0b1cd0d1d40'
BUILD = '7946462628250883f25ce642083385d66a87f3c8'
PINS = {
    'SENSE': (2955632,'dd22bd2d53b5c74630bc940d32881ec206f2ba475101e1fe6d5f7dbca92a4c65'),
    'FULL': (3633456,'402868c2bbe09fa34ca6d9316c55a63e4705292c2d58aa976d78dc5082a92365'),
    'CORE': (966192,'826189ecb965e722b45eec72110bbeef945a1c419f2d13b82c8bd328a12c9de1')
}
ROUTES={('SENSE','FULL'),('SENSE','CORE'),('FULL','CORE'),('FULL','SENSE'),('CORE','SENSE')}

def check_image(name,data):
    require((len(data),sha(data))==PINS[name],name+' source length or digest')
    return inspect(data)

def package():
    m,target=verify(ROOT)
    require(m['classification']=='PRIVATE' and m['private_config_selected'] and
            m['git_commit']==BUILD and m['token_expiry_epoch']==1799175099,'wrong private release')
    check_image(m['profile'],target)
    sense=(ROOT/'sense.bin').read_bytes()
    check_image('SENSE',sense)
    d=profile()
    require(d['boot_size']==22272 and d['boots']['deploy-H05-B1-PWR-R3']==BOOT and
            (d['size'],d['app'])==PINS['SENSE'] and d['prior']==OLD and d['table']==TABLE_SHA,
            'R3 binding')
    build_loaders={'FULL':'e19dd77a56f1446e4d4265f3d9e52519f54bdc2cfe62b5f2bf529a80058421da',
                   'CORE':'9191dc1fe64504b7a1b474af75d754a36e54bff79f2ebfa44a9f557593eeb6d7'}
    require(m['bootloader_sha256']==build_loaders[m['profile']],'build provenance')
    return m,target,sense

def unique(items):
    obj={}
    for k,v in items:
        require(k not in obj,'duplicate receipt field')
        obj[k]=v
    return obj

def receipt(raw):
    # W1-R1 was issued on Windows. Validate its approved values, not a reserialized file hash.
    doc=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    require(isinstance(doc,dict),'W1 object')
    def expect(keys,value):
        vals=[doc[k] for k in keys.split() if k in doc and not isinstance(doc[k],dict)]
        if type(value) is int:
            vals=[int(v,0) if isinstance(v,str) else v for v in vals]
        require(vals and all(type(v) is type(value) and v==value for v in vals),'W1 '+keys.split()[0])
    expect('old old_sha256 old_app_sha256 prior_sha256 act04_sha256 old_app prior',OLD)
    expect('sense sense_sha256 sense_app_sha256 app_sha256 new_sha256 app new_app_sha256',PINS['SENSE'][1])
    expect('boot_source','H05-B1-PWR-R3')
    expect('boot_length',22272)
    expect('boot_sha256',BOOT)
    expect('partition_sha256 partition_table_sha256',TABLE_SHA)
    expect('nvs_unchanged_before_reset',True)
    expect('readback_equal',True)
    expect('length app_length app_bytes sense_length sense_bytes readback_length app_size size bytes app_file_bytes sense_size',PINS['SENSE'][0])
    expect('address offset app_offset flash_offset base addr app_address',OFF)
    expect('end_exclusive',OFF+PINS['SENSE'][0])
    if 'readback_sha256' in doc:expect('readback_sha256',PINS['SENSE'][1])
    return sha(raw)

def plan(source,restore=False,w1=None):
    m,app,sense=package()
    dest='SENSE' if restore else m['profile']
    require((source,dest) in ROUTES and (not restore or source==m['profile']),'route')
    if not restore:
        require(time.time()+600<m['token_expiry_epoch'],'expired or near expiry')
    original=None
    if source=='SENSE':
        if w1 is None:
            w1=Path(os.environ['LOCALAPPDATA'])/'PetFeeder/W1/20261230-044943/verified.json'
        original=receipt(w1.read_bytes())
    return source,dest,sense if restore else app,original

def execute(module,stub,prepared,confirm,revision):
    source,dest,image,original=prepared
    require((source,dest) in ROUTES and (original or source!='SENSE'),'missing W1 evidence')
    desc=check_image(dest,image)
    m,app,sense=package()
    require(image==(sense if dest=='SENSE' else app) and (source if dest=='SENSE' else dest)==m['profile'],'target mismatch')
    require(module.detect_flash_size(stub)=='16MB' and 0<=revision<=99,'flash size or revision')
    stub.flash_set_parameters(16*1024*1024)
    snap={}
    regions=[('boot',0,TABLE),('partition',TABLE,4096),('nvs',0xa000,20480),
             ('phy_init',0xf000,4096),('factory',OFF,LIMIT)]
    for key,addr,n in regions:
        print('Backing up',key,n,flush=True)
        data=stub.read_flash(addr,n)
        require(len(data)==n and stub.flash_md5sum(addr,n).lower()==hashlib.md5(data).hexdigest(),'backup read '+key)
        snap[key]=data
    boot=snap['boot'][:22272]
    table=snap['partition']
    require(sha(boot)==BOOT and boot[2:4]==image[2:4]==b'\x02O','R3 bootloader')
    require(sha(table[:3072])==TABLE_SHA and table[3072:]==b'\xff'*1024,'partition')
    n=PINS[source][0]
    current=stub.read_flash(OFF,n)
    require(current==snap['factory'][:n],'source changed')
    check_image(source,current)
    folder=ROOT/('W2-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-'+source+'-'+dest)
    folder.mkdir(mode=0o700)
    for key,data in snap.items():put(folder/(key+'.bin'),data)
    put(folder/'source-app.bin',current)
    save(folder/'backup.json',{k:sha(v) for k,v in snap.items()})
    print('Backup',folder.name,'verified. Target',dest,len(image),sha(image))
    confirm('APP ONLY '+source+' TO '+dest+' '+sha(image)[:12])
    put(folder/'write-started',b'No automatic retry or reset.\n')
    write_one(module,stub,image)
    readback=stub.read_flash(OFF,len(image))
    require(readback==image and sha(readback)==PINS[dest][1],'readback failed')
    for key,addr,nbytes in regions[:-1]:
        require(stub.read_flash(addr,nbytes)==snap[key],'protected region changed: '+key)
    r=dict(action='rollback' if dest=='SENSE' else 'install',profile=dest,source_profile=source,
           source_app_sha256=sha(current),source_bytes=n,source_factory_sha256=sha(snap['factory']),
           w1_verified_sha256=original,app_file_sha256=sha(image),flash_offset=OFF,readback_length=len(image),
           end_exclusive=OFF+len(image),readback_sha256=sha(readback),readback_equal=True,
           partition_sha256=sha(table[:3072]),boot_source='H05-B1-PWR-R3',installed_bootloader_sha256=sha(boot),
           build_bootloader_sha256=m['bootloader_sha256'] if dest!='SENSE' else
               profile()['boots']['deploy-DEMO-01-SENSE'],
           bootloader_length=len(boot),actual_boot_region_sha256=sha(snap['boot']),board_match=True,
           chip_revision=revision,secure_boot=False,flash_encryption=False,anti_rollback=None,
           nvs_unchanged_before_reset=True,phy_unchanged_before_reset=True,
           firmware_version=desc['firmware_version'],embedded_digest=desc['embedded_digest'],
           startup='PENDING',git_commit=BUILD if dest!='SENSE' else None)
    save(folder/'readback.json',r)
    print('PASS full APP readback. No reset. Await authorized startup.')
    return folder

def summary(rows,mode):
    status=None
    last=None
    count=valid=stable=env=visual=events=0
    online=ack=behavior=False
    for d in rows:
        if d['type']=='@S1':
            require(not d['fault_active'] and d['boot_id'] and
                    (not status or (d['boot_id']==status['boot_id'] and d['ms']>=status['ms'])),'fault or reboot')
            status=d
            online|=d['wifi']==5 and d['utc_valid']==1 and d['mqtt']==6 and d['mqtt_connections']>0
            ack|=d['accepted']>0
        elif d['type']=='@V4':
            require(mode=='FULL' and (not status or d['boot_id']==status['boot_id']),'unexpected V4')
            events+=1
            behavior|=bool(d['behavior_valid'])
        elif d['type']=='@D1':
            count+=1
            require(not d['pin1'] and not d['pin2'] and (last is None or d['ms']>=last),'pin or reboot')
            last=d['ms']
            for k,rev in [('h',7),('b',12)]:
                require(d[k+'rev'] in (0,rev),'revision mismatch')
            if (d['hrev'],d['brev'])==(7,12) and all(d[k] for k in ('hv','bv','hc','bc')) and all(
                    d[k] is not None and 0<=last-d[k+'ms']<750 for k in ('h','b')):
                valid+=1
                stable+=int(d['hs'] and d['bs'])
            env+=int(all(d[k+'v'] and d[k+'temp'] is not None and d[k+'rh'] is not None and
                         0<=last-d[k+'ms']<3500 for k in ('r','t')))
            visual+=int(d['vv'] and 0<=last-d['capture']<2000)
    require(count>=3 and valid>=3 and stable>=1 and env>=1 and (mode=='SENSE' or status),'insufficient sensor evidence')
    if mode=='FULL':require(visual and events and status['inferences'],'FULL vision unavailable')
    return dict(startup='SENSE_OBSERVED',boot_id=status['boot_id'] if status else None,
                reset_reason=status['reset'] if status else None,hopper_revision=7,bowl_revision=12,
                reports=count,valid_pairs=valid,stable_pairs=stable,environment_pairs=env,
                vision_frames=visual if mode!='CORE' else None,behavior_events=events if mode=='FULL' else None,
                valid_behavior_observed=behavior if mode=='FULL' else None,
                online_observed=bool(online) if status else None,platform_ack_observed=bool(ack) if status else None,
                last_cloud_phase=status['mqtt'] if status else None)

def capture(seconds, startup):
    from vis05_capture import binding,record
    from logs import capture as receive
    require(1<=seconds<=3600 and (not startup or seconds>=120),'duration')
    m,_,_=package()
    runs=sorted(p for p in ROOT.glob('W2-*') if (p/'write-started').exists())
    require(runs,'missing local installation')
    folder=runs[-1]
    raw=(folder/'readback.json').read_bytes()
    r=json.loads(raw)
    require(r['installed_bootloader_sha256']==BOOT and r['partition_sha256']==TABLE_SHA and
            r['nvs_unchanged_before_reset'] and r['readback_equal'] and r['flash_offset']==OFF and
            (r['readback_length'],r['readback_sha256'])==PINS[r['profile']],'readback mismatch')
    if r['profile']!='SENSE':binding(m,r)
    dest=folder/('capture-'+str(time.time_ns()))
    record(dest,receive(seconds),dict(profile=r['profile'],git_commit=r['git_commit'],
           firmware_version=r['firmware_version'],app_file_sha256=r['app_file_sha256'],
           receipt_sha256=sha(raw),readback_sha256=r['readback_sha256'],requested_seconds=seconds))
    print('Restricted evidence:',dest.relative_to(ROOT))
    with (dest/'records.jsonl').open(encoding='ascii') as stream:
        result=summary(map(json.loads,stream),r['profile'])
    save(dest/'sensors.json',result)
    print('Sensor checks passed. Network observed:',result['online_observed'],'ACK:',result['platform_ack_observed'])
    if startup:
        r.update(result,capture_reference=dest.name,version_source='verified APP descriptor')
        filename='SENSE-restored.json' if r['profile']=='SENSE' else 'ACT06-R1-installed.json'
        save(dest/filename,r)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['check','preflight','install','restore','startup','capture'])
    p.add_argument('source',choices=list(PINS),nargs='?')
    p.add_argument('--receipt',type=Path)
    p.add_argument('--seconds',type=int,default=120)
    p.add_argument('--exclusive',action='store_true')
    a=p.parse_args()
    m,_,_=package()
    print('Package verified:',m['profile'],m['app_file_sha256'])
    print('Expected installed R3',BOOT,'build only',m['bootloader_sha256'])
    print('Battery A and USB connected. Battery B and MG996R disconnected.')
    if a.action=='check':return
    if a.action in ('preflight','install','restore'):
        prepared=plan(a.source,a.action=='restore',a.receipt)
        if a.action=='preflight':
            tools()
            print('Offline source policy passed. Flash checks pending.')
            return
    require(a.exclusive and os.name=='nt' and sys.stdin.isatty(),'exclusive interactive Windows only')
    def confirm(text):
        require(input('Type '+text+' > ')==text,'cancelled')
    if a.action in ('startup','capture'):
        confirm('W2 BOOT RELEASED')
        capture(a.seconds,a.action=='startup')
        return
    module,chip=tools()
    confirm('00 RELEASED W1 RESET ALLOWED A-IN USB-IN B-OUT SERVO-OUT')
    identify()
    rom=chip('COM17',115200)
    try:
        rom.connect(mode='default_reset',attempts=1,warnings=False)
        require(sha(bytes(rom.read_mac()).hex().upper().encode())==profile()['usb_binding'],'MAC mismatch')
        revision=rom.get_chip_revision()
        execute(module,open_checked(rom),prepared,confirm,revision)
    finally:
        rom._port.close()

if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as exc:
        sys.exit('HOLD. No automatic retry/reset. '+(str(exc) if type(exc)==RuntimeError else type(exc).__name__))
