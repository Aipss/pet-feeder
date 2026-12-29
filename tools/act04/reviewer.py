"""Offline reviewer, outside the Windows archive. Never output a private key."""
from pathlib import Path
import os, sys, json, hashlib
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec
root=Path(__file__).resolve().parents[2]
build=root/"firmware/petfeeder/build"
secret=build/"act04-review.key"
header=build/"act04/components/servo/public.hpp"

def init():
    if not secret.exists():
        if header.exists(): raise SystemExit("Missing original offline key")
        k=ec.generate_private_key(ec.SECP256R1())
        with os.fdopen(os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
            f.write(k.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.NoEncryption()))
    der=key().public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo)
    header.write_text("constexpr unsigned char public_der[]={"+",".join(map(str,der))+"};\n")

def key():
    return ser.load_pem_private_key(secret.read_bytes(),password=None)

if __name__=="__main__" and sys.argv[1:]==["init"]:init()

def issue(status,trace):
    # Explicit, offline decision only. No path from the Windows package to this key.
    import zipfile
    archive=root/"dist/windows_flash/PetFeeder-ACT04-SERVO-HOLD.zip"
    sys.path.insert(0,str(archive))
    import bench
    with zipfile.ZipFile(archive) as z:
        app=z.read("app.bin")
    elf=hashlib.sha256((build/"deploy-act04/petfeeder.elf").read_bytes()).digest()
    if app[176:208]!=elf or hashlib.sha256(app).hexdigest()!=bench.APP:raise ValueError("image mismatch")
    out=bench.report(status)
    d=out["last"]
    bench.ready(d)
    if out["events"]!=["status"] or d["release"] or d["reviews"] or d["anomalies"]:
        raise ValueError("fresh locked ACT04 status required")
    if not trace.is_file() or not trace.stat().st_size:raise ValueError("missing external evidence")
    h=hashlib.sha256(trace.read_bytes()).digest()
    print("Check original U4.2 trace, startup, peak + uncertainty, decay, load margin and U3. No approval on uncertainty.")
    if input(f'Explicit electrical approval for boot {d["boot"]} and record {h.hex()}: ')!=f'APPROVE {d["boot"]} U4 SAFE':
        raise SystemExit("HOLD")
    message=b"ACT04"+d["boot"].to_bytes(4,"little")+elf+h
    signer=key()
    pub=signer.public_key().public_bytes(ser.Encoding.DER,ser.PublicFormat.SubjectPublicKeyInfo)
    if pub not in app:raise ValueError("wrong reviewer key")
    sig=signer.sign(message,ec.ECDSA(hashes.SHA256()))
    signer.public_key().verify(sig,message,ec.ECDSA(hashes.SHA256()))
    with (status.parent/"permit.json").open("x") as f:
        json.dump(dict(app=bench.APP,boot=d["boot"],permit=(h+sig).hex()),f)

if __name__=="__main__" and len(sys.argv)==4 and sys.argv[1]=="issue":
    issue(Path(sys.argv[2]),Path(sys.argv[3]))
