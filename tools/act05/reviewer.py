"""Manual PCB B reviewer. The matching ACT04 private key stays on the workstation."""
import hashlib, json, sys, zipfile
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec
import pcb

def request_data(request,app):
    with zipfile.ZipFile(request) as z:
        if z.namelist()!=["request.json"] or z.getinfo("request.json").file_size>8192:
            raise ValueError("invalid request")
        data=json.loads(z.read("request.json"))
    if (data["client"]!=pcb.CLIENT or data["supply"]!=pcb.POWER or data["app"]!=app or
        data["issues"]!=["MISSING_PERMIT","ELECTRICAL_REVIEW_REQUIRED"]):
        raise ValueError("fresh PCB B preflight required")
    d=data["status"]
    if (set(d)!=set(pcb.FIELDS) or d["rev"]!=400 or d["profile"]!=3 or
        d["reset"] not in (1,11) or d["cfg"]!=1 or d["rail"]!="UNKNOWN" or
        not 0<d["boot"]<2**32 or len(d["total"])!=5 or any(d["total"][1:]) or
        any(d[k] for k in "phase en out pad used fault hard release reviews anomalies routed complete".split())):
        raise ValueError("not a fresh locked preflight")
    return d["boot"]

def issue(request,record,source):
    archive=Path("dist/windows_flash/PetFeeder-ACT05-R1-PCB-B.zip")
    with zipfile.ZipFile(archive) as z:
        app=z.read("app.bin")
        manifest=json.loads(z.read("manifest.json"))
    build=source/"firmware/petfeeder/build"
    elf=hashlib.sha256((build/"deploy-act04/petfeeder.elf").read_bytes()).digest()
    if app[176:208]!=elf or hashlib.sha256(app).hexdigest()!=manifest["app"]:
        raise ValueError("image mismatch")
    boot=request_data(request,manifest["app"])
    data=record.read_bytes()
    if not data or data==request.read_bytes():raise ValueError("missing review record")
    digest=hashlib.sha256(request.read_bytes()+hashlib.sha256(data).digest()).digest()
    evidence=pcb.evidence(digest)
    print("核实现场原件、原板接线、U3 状态、启动供电和紧急切断依据。表显不能证明峰值。")
    print("7.99 V 未排除。未知保持 UNKNOWN。没有充分电气依据或未获明确批准时不得签发。")
    phrase=f"APPROVE PCB-B {boot}"
    if input(f"仅在已完成审核并获批准时输入 {phrase} > ")!=phrase:raise SystemExit("HOLD")
    signer=ser.load_pem_private_key((build/"act04-review.key").read_bytes(),password=None)
    pub=signer.public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo)
    if pub not in app:raise ValueError("wrong reviewer key")
    message=b"ACT04"+boot.to_bytes(4,"little")+elf+evidence
    sig=signer.sign(message,ec.ECDSA(hashes.SHA256()))
    ticket=dict(app=manifest["app"],boot=boot,supply=pcb.POWER,record=digest.hex(),permit=(evidence+sig).hex())
    if pcb.validate(ticket,manifest)!="VALID":raise ValueError("signature mismatch")
    with (request.parent/"permit.json").open("x") as f:json.dump(ticket,f)

if __name__=="__main__":
    if len(sys.argv)!=4:raise SystemExit("reviewer.py REVIEW_REQUEST_ZIP REVIEW_RECORD ORIGINAL_PROJECT")
    issue(*(Path(arg) for arg in sys.argv[1:]))
