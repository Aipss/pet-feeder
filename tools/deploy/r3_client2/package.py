"""Create a new client-only archive. No serial, flash, or firmware build steps."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import difflib
import json
import b1

root = Path(__file__).resolve().parents[3]
out = root/"dist/windows_flash"
previous = out/(b1.NAME+"-500MS-ONCE.zip")
dest = out/(b1.RELEASE+".zip")
build = root/"firmware/petfeeder/build"/("deploy-"+b1.NAME)
docs = root/"docs"
logs = root/"logs"


def verify(data, expected):
    if sha256(data).hexdigest()!=expected:
        raise ValueError("Input hash mismatch")
    return data


verify(previous.read_bytes(),b1.PREVIOUS)
verify((build/"petfeeder.elf").read_bytes(),b1.ELF)
sealed = out/(b1.NAME+".zip")
verify(sealed.read_bytes(),b1.SEALED)
files = {}
with ZipFile(previous) as old, ZipFile(sealed) as original:
    for _,name,size,digest in b1.IMAGES:
        path = {"bootloader.bin":"bootloader","partition-table.bin":"partition_table"}.get(name,"")
        data = verify((build/path/name).read_bytes(),digest)
        if len(data)!=size or old.read(name)!=data or original.read(name)!=data:
            raise ValueError(name)
    for name,digest in b1.CLIENT.items():
        files[name] = verify(old.read(name),digest)
    files["b1.py"] = b1.ROOT.joinpath("b1.py").read_bytes()
    files["changes.diff"] = "".join(difflib.unified_diff(
        old.read("b1.py").decode().splitlines(True), files["b1.py"].decode().splitlines(True),
        "ONCE/b1.py","CLIENT2/b1.py")).encode()
    manifest = json.loads(old.read("manifest.json"))
    manifest["reference_images"] = manifest.pop("images")
    manifest.pop("sealed")
    manifest.update(client_only=True,release=b1.RELEASE,previous_zip_sha256=b1.PREVIOUS)
    files["manifest.json"] = json.dumps(manifest,indent=2).encode()
files["README.md"] = (docs/"client2-windows.md").read_bytes()
files["review.md"] = (docs/"client2-review.md").read_bytes()
files["tests.txt"] = (logs/"client2-tests.log").read_bytes()+(logs/"client2-regression.log").read_bytes()
files["pad-map.pdf"] = (docs/"r3-pad-map.pdf").read_bytes()
files["measurements.csv"] = (docs/"client2-measurements.csv").read_bytes()
files["SHA256SUMS"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in sorted(files.items())).encode()
with ZipFile(dest,"x") as z:
    for k,v in sorted(files.items()):
        z.writestr(ZipInfo(k,(2026,12,25,0,0,0)),v,compress_type=ZIP_DEFLATED)
print(sha256(dest.read_bytes()).hexdigest(),dest)
