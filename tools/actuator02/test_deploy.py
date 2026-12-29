"""Offline rehearsal of the packaged Windows command planner with archived images."""
import sys,tempfile,zipfile,shutil,re
from pathlib import Path
from unittest.mock import patch

src=Path("firmware/petfeeder/build/deploy-H05-B1-PWR-R3")
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    with zipfile.ZipFile("dist/windows_flash/PetFeeder-ACT02-GPIO-DIAG.zip") as z:
        z.extractall(root)
    sys.path.insert(0,tmp)
    import deploy
    deploy.verify()
    m=re.search(r'串口身份 ([0-9A-F:]{17})',Path('docs/session_log.md').read_text())
    assert deploy.serial_matches(m[1])
    print("PASS historical USB serial digest")
    for major in (4,5):
        for corrupt in ("none","partition.bin","previous.bin"):
            with tempfile.TemporaryDirectory(dir=tmp) as folder:
                events=[]
                def identity(h):
                    assert h==deploy.BOARD
                    events.append("check")
                def fake(cmd,**kwargs):
                    assert kwargs["check"] and kwargs["timeout"]==180
                    if cmd[-3] in ("write_flash","write-flash"):
                        assert cmd[-2]=="0x10000" and deploy.digest(Path(cmd[-1]))==deploy.APP
                        events.append("would_write")
                        return
                    assert cmd[-4] in ("read_flash","read-flash")
                    dest=Path(cmd[-1])
                    events.append(dest.name)
                    source={"0x9000":"partition_table/partition-table.bin","0x10000":"petfeeder.bin"}[cmd[-3]]
                    assert int(cmd[-2],0)==(src/source).stat().st_size
                    if dest.name==corrupt:
                        dest.write_bytes(b"bad")
                    else:
                        shutil.copyfile(src/source,dest)
                with patch.object(deploy.time,"sleep"):
                    try:
                        deploy.deploy(major,Path(folder),deploy.BOARD,identity,fake)
                    except ValueError as e:
                        assert corrupt!="none" and "unexpected partition" in str(e)
                expected=["check","partition.bin","check","previous.bin","check","would_write"]
                assert events==expected[:{"none":6,"partition.bin":2,"previous.bin":4}[corrupt]]
                print("PASS mocked esptool",major,"corrupt",corrupt,events)
