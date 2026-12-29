"""Deterministic, explicit allowlists. No private headers, flash scripts or device access."""
from pathlib import Path
from hashlib import sha256
import sys,tempfile,zipfile,json

src=Path('tools/actuator01')
logs=Path('logs/actuator01')
dist=Path('dist/actuator01')
dist.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(src/'client'))
from bench import templates,save_csv


def archive(name,files):
    path=dist/(name+'.zip')
    sums=[]
    with zipfile.ZipFile(path,'w') as z:
        for key in sorted(files):
            val=files[key]
            b=val.read_bytes() if isinstance(val,Path) else val
            sums.append(sha256(b).hexdigest()+'  '+key+'\n')
            z.writestr(zipfile.ZipInfo(key),b,compress_type=zipfile.ZIP_DEFLATED)
        z.writestr(zipfile.ZipInfo('SHA256SUMS'),''.join(sums).encode())
    digest=sha256(path.read_bytes()).hexdigest()
    (dist/(path.name+'.sha256')).write_text(digest+'  '+path.name+'\n',encoding='ascii')
    print(digest,path)


common={'README.md':Path('docs/actuator01.md'),'pad-map.pdf':Path('docs/r3-pad-map.pdf')}
for name in ('python.log','audit.txt','host.log','regression.log','report-test.log'):
    common['tests/'+name]=logs/name
offline=dict(common)
for name in ('bench.py','protocol.py','feeding.py','flap_gate.py','simulation.py','test_act.py'):
    offline[name]=src/'client'/name
for name in ('SIM-normal.csv','SIM-stages.csv','SIM-results.csv','SIM-report.html'):
    offline[name]=logs/name
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    templates(root)
    points=['U4.2','C40.1','R3.2','R4.1','Q5.3','CN2.2 (optional)']
    save_csv(root/'isolation.csv',[dict(point=p,reference='U4.1') for p in points],
             'point reference B_removed servo_removed USB A elapsed meter resolution accuracy first_V settled_V trend notes'.split())
    for f in root.iterdir():
        offline['templates/'+f.name]=f
    archive('PetFeeder-ACT01',offline)

review=dict(common)
for f in src.rglob('*'):
    if f.is_file() and f.suffix in ('.cpp','.hpp','.patch','.sh','.py','.js','.html','.inc'):
        review[f.as_posix()]=f
for name in ('gpio-final.log','pwm-final.log','GPIO-DIAG.asm','PWM-HOLD.asm'):
    review['tests/'+name]=logs/name
for profile in ('GPIO-DIAG','PWM-HOLD'):
    base=Path('firmware/petfeeder/build')
    d=base/('deploy-ACT01-'+profile)
    for f in ('petfeeder.elf','petfeeder.bin','bootloader/bootloader.bin','partition_table/partition-table.bin'):
        data=(d/f).read_bytes()
        assert sha256(data).hexdigest() in (logs/'audit.txt').read_text()
        review['SEALED/'+profile+'/'+f]=data
    for name in ('servo/usb_r2.cpp','servo/power_control.hpp','servo/usb_protocol.hpp','servo/bench_control.hpp',
                 'servo/profile.hpp','servo/gpio_diag.hpp','hx711/weighing_task.cpp'):
        review['generated/'+profile+'/'+name]=base/('act01-'+profile)/'components'/name
review['HOLD.json']=json.dumps(dict(released=False,device_access=False,flash=False,
    baseline='Final_1 / IDF v5.5.4 / existing PetFeeder checkout',B1='HOLD',B2='BLOCKED')).encode()
archive('ACT01-REVIEW-HOLD',review)
