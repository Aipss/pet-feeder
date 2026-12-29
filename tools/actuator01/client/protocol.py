"""Offline ACT01 line codec for replay and future supervised transport.
Does not open a device. No release, retry, reconnect or R3 authorization.
"""
from feeding import Sample


def sense_snapshot(d, *, utc, trusted, closed=None):
    """Adapt DEMO-01-SENSE snapshots. Caller supplies separate trusted time
    and actual closure evidence. Never infer either from serial connectivity.
    """
    if d.get("profile")!="DEMO-01-SENSE":
        raise ValueError("SENSE_ONLY")
    valid=all(d.get(k)==1 for k in ("hv","bv","hc","bc"))
    valid=valid and all(d.get(k) is not None and 0<=d[k]<.75 for k in ("h_age","b_age"))
    fault=d.get("fault") or ("PIN_UNSAFE" if d.get("pin1")!=0 or d.get("pin2")!=0 else "")
    rev=(d.get("hrev"),d.get("brev"))
    return Sample(d["ms"],utc,trusted,d.get("h"),d.get("b"),d["hms"],d["bms"],
                  valid and rev==(7,12) and d.get("h") is not None and d.get("b") is not None,
                  d.get("hs")==d.get("bs")==1,rev,closed,fault=fault)


def demo_snapshot(sense, job, sample):
    # Keep original mode, identity and live weights. Nested synthetic fields
    # cannot replace any DEMO-01 measurement or grant motion permission.
    return dict(sense,act01=job.snapshot(sample))


class Session:
    def __init__(self,profile):
        self.head,self.prefix={"GPIO-DIAG":("@R2 ACT01-GPIO-DIAG","diag"),
                               "PWM-HOLD":("@ACT ACT01-PWM-HOLD","pwm")}[profile]
        self.latched=False
        self.latest={}

    def query(self):
        return (self.prefix+" status\n").encode("ascii")

    @staticmethod
    def stop():
        return b"\x03"

    def decode(self,line):
        if len(line)>3072 or not line.startswith(self.head+" ") or not line.endswith(" #"):
            raise ValueError("identity or framing error")
        _,_,event,*parts=line[:-2].split()
        values=dict(part.split("=",1) for part in parts)
        if len(parts)!=len(values):
            raise ValueError("duplicate field")
        if self.prefix=="pwm":
            unsafe=values["state"]!="0" or values["rewrite"]!="0"
            self.latest=dict(event=event,us=int(values["us"]),ms=int(values["ms"]),
                             reason=values["reason"],state=values["state"])
        else:
            unsafe=values["state"]!="off" or values["fault"]!="0" or values["GPIO2"]!="input/0"
            self.latest=dict(event=event,reason=values["reason"],state=values["state"])
        self.latched |= unsafe or values["GPIO1"]!="0"
        return dict(self.latest,inhibit=True,unsafe=self.latched,rail="unknown")
