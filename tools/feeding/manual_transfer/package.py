"""Package only audited files. Historical playback must be explicitly supplied."""
from pathlib import Path
import sys
from zipfile import ZipFile,ZIP_DEFLATED

base=Path(__file__).resolve().parent
tools=base.parents[1]
with ZipFile(sys.argv[1],'x',ZIP_DEFLATED) as z:
    for name in ['collect.py','field.py','start.bat']:
        data=(base/name).read_bytes()
        if name.endswith('.bat'):
            data=data.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
        z.writestr(name,data)
    z.write(tools/'demo01/data.py','data.py')
    z.write(tools/'demo01/requirements.txt','requirements.txt')
    z.write(tools.parent/'docs/feeding/manual-transfer.md','FIELD_GUIDE.md')
    if len(sys.argv)==3:
        z.write(sys.argv[2],'demo/offline.html')
