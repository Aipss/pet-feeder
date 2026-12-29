from pathlib import Path
from hashlib import sha256
import json,zipfile,sys,subprocess,tempfile,shutil
t=Path("tools/act02b")
b=Path("firmware/petfeeder/build/deploy-act02b")
old=Path("tools/actuator02/windows/deploy.py").read_text()
assert sha256(old.encode()).hexdigest()=="b7cf04b070c9df682889dc23ba7bdda68a02558c6155803a265e803bd704757a"
for p,name in enumerate(["PetFeeder-ACT02B","B1-REVIEW-HOLD","SERVO-REVIEW-HOLD"],1):
    out=Path("dist/windows_flash" if p==1 else "dist/act02b")/(name+".zip")
    app=(b/str(p)/"petfeeder.bin").read_bytes()
    digest=sha256(app).hexdigest()
    board='from pathlib import Path\nfrom hashlib import sha256\nimport re,sys,subprocess,time\ndef require(ok,why):\n    if not ok:raise ValueError(why)\n'
    board+=old[old.index("ROOT="):old.index("BOOT=")].replace("PREVIOUS=","ORIG=")
    board+=f'PROFILE={p}\nPREVIOUS=APP\nAPP="{digest}"\n'
    board+=old[old.index("def digest"):old.index("def verify")]
    board+=old[old.index("def serial_matches"):old.index("def plan")]
    if p==1:
        board+=old[old.index("def plan"):old.index("def output_dir")].replace("2989520","2980736").replace("gpio-diag.bin","app.bin")
    else:board+='def deploy(*args): raise PermissionError("HOLD")\n'
    sim=Path(f"logs/act02b/SIM-{p}-normal.log").read_bytes().split(b"\n@B denied")[0]
    files={k:(t/k).read_bytes() for k in ["README.md","bench.py","test.py"]}
    files.update({"board.py":board.encode(),"manifest.json":json.dumps(dict(profile=p,app=digest,released=p==1,
        name=name,address=65536,servo=False,rail="UNKNOWN",previous="ACT02A",single=True)).encode(),
        "app.bin":app,"trial.csv":b"date,profile,boot,reset,session,voltage,command_us,first_us,last_us,period_us,observed_direction,rotation,stop,led3,fault,notes\r\n",
        "example.log":sim})
    files["SHA256SUMS"]="".join(sha256(v).hexdigest()+"  "+k+"\n" for k,v in files.items()).encode()
    with tempfile.TemporaryDirectory() as tmp:
        z=Path(tmp)/out.name
        with zipfile.ZipFile(z,"w") as a:
            for k,v in files.items():a.writestr(zipfile.ZipInfo(k),v,compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(z) as a:a.extractall(tmp)
        def run(*a,good=True):
            r=subprocess.run([sys.executable,"-B",*a],cwd=tmp,timeout=10)
            assert (r.returncode==0)==good
        run("bench.py")
        run("test.py")
        if p==1:
            run("-c","from board import *; assert all(plan(v,ROOT)[1][0][-2]=='2980736' and plan(v,ROOT)[2][0][-2]=='0x10000' for v in [4,5])")
        else:run("bench.py","neutral",good=False)
        (Path(tmp)/"app.bin").write_bytes(b"corrupt")
        run("bench.py","verify",good=False)
        shutil.copyfile(z,out)
    h=sha256(out.read_bytes()).hexdigest()
    Path(str(out)+".sha256").write_text(h+"  "+out.name+"\n")
    print(h,out)
