"""Package only the Windows diagnostic collector. No flash assets or board backups."""
from pathlib import Path
from hashlib import sha256
import json,subprocess,sys,zipfile,shutil,tempfile
src=Path(__file__).resolve().parent
out=Path("dist/windows_flash/PetFeeder-ACT02A-GPIO-CLIENT2.zip")
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    subprocess.run([sys.executable,"-B",src/"prepare.py",root],check=True)
    sys.path.insert(0,tmp)
    import client
    from diagnostic import replay,pristine
    shutil.copyfile("logs/act02a-review/SIM-normal.log",root/"example-sim.log")
    (root/"manifest.json").write_text(json.dumps(client.MANIFEST,indent=2))
    for log in sorted(Path("logs/ACT02A").glob("*/rx.log")):
        d=replay(log)
        assert pristine(d) and d["id"]==0 and not d.get("stable_preflight")
        print("PASS offline status only",log,d["tx_fail"],d["log_drop"])
    sums="".join(sha256((root/name).read_bytes()).hexdigest()+"  "+name+"\n" for name in sorted(client.FILES))
    (root/"SHA256SUMS").write_bytes(sums.encode())
    client.verify()
    with zipfile.ZipFile(root/out.name,"w") as z:
        for name in sorted(client.FILES|{"SHA256SUMS"}):
            z.writestr(zipfile.ZipInfo(name),(root/name).read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
    check=root/"verify"
    with zipfile.ZipFile(root/out.name) as z:
        assert z.testzip() is None
        z.extractall(check)
    for cmd in (["client.py"],["test_offline.py"],["client.py","parse","example-sim.log"]):
        subprocess.run([sys.executable,"-B",*cmd],cwd=check,timeout=15,check=True)
    (check/"manifest.json").write_text("{}")
    assert subprocess.run([sys.executable,"-B","client.py","verify"],cwd=check,timeout=5).returncode!=0
    print("PASS tamper rejected")
    shutil.copyfile(root/out.name,out)
    digest=sha256(out.read_bytes()).hexdigest()
    Path(str(out)+".sha256").write_text(digest+"  "+out.name+"\n")
    print(digest,out)
