from pathlib import Path
import zipfile,hashlib,re,json,subprocess,tempfile,sys
assert __debug__
def sha(data):return hashlib.sha256(data).hexdigest()
t=Path('tools/act04')
app=Path('firmware/petfeeder/build/deploy-act04/petfeeder.bin').read_bytes()
with zipfile.ZipFile('dist/act03/SERVO-REVIEW-HOLD.zip') as z:
    board=z.read('board.py').decode()
    assert sha(z.read("app.bin"))=="97cdb4f64e5beee85cff083670e7aca2de87a4f0a4c5c8b78ec7627675303880"
board=re.sub(r'(?m)^(APP|ORIG|POINTS)=.*\n','',board)
board=board.replace('PROFILE=3',f'PROFILE=3\nAPP="{sha(app)}"')
board=board.replace('    require(False,"SERVO REVIEW-HOLD")\n','')
assert '2966800' in board and 'b8fcfd1752530f28fdcdf1c6645261e9c0eb1df012b1cad3ae5b6075c376df4a' in board
lines=Path("logs/act04/SIM-normal.log").read_bytes().splitlines()
example=b"\n".join(x for x in lines if x.startswith(b"@B ") and x.split()[1] in (b"status",b"challenge",b"enabled",b"result",b"stop"))+b"\n"
files={k:(t/k).read_bytes() for k in ("bench.py","README.md","test.py")}
files.update({"app.bin":app,"board.py":board.encode(),"example.log":example,"manifest.json":json.dumps(dict(
    profile=3,rev=400,app=sha(app),released=False,mode="SERVO_HOLD",previous="ACT03-B1",address=65536,
    permit="required per boot",rail="UNKNOWN",example="SIM")).encode()})
files["SHA256SUMS"]="".join(sha(v)+"  "+k+"\n" for k,v in files.items()).encode()
out=Path("dist/windows_flash/PetFeeder-ACT04-SERVO-HOLD.zip")
with zipfile.ZipFile(out,"w") as z:
    for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v,compress_type=zipfile.ZIP_DEFLATED)
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(out) as z:z.extractall(tmp)
    for args in (["bench.py","verify"],["test.py"],["bench.py","neutral"],["bench.py","jog","1480"],["bench.py","verify"]):
        if args[1:]==["verify"] and (Path(tmp)/"bad").exists():(Path(tmp)/"app.bin").write_bytes(b"damaged")
        fail=len(args)>1 and (args[1]!="verify" or (Path(tmp)/"bad").exists())
        r=subprocess.run([sys.executable,"-B",*args],cwd=tmp,capture_output=True,text=True,timeout=10)
        print(args,r.stdout,r.stderr[-400:])
        assert (r.returncode!=0)==fail
        if args[1:]==["jog","1480"]:(Path(tmp)/"bad").touch()
record=sha(out.read_bytes())+"  "+out.name+"\n"
Path(str(out)+".sha256").write_text(record)
print(record)
