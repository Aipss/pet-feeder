"""Read-only verification of ACT03 images. Never opens a port."""
import hashlib,zipfile,json
from pathlib import Path
sha=lambda data:hashlib.sha256(data).hexdigest()
b=Path("firmware/petfeeder/build")
for profile,p,base in [(2,'windows_flash/PetFeeder-ACT03-B1','act02c/1'),(3,'act03/SERVO-REVIEW-HOLD','act03/2')]:
    z=Path('dist',p+'.zip')
    assert sha(z.read_bytes())==Path(str(z)+'.sha256').read_text().split()[0]
    with zipfile.ZipFile(z) as a:
        assert a.testzip() is None
        assert all(sha(a.read(n))==h for h,n in (line.split() for line in a.read("SHA256SUMS").decode().splitlines()))
        assert a.read("app.bin")== (b/'deploy-act03'/str(profile)/'petfeeder.bin').read_bytes()
        d=json.loads(a.read('manifest.json'))
        assert d['profile']==profile and d['released']==(profile==2)
        old=(b/('deploy-'+base)/'petfeeder.bin').read_bytes()
        assert sha(old) in a.read("board.py").decode() and str(len(old)) in a.read("board.py").decode()
        print('PASS',p,'previous',sha(old),'image',sha(a.read('app.bin')))
