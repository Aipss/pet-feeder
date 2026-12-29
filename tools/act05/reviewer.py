"""Offline, manual EXT5 review. Run from the original project with the matching ACT04 key."""
import hashlib, json, sys, zipfile
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec

def issue(status,record):
    package=Path("dist/windows_flash/PetFeeder-ACT05-FIRST-MOTION.zip")
    sys.path.insert(0,str(package.resolve()))
    import bench
    with zipfile.ZipFile(package) as z:
        app=z.read("app.bin")
    build=Path("firmware/petfeeder/build")
    elf=hashlib.sha256((build/"deploy-act04/petfeeder.elf").read_bytes()).digest()
    if app[176:208]!=elf or hashlib.sha256(app).hexdigest()!=bench.APP:
        raise ValueError("image mismatch")
    out=bench.report(status)
    d=out["last"]
    bench.ready(d)
    if out["events"]!=["status"] or d["release"] or d["reviews"] or d["anomalies"]:
        raise ValueError("fresh locked ACT04 status required")
    data=record.read_bytes()
    if not data or data==status.read_bytes():raise ValueError("missing external supply evidence")
    digest=hashlib.sha256(data).digest()
    evidence=hashlib.sha256(b"ACT05 EXT5_SWITCHED\0"+digest).digest()
    print("Inspect external supply specifications and actual installation record.",record)
    print("Require isolation, current and voltage guarantees, switched cutoff, level shifting, common ground and emergency disconnect.")
    boot=d["boot"]
    phrase=f"APPROVE EXT5 {boot}"
    if input(f"Only with explicit approval and complete evidence, type {phrase} > ")!=phrase:
        raise SystemExit("HOLD")
    signer=ser.load_pem_private_key((build/"act04-review.key").read_bytes(),password=None)
    pub=signer.public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo)
    if pub not in app:raise ValueError("wrong reviewer key")
    message=b"ACT04"+boot.to_bytes(4,"little")+elf+evidence
    sig=signer.sign(message,ec.ECDSA(hashes.SHA256()))
    signer.public_key().verify(sig,message,ec.ECDSA(hashes.SHA256()))
    with (status.parent/"permit.json").open("x") as f:
        json.dump(dict(app=bench.APP,boot=boot,supply="EXT5_SWITCHED",
                       record=digest.hex(),permit=(evidence+sig).hex()),f)

if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit("reviewer.py STATUS_RX_LOG EXTERNAL_EVIDENCE")
    issue(Path(sys.argv[1]),Path(sys.argv[2]))
