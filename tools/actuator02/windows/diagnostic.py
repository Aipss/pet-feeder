"""Strict ACT02 GPIO-DIAG receiver. No serial discovery, opening or flash code."""
import csv
import json
import re
import time
from pathlib import Path

PROFILE="ACT02-GPIO-DIAG"
CLASSES=set("IMMEDIATE_LOW TRANSIENT_READBACK_HIGH PERSISTENT_HIGH REBOUND_HIGH OUTPUT_LATCH_HIGH CONFIG_FAULT SHUTDOWN_UNCONFIRMED".split())
EVENTS=set("status challenge enabled off end diagnostic denied busy full".split())
NUMERIC="""id GPIO1 fault ms start_us off_us high_read low_read at_us beats valid invalid seq missing gap_us
tx_fail lost trunc malformed requested_level output_latch input_level input_enable output_enable
gpio_hold config_ok raw_in raw_out raw_oe off_applied low_now pending inject samples first_input
first_latch first_physical input_bits latch_bits first_us anomaly_us first_low_us first_low_n
last_us rebound retries extra_off pre_fault""".split()
BITS="""GPIO1 fault high_read low_read requested_level output_latch input_level input_enable output_enable
gpio_hold config_ok off_applied low_now pending first_input first_latch first_physical rebound pre_fault""".split()


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def number(s,limit=0xffffffff):
    require(isinstance(s,str) and re.fullmatch(r"0|[1-9][0-9]{0,18}",s) and int(s)<=limit,"invalid number")
    return int(s)


def parse(raw):
    require(len(raw)<=2816 and raw.endswith(b" #"),"truncated or oversized frame")
    head,profile,event,*fields=raw[:-2].decode("ascii").split(" ")
    require(head=="@R2" and profile==PROFILE and event in EVENTS,"foreign profile/event")
    d={}
    for item in fields:
        key,sep,value=item.partition("=")
        require(sep and value and key not in d and "=" not in value and
                re.fullmatch("[a-zA-Z][a-zA-Z_0-9]*",key),"duplicate or malformed field")
        d[key]=value
    for k in NUMERIC:
        d[k]=number(d.get(k),2**63-1 if k.endswith("_us") else 0xffffffff)
    require(all(d[k]<=1 for k in BITS),"invalid bit")
    require(d.get("state") in ("off","fault","armed","on") and d.get("rail")=="unknown"
            and d.get("reason") and d.get("trigger") and d.get("result"),"missing state")
    require(d["fault"]==(d["state"]=="fault") and d["samples"]<=5 and
            d["pending"]==(0<d["samples"]<5) and d["inject"]==0,"inconsistent state")
    require(d["input_level"]==d["GPIO1"]==((d["raw_in"]>>1)&1) and
            d["output_latch"]==((d["raw_out"]>>1)&1) and d["output_enable"]==((d["raw_oe"]>>1)&1),
            "snapshot mismatch")
    require(d["input_bits"] < 1<<d["samples"] and d["latch_bits"] < 1<<d["samples"] and
            d["first_physical"]==d["first_input"]==d["input_bits"]&1 and
            d["first_latch"]==d["latch_bits"]&1,"first sample mismatch")
    d["event"]=event
    if d["samples"]==5:
        decode_burst(d)
    else:
        require("class" not in d and "pairs" not in d,"premature summary")
    return d


def gpio_ok(d):
    return (d.get("GPIO2")=="input/0" and d.get("gpio2_mode")=="input_pd" and
            not ((d["raw_in"]|d["raw_oe"])&4) and d["config_ok"] and d["input_enable"] and
            d["output_enable"] and not d["gpio_hold"])


def loss(d):
    return any(d[k] for k in ("tx_fail","lost","trunc","invalid","missing","malformed"))


