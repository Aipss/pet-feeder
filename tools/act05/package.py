"""Build against the immutable ACT04 payload. Run from the project containing dist/."""
from pathlib import Path
import hashlib, subprocess, tempfile, zipfile, json, sys
here=Path(__file__).resolve().parent
dist=Path("dist/windows_flash")
base=dist/"PetFeeder-ACT04-SERVO-HOLD.zip"
out=dist/"PetFeeder-ACT05-FIRST-MOTION.zip"
def sha(data):return hashlib.sha256(data).hexdigest()
if sha(base.read_bytes())!="5d7171422b4aa0060212c976efd08a91f48654d8b54865e62d382b0e24fe831d":
    raise ValueError("ACT04 baseline mismatch")
with zipfile.ZipFile(base) as z:
    files={k:z.read(k) for k in z.namelist() if k!="SHA256SUMS"}
with tempfile.TemporaryDirectory() as tmp:
    client=Path(tmp)/"bench.py"
    client.write_bytes(files["bench.py"])
    subprocess.run(["git","apply","--no-index",str(here/"client.patch")],cwd=tmp,check=True)
    files["bench.py"]=client.read_bytes()
    files["README.md"]=(here/"README.md").read_bytes()
    m=json.loads(files["manifest.json"])
    m.update(client="ACT05",supply="EXT5_SWITCHED",released=False)
    files["manifest.json"]=json.dumps(m).encode()
    files["SHA256SUMS"]="".join(sha(v)+"  "+k+"\n" for k,v in files.items()).encode()
    package=Path(tmp)/out.name
    with zipfile.ZipFile(package,"w") as z:
        for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v,compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(package) as z:z.extractall(tmp)
    for args in (["bench.py","verify"],["test.py"],[str(here/"check.py")]):
        subprocess.run([sys.executable,"-B",*args],cwd=tmp,timeout=20,check=True)
    out.write_bytes(package.read_bytes())
record=sha(out.read_bytes())+"  "+out.name+"\n"
Path(str(out)+".sha256").write_text(record)
print(record)
