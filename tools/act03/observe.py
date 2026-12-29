"""Offline only. One manually observed servo trial per rx.log. Never infer motion from PWM."""
import csv,json,sys,math
from pathlib import Path
from statistics import mean
def observe(report,ask=input):
    d=report["last"]
    if d["profile"]!=3 or "result" not in report["events"]:
        raise ValueError("No complete SERVO capture. Keep raw failure evidence.")
    def choice(k,opts):
        x=ask(k+" "+"/".join(opts)+"> ").strip().upper()
        if x not in opts:raise ValueError(k)
        return x
    def number(k):
        x=ask(k+" (blank if unknown)> ").strip()
        if not x:return None
        x=float(x)
        if not math.isfinite(x) or x<0:raise ValueError(k)
        return x
    return dict(pulse_us=d["us"],command_duration_ms=d["ms"],actual_duration_ms=number("actual_duration_ms"),
        measured_pwm_us=mean(report["width_us"]) if report["width_us"] else None,measured_period_us=mean(report["period_us"]) if report["period_us"] else None,
        observed_direction=choice("direction",["CW","CCW","NONE","UNKNOWN"]),
        observed_motion=choice("motion",["YES","NO","UNKNOWN"]),
        observed_stop=choice("stop",["POWERED","POWER_OFF","NO","UNKNOWN"]),
        rail_before=number("rail_before"),rail_during=number("rail_during"),rail_after=number("rail_after"),
        fault=int(bool(d["fault"] or not report["exchange"] or not report["digital_samples_ok"])),rail_command_ms=(d["end"]-d["start"])/1000,notes=ask("notes> "),software_us=report["software_us"],boot=d["boot"],sid=d["sid"])
def infer(rows):
    seen={}
    for row in rows:
        if row["fault"] or (row["boot"],row["sid"]) in seen:raise ValueError("fault or duplicate session")
        seen[row["boot"],row["sid"]]=row
    directions={}
    for r in rows:
        if r["observed_motion"]=="YES" and r["observed_direction"] in ("CW","CCW"):key=r["observed_direction"]
        elif r["observed_motion"]=="NO" and r["observed_direction"]=="NONE" and r["observed_stop"]=="POWERED":key="NEUTRAL_CANDIDATE"
        else:continue
        old=directions.setdefault(r["pulse_us"],key)
        if old!=key:raise ValueError("conflicting observations")
    return dict(observed_only=directions,calibration_valid=False)
if __name__=="__main__":
    import bench
    bench.verify()
    path=Path(sys.argv[1])
    row=observe(bench.report(path))
    flag=path.with_name("removal.json")
    if not flag.exists() or json.loads(flag.read_text()).get("operator_early_cut",True):row["fault"]=1
    with path.with_name("observed.csv").open("x",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=row.keys());w.writeheader();w.writerow(row)
    print("Evidence only. HOLD" if row["fault"] else json.dumps(infer([row])))