def decode_burst(d):
    require(d.get("class") in CLASSES and d.get("path") in ("ISR","TASK"),"missing diagnostic")
    for k in ("cpu","mhz","rewrite_before","rewrite_fast","pairs"):
        d[k]=number(d.get(k))
    n=d["pairs"]
    require(d["cpu"]==0 and d["mhz"]==240 and 1<=n<=4 and
            {k for k in d if re.fullmatch(r'p[0-9]+',k)}=={f'p{i}' for i in range(n)},"burst shape")
    require(0<d["first_us"]<=d["last_us"]<=d["at_us"],"time order")
    d["first_config_ok"]=number(d.get("first_config_ok"),1)
    stamps=[d["first_us"]]+[number(d.get("t"+str(i)),2**63-1) for i in range(1,5)]
    require(stamps[-1]==d["last_us"] and all(a<=b for a,b in zip(stamps,stamps[1:])),"invalid tick order")
    d["slow"]=[dict(index=i,board_us=t,input=(d["input_bits"]>>i)&1,latch=(d["latch_bits"]>>i)&1)
               for i,t in enumerate(stamps)]
    rows=[]
    for i in range(n):
        start,v,w,end=map(number,d["p"+str(i)].split(","))
        if not i:
            origin=start
        offset=(start-origin)&0xffffffff
        cycles=(end-start)&0xffffffff
        require(0<cycles and offset+cycles<2400000 and (not rows or offset>=prev),"cycle order")
        prev=offset+cycles
        rows.append(dict(index=i,ccount_start=start,ccount_end=end,raw_in=v,raw_out=w,
                         input=(v>>1)&1,latch=(w>>1)&1,offset_cycles=offset,read_cycles=cycles,
                         offset_us=round(offset/240,6),read_us=round(cycles/240,6)))
    d["short"]=rows
    unsafe=[i for i,r in enumerate(rows) if r["input"] or r["latch"]]
    require(unsafe==([n-1] if d["rewrite_fast"] else []) and (n==4 or unsafe)
            and d["rewrite_fast"]==len(unsafe) and
            d["rewrite_before"]==int(bool(d["first_input"] or d["first_latch"])) and
            d["retries"]>=d["rewrite_before"]+len(unsafe),"inconsistent rewrite")
    seq=[d["first_input"]]+[r["input"] for r in rows]+[(d["input_bits"]>>i)&1 for i in range(1,5)]
    latch=d["latch_bits"] or any(r["latch"] for r in rows)
    rebound=d["rebound"] or any(v and 0 in seq[:i] for i,v in enumerate(seq))
    expected=("OUTPUT_LATCH_HIGH" if latch else "REBOUND_HIGH" if rebound else
              "PERSISTENT_HIGH" if all(seq) else "TRANSIENT_READBACK_HIGH" if any(seq) else "IMMEDIATE_LOW")
    require(d["class"] in (expected,"CONFIG_FAULT","SHUTDOWN_UNCONFIRMED"),"classification mismatch")
    require(d["fault"] or (not any(seq) and not latch and not rebound and not d["pre_fault"]
            and d["class"]!="CONFIG_FAULT"),"missing fault latch")
    d["rebound_observed"]=bool(rebound)
    d["persistent_high_observed"]=all(seq)
    d["config_fault"]=bool(not d["first_config_ok"] or not gpio_ok(d) or d["class"]=="CONFIG_FAULT")
    labels=["first"]+["p"+str(i) for i in range(n)]+["t"+str(i) for i in range(1,5)]
    d["first_low_observed"]=labels[seq.index(0)] if 0 in seq else "NONE"
    d["initial_result"]=("CONFIG_FAULT" if not d["first_config_ok"] else
        "OUTPUT_LATCH_HIGH" if d["first_latch"] else "INPUT_HIGH" if d["first_input"] else "LOW")
    d["window_us"]=d["off_us"]-d["start_us"] if d["start_us"] else None
    d["digital_only"]=bool(d["class"]=="IMMEDIATE_LOW" and not loss(d) and gpio_ok(d)
        and d["state"]=="off" and d["reason"]==d["trigger"]=="deadline" and d["high_read"] and
        d["id"] and d["ms"]==100 and d["start_us"]>0 and d["off_us"]==d["first_us"] and
        d["first_config_ok"] and d["off_us"]>d["start_us"] and not d["retries"] and
        d["first_low_n"]==1 and d["low_read"] and d["low_now"] and
        not (d["GPIO1"] or d["output_latch"] or d["requested_level"] or d["anomaly_us"]))
    d["release"]=False


class Frames:
    def __init__(self):
        self.buf=b""
        self.last=None
        self.latched=False
        self.first=None
        self.final=None
        self.events=[]

    def feed(self,chunk):
        self.buf+=chunk
        while b"\n" in self.buf:
            raw,self.buf=self.buf.split(b"\n",1)
            require(len(raw)<=3072,"rx overflow")
            if b"@R2" not in raw and b"@ACT" not in raw:
                continue
            d=parse(raw.removesuffix(b"\r"))
            require(not self.latched or d["fault"],"fault latch disappeared")
            self.latched |= bool(d["fault"])
            if self.last:
                require(d["at_us"]>=self.last["at_us"] and d["samples"]>=self.last["samples"] and
                        (not self.last["id"] or self.last["id"]==d["id"]),"reboot or session changed")
            if d["samples"]:
                key=tuple(d[k] for k in ("first_us","first_input","first_physical","first_latch","trigger"))
                require(not self.first or self.first==key,"first evidence changed")
                self.first=key
            self.events.append(d["event"])
            if "short" in d:
                d["complete_exchange"]=(self.events==["status","challenge","enabled","end","diagnostic"]
                    and d["valid"]==d["beats"]==d["seq"]==2 and not loss(d))
                if self.final:
                    require(self.final["short"]==d["short"],"burst overwritten")
                if self.final and d["event"]=="off" and self.final["event"]=="diagnostic":
                    self.final["post_stop"]={k:d[k] for k in ("state","fault","GPIO1","output_latch","retries","class","config_ok")}
                    self.final["digital_only"] &= bool(d["digital_only"])
                else:
                    self.final=d
            self.last=d
            yield d
        require(len(self.buf)<=3072,"rx overflow")

    def finish(self):
        require(b"@" not in self.buf and self.final,"SHUTDOWN_UNCONFIRMED")


