from pathlib import Path
from hashlib import sha256
import json,zipfile,sys,subprocess,tempfile,shutil
t=Path("tools/act03")
b=Path("firmware/petfeeder/build/deploy-act03")
old=Path("tools/actuator02/windows/deploy.py").read_text()
assert sha256(old.encode()).hexdigest()=="b7cf04b070c9df682889dc23ba7bdda68a02558c6155803a265e803bd704757a"
for p,name in enumerate(["PetFeeder-ACT03-B1","SERVO-REVIEW-HOLD"],2):
    out=Path("dist/windows_flash" if p==2 else "dist/act03")/(name+".zip")
    app=(b/str(p)/"petfeeder.bin").read_bytes()
    digest=sha256(app).hexdigest()
    board='from pathlib import Path\nfrom hashlib import sha256\nimport re,sys,subprocess,time\ndef require(ok,why):\n    if not ok:raise ValueError(why)\n'
    board+=old[old.index("ROOT="):old.index("BOOT=")].replace("PREVIOUS=","ORIG=")
    board+=f'PROFILE={p}\nPREVIOUS="b13df77e790c99b529c2265e88d86a1440ecf00ac1f9be90c4ee2b28b12ee092"\nAPP="{digest}"\n'
    board+=old[old.index("def digest"):old.index("def verify")]
    board+=old[old.index("def serial_matches"):old.index("def plan")]
    if p==3:
        board=board.replace('b13df77e790c99b529c2265e88d86a1440ecf00ac1f9be90c4ee2b28b12ee092',sha256((b/"2/petfeeder.bin").read_bytes()).hexdigest())
    if p==2:
        board+=old[old.index("def plan"):old.index("def output_dir")].replace("2989520","2981920").replace("gpio-diag.bin","app.bin")
    else:
        board+=old[old.index("def plan"):old.index("def output_dir")].replace("2989520",str((b/"2/petfeeder.bin").stat().st_size)).replace("gpio-diag.bin","app.bin").replace('    for i,(cmd,expected_sha)', '    require(False,"SERVO REVIEW-HOLD")\n    for i,(cmd,expected_sha)')
    sim=Path(f"logs/act03/SIM-{p}-normal.log").read_bytes().split(b"\n@B denied")[0]
    files={k:(t/k).read_bytes() for k in ["README.md","bench.py","test.py"]}
    if p==3:files["observe.py"]=(t/"observe.py").read_bytes()
    files.update({"board.py":board.encode(),"manifest.json":json.dumps(dict(profile=p,app=digest,released=p==2,
        name=name,address=65536,servo=p==3,rail="UNKNOWN",previous="ACT02C" if p==2 else "ACT03-B1",mode="POWER_ONLY" if p==2 else "SERVO_HOLD",single=True)).encode(),
        "app.bin":app,"trial.csv":b"pulse_us,command_duration_ms,actual_duration_ms,measured_pwm_us,measured_period_us,observed_direction,observed_motion,observed_stop,rail_before,rail_during,rail_after,fault,notes\r\n",
        "example.log":sim})
    if p==3:
        files["bench.py"]=files["bench.py"].replace(b"test.py example.log",b"test.py example.log observe.py")
    if p==2:
        files["trial.csv"]=b"default_v,during_display_v,second_display_v,after_1s_v,after_5s_v,led3,manual_cut,notes\r\n"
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
        if p==2:
            run("-c","from board import *; assert all(plan(v,ROOT)[1][0][-2]=='2981920' and plan(v,ROOT)[2][0][-2]=='0x10000' for v in [4,5])")
        else:run("bench.py","neutral" if p==3 else "power",good=False)
        if p==3:
            run("-c","import observe,bench; x=iter(['','NONE','NO','POWERED','','','','SIM']);row=observe.observe(bench.report(bench.ROOT/'example.log'),lambda _:next(x)); assert observe.infer([row])['observed_only']=={1500:'NEUTRAL_CANDIDATE'}")
        (Path(tmp)/"app.bin").write_bytes(b"corrupt")
        run("bench.py","verify",good=False)
        shutil.copyfile(z,out)
    h=sha256(out.read_bytes()).hexdigest()
    Path(str(out)+".sha256").write_text(h+"  "+out.name+"\n")
    print(h,out)
