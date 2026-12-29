"""Release pins. Input is an independently reviewed release, never a board dump."""
import hashlib
from pathlib import Path
import struct
from zipfile import ZipFile

OFF, LIMIT, FLASH = 0x10000, 8000*1024, 16*1024*1024
APP = '18f0d567c646fb0168db831c619a0cf7696080fdc0b597b2878bb0b1cd0d1d40'
ELF = 'c1dbb93de1d7463bedf528598782936d87829e4e5b4d2a46319e10a0dd4ef718'
SENSE = 'dd22bd2d53b5c74630bc940d32881ec206f2ba475101e1fe6d5f7dbca92a4c65'
TABLE = '0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e'
BOOT = 'a255ebfca31356cc7d5b7388e8b69328664c4c39f7e6ca31fea1f339a9f40b50'
R1 = 'eee4f59e10320719aa7cd4774f4bc1d5f307a73a6da0658c738d511ad35f3685'
ACT_ZIP = 'PetFeeder-ACT04-SERVO-HOLD.zip'
SENSE_ZIP = 'PetFeeder-DEMO-01-SENSE.zip'
RELEASES = {
    ACT_ZIP:'5d7171422b4aa0060212c976efd08a91f48654d8b54865e62d382b0e24fe831d',
    SENSE_ZIP:'339ffa01026394461bb30bd4b6ce48eb597698cd44259c7f907f5a676e325355',
}
BOARD = 'd14c4c30c2691facb0878b89ef60985af95838652cf0f533b70f399d45f698b7'
W1 = '73154a96b2c470f4f0828b3b06925c51b5f9a68b27904197bfee1b93fb850ae0'
COMMON = dict(target_chip='esp32s3', app_offset=OFF, partition_table_sha256=TABLE,
              flash_size=FLASH, flash_mode='dio', flash_frequency='80m',
              bootloader_compatibility=BOOT, nvs_compatibility='hx_deploy_f/read-only',
              release_status='RELEASED')


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def entry(key, version, digest, size, artifact, filename, edges):
    return dict(COMMON, image_id=key, image_version=version, app_sha256=digest,
                app_size=size, source_artifact=artifact, file=filename, allowed_transitions=edges)


def registry():
    return {
        'ACT04':entry('ACT04','rev400/profile3',APP,3040736,ACT_ZIP,'app.bin',['SENSE']),
        'SENSE':entry('SENSE','DEMO-01-SENSE',SENSE,2955632,SENSE_ZIP,'sense.bin',['ACT04']),
        'SENSE-IOT':dict(image_id='SENSE-IOT',release_status='UNREGISTERED',allowed_transitions=[])
    }


def validate(item, data):
    check(all(item.get(k)==v for k,v in COMMON.items()), 'incompatible release configuration')
    check(len(data)==item['app_size'] and 256 < len(data) <= LIMIT and
          sha(data)==item['app_sha256'], 'wrong APP length or hash')
    check(data[0]==0xe9 and data[2:4]==b"\x02O" and data[12:14]==b'\x09\x00' and
          hashlib.sha256(data[:-32]).digest()==data[-32:], 'bad S3 image')


def layout(pt):
    check(sha(pt)==TABLE, 'unknown partition table')
    for i, expected in enumerate([(1,2,0xa000,0x5000,b'nvs'),(1,1,0xf000,4096,b'phy_init'),
                                  (0,0,OFF,LIMIT,b'factory')]):
        magic,t,sub,off,size,label,flags = struct.unpack_from('<HBBII16sI',pt,i*32)
        check(magic==0x50aa and not flags and (t,sub,off,size,label.rstrip(b'\0'))==expected,
              'layout mismatch')


def register_iot(pins, archive, build):
    """Offline maintainer API. Return candidate only. Production requires reviewed source update."""
    check(pins['image_id']=='SENSE-IOT' and pins['allowed_transitions']==['ACT04']
          and pins['image_version'] and pins['source_artifact']==archive.name
          and sha(archive.read_bytes())==pins['release_sha256']
          and pins['nvs_startup_review']=='COMPATIBLE' and pins['file']=='sense-iot.bin',
          'unreviewed W2 release')
    with ZipFile(archive) as z:
        check(len(z.namelist())==len(set(z.namelist())), 'duplicate member')
        for name in ('petfeeder.bin','partition_table/partition-table.bin','bootloader/bootloader.bin'):
            check(z.read(Path(name).name)==(build/name).read_bytes(), 'release differs from build')
        layout(z.read('partition-table.bin'))
        data=z.read('petfeeder.bin')
        validate(pins,data)
        check(z.read('bootloader.bin')[2:4]==b'\x02O', 'boot configuration')
    config=(build/'sdkconfig').read_bytes()
    check(sha(config)==pins['sdkconfig_sha256'] and data[176:208].hex()==
          sha((build/'petfeeder.elf').read_bytes())==pins['elf_sha256'], 'build provenance')
    check_config(config)
    check(pins['app_sha256'] not in (APP,SENSE), 'image alias')
    return dict(pins)


def check_config(config):
    for k,v in [('IDF_TARGET','esp32s3'),('ESPTOOLPY_FLASHMODE','dio'),
                ('ESPTOOLPY_FLASHSIZE','16MB'),('ESPTOOLPY_FLASHFREQ','80m')]:
        check(f'CONFIG_{k}="{v}"' in config.decode().splitlines(), 'wrong '+k)
