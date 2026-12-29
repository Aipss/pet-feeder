"""Create a fresh R3 manual release, using only the sealed binaries and clients."""
from hashlib import sha256
import json
from pathlib import Path
import zipfile

import b1


def package():
    root=Path(__file__).resolve().parents[3]
    out=root/"dist/windows_flash"
    src=out/(b1.NAME+".zip")
    dst=out/(b1.RELEASE+".zip")
    build=root/"firmware/petfeeder/build"/("deploy-"+b1.NAME)
    if sha256(src.read_bytes()).hexdigest()!=b1.SEALED:
        raise ValueError("Sealed ZIP hash mismatch")
    files={}
    with zipfile.ZipFile(src) as z:
        m=json.loads(z.read("manifest.json"))
        if (m["sealed"] is not True or m["profile"]!="Deploy-SAFE-"+b1.NAME
                or m["elf_sha256"]!=b1.ELF or sha256((build/"petfeeder.elf").read_bytes()).hexdigest()!=b1.ELF):
            raise ValueError("Sealed profile or ELF mismatch")
        for item in m["images"]:
            file=item["file"]
            source={"bootloader.bin":"bootloader/bootloader.bin",
                    "partition-table.bin":"partition_table/partition-table.bin",
                    "petfeeder.bin":"petfeeder.bin"}[file]
            data=z.read(file)
            if data!=(build/source).read_bytes() or sha256(data).hexdigest()!=item["sha256"]:
                raise ValueError(file)
            files[file]=data
        for name,digest in b1.CLIENT.items():
            data=z.read(Path(name).name)
            if sha256(data).hexdigest()!=digest:
                raise ValueError(name)
            files[name]=data
    m.update(sealed=False,source_zip_sha256=b1.SEALED,release=b1.RELEASE,
             window_ms=500,attempts=1,port=b1.PORT)
    files["manifest.json"]=json.dumps(m,indent=2).encode()
    for name in ("flash.ps1","b1.py"):
        files[name]=Path(__file__).with_name(name).read_bytes()
    for name,path in (("README.md","h05b1-r3-500.md"),("measurements.csv","r3-500-measurements.csv"),
                      ("pad-map.pdf","r3-pad-map.pdf")):
        files[name]=(root/"docs"/path).read_bytes()
    files["SHA256SUMS"]="".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in sorted(files.items())).encode()
    with zipfile.ZipFile(dst,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,12,24,0,0,0))
            info.create_system=3
            info.external_attr=0o100644 << 16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)
    print(sha256(dst.read_bytes()).hexdigest(),dst)


if __name__=="__main__":
    package()
