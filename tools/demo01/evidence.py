from package import pack,root,dist,here,sha
import zipfile,tempfile,shutil
from pathlib import Path
from report import report,csvtext
out=dist/'demo/evidence'
out.mkdir(parents=True,exist_ok=True)
rows=[]
with tempfile.TemporaryDirectory() as t:
    zipfile.ZipFile(dist/'windows_demo/PetFeeder-DEMO-01.zip').extractall(t)
    for p in sorted((Path(t)/'replay').glob('*.log')):
        for r in report(p,out,'replay'):
            r['original_sha256']=sha(root/'logs'/p.name)
            rows.append(r)
(out/'summary.csv').write_text(csvtext(rows,list(rows[0])),encoding='utf-8-sig')
from report import chart
chart(next(out.glob("*225210*-samples.csv")),out/"H04-F-load.svg")
for name in ['demo01-tests.txt','demo01-package.txt']:
    shutil.copy(root/'logs'/name,out)
shutil.copy(root/'docs/demo01.md',out/'README.md')
pack(out,dist/'demo/PetFeeder-DEMO-01-evidence.zip')
