"""Generate a self-contained read-only lab report from offline controller traces."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).parent/'client'))
from simulation import simulate,SCENARIOS
from bench import save_csv

out=Path("logs/actuator01")
traces={s:simulate(s) for s in SCENARIOS}
save=lambda f,rows: (out/f).write_text(csvtext(rows),encoding="utf-8-sig")
def csvtext(rows):
    from csv import DictWriter
    from io import StringIO
    f=StringIO()
    w=DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()
save("SIM-normal.csv",traces["normal"])
save("SIM-results.csv",[dict(case=k,**v[-1]) for k,v in traces.items()])
save("SIM-stages.csv",[r for i,r in enumerate(traces["normal"]) if not i or r["state"]!=traces["normal"][i-1]["state"]])
template=Path(__file__).with_name("report.html").read_text()
(out/"SIM-report.html").write_text(template.replace("__TRACES__",json.dumps(traces,separators=(',',':'))))
