"""Generate after link. No image is authorized for deployment here."""
import hashlib, json, subprocess, sys
from pathlib import Path

b = Path(sys.argv[1])
profile, mode = sys.argv[2:]
def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()

def record(path):
    data = (b / path).read_bytes()
    return dict(file=path, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())

cfg = (b/'sdkconfig').read_text().splitlines()
flags = {line.split('=')[0].removeprefix('CONFIG_PETFEEDER_')
         for line in cfg if line.startswith('CONFIG_PETFEEDER_') and line.endswith('=y')}
expected = set('BOARD_DEPLOY HX_RAW HX_CAL NETWORK TIME_SERVICE ONENET SENSE_IOT SSD1309 UART_ENVIRONMENT'.split())
if profile == 'FULL':
    expected.add('SENSE_IOT_FULL')
if flags != expected or 'CONFIG_MBEDTLS_EXTERNAL_MEM_ALLOC=y' not in cfg:
    sys.exit('Unexpected profile')
args = json.loads((b/'flasher_args.json').read_text())
if set(args['flash_files']) != {'0x0','0x9000','0x10000'}:
    sys.exit('Unexpected layout')
images = {addr: record(file) for addr,file in args['flash_files'].items()}
room = 8000*1024 - images['0x10000']['bytes']
if room < 0:
    sys.exit('Oversize')
result = dict(profile=profile, classification={'private':'PRIVATE_UNVERIFIED',
    'offline':'OFFLINE_NO_CREDENTIALS'}[mode], deployment_approved=False,
    git=git('rev-parse','HEAD'), dirty=bool(git('status','--porcelain')),
    idf=subprocess.check_output(['idf.py','--version'],text=True).strip(),
    compiler=subprocess.check_output(['xtensa-esp32s3-elf-g++','-dumpversion'],text=True).strip(),
    chip=args['extra_esptool_args']['chip'], flash=args['flash_settings'],
    sdkconfig=record('sdkconfig'), elf=record('petfeeder.elf'), images=images,
    app_offset='0x10000', app_free=room, nvs='0xa000 20K preserve hx_deploy_f Hopper7 Bowl12',
    actuator=False, gpio1='LOW', gpio2='INPUT_PULLDOWN', flags=sorted(flags))
(b/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
print(profile,mode,images['0x10000'],room)
