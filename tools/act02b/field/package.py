from pathlib import Path
import zipfile,hashlib
b=Path('firmware/petfeeder/build')
l=Path('logs/act02b-field')
z=Path('dist/act02b/PAD-R1-REVIEW-HOLD.zip')
digest=lambda v:hashlib.sha256(v).hexdigest()
files={'README.md':Path('docs/act02b-result.md').read_bytes(),
       'locked.bin':(b/'deploy-act02b-r1/petfeeder.bin').read_bytes()}
assert (l/'audit.log').read_text().startswith('1 '+digest((b/'deploy-act02b-r1/petfeeder.elf').read_bytes()))
assert 'PASS 1 EN W1TS dispatch False wave True' in (l/'audit.log').read_text()
assert (l/'test.log').read_text().count('PASS ')==15
for f in ('usb_r2.cpp','capture.cpp','variant.hpp'):
    files[f]=(b/'act02b-r1/components/servo'/f).read_bytes()
for f in ('test.log','audit.log','review.txt'):
    files[f]=(l/f).read_bytes()
files['SHA256SUMS']=''.join(digest(v)+'  '+k+'\n' for k,v in files.items()).encode()
with zipfile.ZipFile(z,'w') as a:
    for k,v in files.items():a.writestr(zipfile.ZipInfo(k),v,compress_type=zipfile.ZIP_DEFLATED)
with zipfile.ZipFile(z) as a:assert all(a.read(k)==v for k,v in files.items())
h=digest(z.read_bytes())
Path(str(z)+'.sha256').write_text(h+'  '+z.name+'\n')
print(h)
