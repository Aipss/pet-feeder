"""Re-use the audited board identity and receiver without including a flash command."""
from pathlib import Path
import hashlib,subprocess,sys,shutil
src=Path(__file__).resolve().parent
base=src.parent/"windows"
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
def pinned(name,h):
    data=(base/name).read_bytes()
    assert hashlib.sha256(data).hexdigest()==h
    return data.decode()
old=pinned("deploy.py","b7cf04b070c9df682889dc23ba7bdda68a02558c6155803a265e803bd704757a")
board="from hashlib import sha256\nimport re,subprocess\nfrom diagnostic import require\n"
board+="\n".join(s for s in old.splitlines() if s.startswith(("PORT=","APP=","BOARD=")))+"\n\n"
board+=old[old.index("def serial_matches"):old.index("def plan(")]
(out/"board.py").write_text(board)
dst=out/"diagnostic.py"
dst.write_text(pinned("diagnostic.py","83a95575ee7f41edfc3be4c4756e63802feca038976ccbf284894d34864a460f"))
subprocess.run(["patch","--batch","--fuzz=0",str(dst),str(src/"diagnostic.patch")],check=True)
for name in ("test_offline.py","client.py","README.md"):
    if (src/name).exists(): shutil.copyfile(src/name,out/name)