def summary(d):
    lines=[f'{PROFILE} {d["event"]} state={d["state"]} fault={d["fault"]} reason={d["reason"]}',
           f'GPIO1={d["GPIO1"]} OUT={d["output_latch"]} GPIO2={d["gpio2_mode"]} config_ok={d["config_ok"]} rail=unknown']
    if "short" in d:
        lines.extend([
            f'first IN={d["first_input"]} OUT={d["first_latch"]} config_ok={d["first_config_ok"]} initial={d["initial_result"]}',
            f'class={d["class"]} path={d["path"]} window_us={d["window_us"]} retries={d["retries"]} before={d["rewrite_before"]} burst={d["rewrite_fast"]}',
            f'first_observed_low={d["first_low_observed"]} rebound={d["rebound_observed"]} persistent={d["persistent_high_observed"]} config_fault={d["config_fault"]}',
            "sample  board_us       IN OUT   CCOUNT_start CCOUNT_end  delta_cycles delta_us  read_cycles read_us"])
        def slow(i):
            r=d["slow"][i]
            return f'{"t"+str(i) if i else "first":7} {r["board_us"]:13}   {r["input"]}   {r["latch"]}'
        lines.append(slow(0))
        for r in d["short"]:
            lines.append(f'p{r["index"]}      {"-":>13}   {r["input"]}   {r["latch"]}   {r["ccount_start"]:12} {r["ccount_end"]:10} {r["offset_cycles"]:13} {r["offset_us"]:8.6f} {r["read_cycles"]:11} {r["read_us"]:.6f}')
        lines.extend(slow(i) for i in range(1,5))
        if "post_stop" in d:
            lines.append("post STOP: "+json.dumps(d["post_stop"]))
        lines.append("CCOUNT relative to p0 only. No physical fall time. B1 HOLD.")
        if loss(d) or d["class"]=="SHUTDOWN_UNCONFIRMED" or (d["event"]=="diagnostic" and not d.get("complete_exchange")):
            lines.append("INCOMPLETE EVIDENCE / HOLD")
    if d["fault"] or d["GPIO1"] or not gpio_ok(d) or d["samples"] or loss(d):
        lines.append("STOP. No further trial or reset. Keep B isolated.")
    return "\n".join(lines)


def export(d,path):
    path=Path(path)
    with path.with_suffix(".txt").open("x",encoding="utf8") as f:
        print(summary(d),file=f)
    with path.with_suffix(".json").open("x",encoding="utf8") as f:
        json.dump(d,f,indent=2)
    if "short" in d:
        with path.with_suffix(".csv").open("x",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(d["short"][0]))
            writer.writeheader()
            writer.writerows(d["short"])


def replay(path):
    stream=Frames()
    require(path.stat().st_size<=8*1024*1024,"oversized log")
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(512),b""):
            list(stream.feed(chunk))
    stream.finish()
    if stream.final["event"]=="diagnostic" and "post_stop" not in stream.final:
        stream.final["complete_exchange"]=False
        stream.final["digital_only"]=False
    return stream.final


