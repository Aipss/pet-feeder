"""Pack already linked images. Private output path is fixed outside the integration worktree."""
from pathlib import Path
import datetime as dt
import json, os, re, shutil, subprocess, sys, zipfile
from field_check import root, check, c
sys.path.insert(0,str(root/'tools/integration/windows'))
from verify import inspect, sha, require, verify
from switch import D_PROFILE

def save(path,data):
    path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')

def resources(log,components):
    rows=log.split('│ DIRAM')[-1].split('│ RTC')[0]
    values={k:int(re.search(r'\.'+k+r'\s+│\s+(\d+)',rows)[1]) for k in ['text','vectors','bss','data']}
    size=int(re.search(r'Total image size: (\d+)',log)[1])
    ranking=re.findall(r'│ (lib[^ ]+\.a)\s+│\s+(\d+)',components)
    return dict(diram=int(re.search(r'│\s*(\d+)',rows)[1]),iram=values['text']+values['vectors'],
        dram=values['data']+values['bss'],sections=values,idf_image_size=size,
        top_components={k:int(v) for k,v in ranking[:10]})

def package(b,log,profile_path=None):
    os.umask(0o077)
    source=json.loads((b/'manifest.json').read_bytes())
    mode=source['profile']
    private=profile_path is not None
    kind='PRIVATE' if private else 'PUBLIC'
    require(not source['dirty'] and not source['actuator'] and mode in ('FULL','CORE') and
        source['classification']==('PRIVATE_UNVERIFIED' if private else 'OFFLINE_NO_CREDENTIALS'),'classification')
    repo=Path(c.git('rev-parse','--path-format=absolute','--git-common-dir')).parent
    base=repo/'logs/int01b-field/W2' if private else root/'dist/integration'
    require(base.resolve()==base,'path')
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    require(not base.stat().st_mode&0o077 and base.stat().st_uid==os.getuid(),'output permissions')
    dest=base/('INT01B-'+mode)
    app=(b/'petfeeder.bin').read_bytes()
    meta=inspect(app)
    boot=(b/'bootloader/bootloader.bin').read_bytes()
    table=(b/'partition_table/partition-table.bin').read_bytes()
    cfg=(b/'sdkconfig').read_bytes()
    for item,data in [(source['images']['0x0'],boot),(source['images']['0x9000'],table),
                      (source['images']['0x10000'],app),(source['sdkconfig'],cfg),(source['elf'],(b/'petfeeder.elf').read_bytes())]:
        require(sha(data)==item['sha256'] and len(data)==item['bytes'],'build artifacts changed')
    require(meta['elf_sha256']==source['elf']['sha256'] and boot[2:4]==app[2:4] and
            b'CONFIG_INT01B=y' in cfg and b'CONFIG_MBEDTLS_EXTERNAL_MEM_ALLOC=y' in cfg,'configuration')
    expiry=None
    if private:
        check()
        wifi,cloud=c.WIFI.read_text(),c.CLOUD.read_text()
        expiry=c.validate(wifi,cloud)
        require(c.CA.read_bytes() in app and c.assignment(cloud,'onenet_token').encode() in app,'cloud selection')
        for k in ['wifi_ssid','wifi_password']:
            require(bytes(int(x,8) for x in re.findall('[0-7]{3}',c.assignment(wifi,k))) in app,'WiFi selection')
        require(sha(profile_path.read_bytes())==D_PROFILE,'identity file')
    else:
        require(b'version=2018-10-31&res=' not in app and not list((b.parents[2]/'components').rglob('*.private.*')),'offline inputs')
    symbols=subprocess.check_output(['nm','-C',b/'petfeeder.elf'],text=True)
    common=['hx711::start','system_state::read_weight','environment_uart::start','peripheral::start',
        'integration::monitor','network::start','time_service::start','esp_wifi_start','sntp_init',
        'esp_mqtt_client_start','mbedtls_ssl_handshake','onenet::start','onenet::properties']
    full=['esp_camera_init','CatDetect::load_model','DogDetect::load_model','evaluate_roi',
          'vis03::emit','vis03::latest_event','behavior::Tracker::update']
    forbidden=['servo::start','dispense::start','feeding::start','ledc_set_duty','mcpwm_new_generator']
    require(all(s in symbols for s in common) and all((s in symbols)==(mode=='FULL') for s in full)
            and not any(s in symbols for s in forbidden),'ELF path')
    flash=source['flash']
    meta.update(profile=mode,build_profile=f'INTEGRATED-SENSE-{mode}-{kind}',git_commit=source['git'],
        build_timestamp=dt.datetime.fromtimestamp((b/'petfeeder.bin').stat().st_mtime,dt.timezone.utc).isoformat(),
        timestamp_source='APP file mtime UTC',idf_version=source['idf'],target=source['chip'],app_filename='app.bin',
        flash_offset=65536,partition_sha256=sha(table),partition_bytes=len(table),partition_offset=36864,
        bootloader_sha256=sha(boot),bootloader_bytes=len(boot),bootloader_scope='build only',
        flash_mode=flash['flash_mode'],flash_frequency=flash['flash_freq'],flash_size=flash['flash_size'],
        nvs_offset=40960,nvs_size=20480,classification=kind,private_config_selected=private,
        token_expiry_epoch=expiry,actuator=False,flags=source['flags'],sdkconfig_sha256=sha(cfg),
        linked=common+(full if mode=='FULL' else []),excluded=forbidden,
        resources=resources(log.read_text(),(b/'components.txt').read_text()),installed=False)
    dest.mkdir()
    (dest/'app.bin').write_bytes(app)
    save(dest/'release_manifest.json',meta)
    for name in ['switch.py','stats.py','logs.py','verify.py','verify.bat','identity.py','README.md']:
        shutil.copyfile(root/'tools/integration/windows'/name,dest/name)
    if private:
        shutil.copyfile(profile_path,dest/'D02-profile.json')
    save(dest/'approved.json',dict(w1_installed_sha256=None,w1_receipt_sha256=None,w1_factory_sha256=None,
        boot_sha256=None,target_sha256=None))
    (dest/'SHA256SUMS').write_text(''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in sorted(dest.iterdir())
                                          if p.name!='approved.json'))
    verify(dest)
    archive=base/f'PetFeeder-INT01B-{mode}-{kind}.zip'
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for file in sorted(dest.iterdir()):z.write(file,file.name)
    digest=sha(archive.read_bytes())
    archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n')
    if private:
        fields='profile git_commit app_file_bytes app_file_sha256 embedded_digest image_format_length flash_offset readback_length partition_sha256 bootloader_sha256 bootloader_scope installed'.split()
        save(base/f'ACT06-R1-{mode}-candidate.json',dict({k:meta[k] for k in fields},zip_sha256=digest,
            registration='HOLD until ACT06-R1-installed.json',installed_bootloader_sha256=None))
    print(mode,kind,digest)

if __name__=='__main__':
    if len(sys.argv) not in (3,4):sys.exit('BUILD_DIR BUILD_LOG [D02_PROFILE_FOR_PRIVATE]')
    package(*map(Path,sys.argv[1:]))
