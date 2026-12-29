from pathlib import Path
import re,math,zipfile,hashlib
src=Path("tools/deploy/r3_board.py").read_text()
exec(src[:src.index("import matplotlib")]+src[src.index("source = Path"):src.index("focus=")])
for key,c in components.items():
    ref=attrs[key].get("Designator")
    if ref in "U8 U3 U7 U4 U15 R31 R27 R28 R29 C2 C33 C43 C45 D5 L4 Q4 Q5 H8 R21 R22".split() or any(x[1] in {"5V_SERVO","BAT_B_ADC","$1N120","ENA_B"} for x in nets[key].values()):
        name=json.loads(c["attrs"]["DeviceName"])["name"]
        print(ref,name,names.get(name,""),list(nets[key].values()))
for i in (8851,8852,8853,8857):
    print(i,records[i-1][:230])
C=.0006902
energy=C*(7.99**2-5.12**2)/2
print('target',1.221*(1+10/3.24),'RC s',C/(.001+1/13240),'extra J',energy,'equivalent A',math.sqrt(2*energy/15e-6))
for z,k in [('dist/act03/SERVO-REVIEW-HOLD.zip',3),('dist/windows_flash/PetFeeder-ACT03-B1.zip',2)]:
    with zipfile.ZipFile(z) as a:
        for row in a.read("SHA256SUMS").decode().splitlines():
            h,n=row.split("  ")
            assert hashlib.sha256(a.read(n)).hexdigest()==h
        assert a.read("app.bin")==Path(f"firmware/petfeeder/build/deploy-act03/{k}/petfeeder.bin").read_bytes()
        print(z,'verified')
for f in Path('logs').rglob('rx.log'):
    if 'act04' in f.parts:continue
    data=f.read_bytes()
    values=set(re.findall(rb'reset=\d+',data))
    errors=re.findall(rb'Guru Meditation Error|Backtrace: 0x|Core dump written|panic.ed|assert failed:|stack canary watchpoint',data,re.I)
    if values or errors:print(f,values,errors[:5])