class Session:
    """Injected bounded transport. RX/TX files are byte-exact; no auto-reconnect."""
    def __init__(self,port,rx,trace):
        self.port,self.rx,self.trace=port,rx,trace
        self.frames=Frames()
        self.queued=[]
        self.tx=[]
        self.raw=bytearray()

    def log(self,event,**args):
        self.tx.append(dict(t_ns=time.monotonic_ns(),event=event,**args))

    def send(self,b):
        self.log("attempt",hex=b.hex())
        written=self.port.write(b)
        self.log("written",count=written)
        require(written==len(b),"partial write, do not retry")

    def passive(self):
        require(not self.queued and b"@" not in self.frames.buf,"pending control evidence")
        pending=self.port.in_waiting
        require(pending<=8192,"excessive input backlog")
        if pending:
            data=self.port.read(pending)
            self.raw.extend(data)
            self.log("rx",length=len(data))
            require(len(self.raw)<=131072 and len(data)==pending and
                    not list(self.frames.feed(data)) and b"@" not in self.frames.buf,
                    "pending control response or excessive telemetry")

    def console(self,prompt,keys=None):
        if keys is None:
            import msvcrt as keys
        print(prompt,end="",flush=True)
        answer=""
        while time.monotonic()<self.expires:
            self.passive()
            if not keys.kbhit():
                time.sleep(.005)
                continue
            c=keys.getwch()
            if c=="\r":
                print()
                return answer
            if c=="\b":
                if answer:
                    answer=answer[:-1]
                    print("\b \b",end="",flush=True)
                continue
            require(c in "ISOLATED 0123456789" and len(answer)<19,"input cancelled")
            answer+=c
            print(c,end="",flush=True)
        raise TimeoutError("authorization expired")

    def wait(self,event,timeout,token=None,started=None):
        deadline=time.monotonic()+timeout
        seq=0
        while time.monotonic()<deadline:
            now=time.monotonic()
            # Deliberately no beat close to / after the 100 ms deadline.
            if started is not None and seq<2 and .04*seq<=now-started<.070:
                seq+=1
                self.send(f"diag beat {token} {seq}\n".encode())
            if not self.queued:
                data=self.port.read(512)
                if not data:
                    continue
                self.raw.extend(data)
                require(len(self.raw)<=131072,"session buffer full")
                self.log("rx",length=len(data))
                self.queued.extend(self.frames.feed(data))
            while self.queued:
                d=self.queued.pop(0)
                if token is not None:
                    require(d["id"]==token,"wrong token")
                if d["event"]==event:
                    return d
                if event=="off" and d["event"] in ("end","diagnostic"):
                    continue
                require(event=="diagnostic" and d["event"] in ("enabled","end"),"unexpected response")
                if d["event"]=="enabled":
                    require(d["state"]=="on" and d["GPIO1"]==1 and gpio_ok(d) and
                            not loss(d) and not d["fault"],"unsafe enabled snapshot")
                else:
                    require(d["state"] in ("off","fault"),"invalid end")
        raise TimeoutError("missing "+event)

    def run(self,action,ask=input,reserve=None):
        stop_needed=False
        try:
            if action=="stop":
                self.send(b"\x03")
                d=self.wait("off",1)
                require(d["off_applied"] and not d["requested_level"],"no STOP acknowledgement")
                return d
            self.send(b"diag status\n")
            status=self.wait("status",1)
            if action=="status":
                return status
            require(action=="once" and not self.queued and b"@" not in self.frames.buf,"unexpected preflight data")
            def ready(d,state):
                return (d["state"]==state and not any(d[k] for k in
                    ("GPIO1","requested_level","fault","samples","output_latch","start_us","off_us","retries"))
                    and d["low_now"] and gpio_ok(d) and not loss(d) and d["reason"]=="idle")
            require(ready(status,"off") and status["id"]==0,"not pristine, keep latch")
            # Consume even cancelled or uncertain attempts. No retry after an ARM.
            require(reserve is not None,"no reservation")
            reserve()
            stop_needed=True
            before=time.monotonic()
            self.expires=before+14
            self.send(b"diag arm B_REMOVED SERVO_REMOVED\n")
            d=self.wait("challenge",1)
            token=d["id"]
            require(token and ready(d,"armed") and d["ms"]==100,"invalid challenge")
            text=f"ISOLATED {token}"
            require(ask(f"Battery B and servo unplugged. Type {text} > ")==text and
                    time.monotonic()-before<14,"authorization cancelled or expired")
            self.passive()
            require(time.monotonic()-before<14,"expired")
            started=time.monotonic()
            self.send(f"diag GO {token}\n".encode())
            d=self.wait("diagnostic",.7,token,started)
            self.frames.finish()
            require(d["ms"]==100 and not d["pending"],"incomplete diagnostic")
            # The deadline has already fired. Retain the original completed frame
            # and check the response to one independent final STOP as well.
            stop_needed=False
            self.send(b"\x03")
            ack=self.wait("off",.7,token)
            require(ack["off_applied"] and not ack["requested_level"],"no STOP acknowledgement")
            d["post_stop"]={k:ack[k] for k in ("state","fault","GPIO1","output_latch","retries","class","config_ok")}
            d["digital_only"] &= bool(ack["digital_only"])
            return d
        finally:
            try:
                if stop_needed:
                    self.send(b"\x03")
            finally:
                self.rx.write(self.raw)
                for item in self.tx:
                    self.trace.write(json.dumps(item)+"\n")
