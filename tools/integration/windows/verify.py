"""Offline only. Compare the ZIP SHA-256 against the independent handover first."""
import hashlib, json, struct, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
TABLE_SHA='0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e'
LIMIT=8000*1024

def require(ok, message):
    if not ok: raise ValueError(message)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def inspect(data):
    require(256<len(data)<=LIMIT and data[0]==233 and 0<data[1]<=16 and
            data[2:4]==b'\x02O' and data[12:14]==b'\x09\0' and data[23]==1,'S3 DIO 80 MHz 16MB')
    pos=24
    checksum=0xef
    segments=[]
    for _ in range(data[1]):
        addr,n=struct.unpack_from('<II',data,pos)
        pos+=8
        require(n%4==0 and pos+n<=len(data),'segment')
        segments.append([hex(addr),n])
        for byte in memoryview(data)[pos:pos+n]: checksum^=byte
        pos+=n
    end=(pos//16+1)*16
    require(end+32==len(data) and not any(data[pos:end-1]) and data[end-1]==checksum,'length/padding/checksum')
    require(sha(data[:end])==data[end:].hex(),'embedded hash')
    return dict(app_file_bytes=len(data),image_format_length=end+32,embedded_digest=data[end:].hex(),
                embedded_digest_bytes=end,alignment_bytes=end-pos-1,checksum_offset=end-1,
                segments=segments,app_file_sha256=sha(data),readback_length=len(data),
                elf_sha256=data[176:208].hex(),firmware_version=data[48:80].split(b'\0')[0].decode(),
                app_free=LIMIT-len(data))

def verify(root=ROOT):
    checked=set()
    for row in (root/'SHA256SUMS').read_text().splitlines():
        h,name=row.split('  ')
        require(Path(name).name==name and sha((root/name).read_bytes())==h,'checksum '+name)
        checked.add(name)
    require({'app.bin','release_manifest.json','switch.py','verify.py','logs.py','identity.py'}<=checked,'inventory')
    m=json.loads((root/'release_manifest.json').read_bytes())
    data=(root/'app.bin').read_bytes()
    expected=dict(inspect(data),app_filename='app.bin',flash_offset=65536,partition_sha256=TABLE_SHA,
                  target='esp32s3',flash_mode='dio',flash_frequency='80m',flash_size='16MB',
                  nvs_offset=40960,nvs_size=20480,actuator=False)
    require(all(m[k]==v for k,v in expected.items()) and m['git_commit'].startswith(m['firmware_version'])
            and m['profile'] in ['FULL','CORE'],'wrong release')
    return m,data

if __name__=='__main__':
    m,_=verify()
    print('PASS OFFLINE',m['build_profile'],m['app_file_bytes'],m['app_file_sha256'],'NO FLASH AUTHORIZATION')
