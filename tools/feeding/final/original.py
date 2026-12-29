"""Original ACT01 reference. Not the controlled C++ comparison."""
from pathlib import Path
import csv,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'actuator01/client'))
from simulation import simulate
for target in (18,20,22):
    rows=simulate(target=target)
    with open(f'data/simulation/act01-{target}.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('ACT01 SIMULATION',rows[-1])
