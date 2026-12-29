"""Host-only ACT01 controller. One owner and one ledger per simulated session.
S12-compatible limits. No production ledger, serial transport or cloud calls.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Sample:
    now: int
    utc: int
    trusted: bool
    hopper: float
    bowl: float
    h_ms: int
    b_ms: int
    valid: bool
    stable: bool
    revisions: tuple
    closed: bool | None
    link: bool = True
    fault: str = ""
    moved: bool = False

    def check(self):
        if not self.link or self.fault or self.moved:
            return self.fault or ("GATE_MOVED" if self.moved else "LINK_LOST")
        if not self.trusted or not 1704067200 <= self.utc < 4102444800:
            return "TIME_UNKNOWN"
        if not self.valid or not all(isfinite(v) and 0 <= v <= 100000 for v in (self.hopper, self.bowl)):
            return "WEIGHT_INVALID"
        if len(self.revisions) != 2 or min(self.revisions) <= 0:
            return "UNCALIBRATED_WEIGHT"
        if (min(self.h_ms, self.b_ms) < 0 or abs(self.h_ms-self.b_ms) > 250 or
                any(not 0 <= self.now-t < 750 for t in (self.h_ms, self.b_ms))):
            return "WEIGHT_STALE"
        return ""


class Arbiter:
    def __init__(self):
        self.ids = set()
        self.active = self.locked = self.visit = False
        self.present = False
        self.exit_seen = False
        self.vision_ms = self.day = self.utc = self.now = -1
        self.count = self.charged = self.cooldown = 0

    def vision(self, now, captured_ms, valid, presence):
        # S05 already performed ROI confirmation. UNKNOWN never rearms.
        if not valid or not 0 <= captured_ms <= now or now-captured_ms >= 2000 or captured_ms < self.vision_ms:
            self.present = False
            return
        if captured_ms == self.vision_ms:
            return
        self.vision_ms = captured_ms
        self.present = presence == 2
        if presence == 1:
            self.exit_seen, self.visit = True, False

    def reserve(self, ident, source, target, created, x, gate):
        if self.locked:
            return "RECOVERY_REQUIRED"
        if self.active:
            return "BUSY"
        if ident in self.ids:
            return "DUPLICATE"
        if (not ident or source not in ("AUTO","MANUAL","SCHEDULE","REMOTE") or
                not 0 <= created <= x.now or x.now-created >= 30000 or not 5 <= target <= 50):
            return "INVALID_REQUEST"
        if x.check() or not x.stable:
            return x.check() or "UNSTABLE"
        if x.now < self.now or x.utc < self.utc:
            return "TIME_ROLLBACK"
        self.now, self.utc = x.now, x.utc
        if self.day != x.utc//86400:
            self.day, self.count, self.charged = x.utc//86400, 0, 0
        if x.now < self.cooldown:
            return "COOLDOWN"
        if self.count >= 3 or self.charged + target > 60:
            return "DAILY_LIMIT"
        if gate.io.kind != "SIM" or gate.cal.profile != "SIM" or not gate.cal.ready():
            return "ACTUATOR_LOCKED"
        if gate.state != "CLOSED_CONFIRMED" or x.closed is False:
            return "NOT_CLOSED"
        if x.hopper < target + 5:
            return "STOCK"
        if x.bowl > 5:
            return "BOWL_NOT_LOW"
        if source == "AUTO":
            if not self.present or not self.exit_seen or not 0 <= x.now-self.vision_ms < 2000:
                return "VISION"
            if self.visit:
                return "VISIT"
            if gate.confirmation != "SENSOR" or x.closed is not True:
                return "NO_CLOSE_SENSOR"
        self.ids.add(ident)
        self.active = self.visit = True
        self.count += 1
        self.charged += target
        return ""


class Feed:
    def __init__(self, arbiter, gate):
        self.a, self.g = arbiter, gate
        self.state, self.reason = "IDLE", ""
        self.loss = self.gain = self.prev_loss = self.prev_gain = 0.
        self.base = self.last = self.anchor = None
        self.source, self.ident, self.target = "", "", 20.
        self.since = self.started = self.closed_at = 0

    def move(self, state, now):
        self.since, self.state = now, state
        self.anchor = None

    def request(self, ident, source, created, x, target=20.):
        if self.state != "IDLE":
            return "BUSY"
        self.ident, self.source, self.target = ident, source, target
        self.reason = self.a.reserve(ident, source, target, created, x, self.g)
        if self.reason:
            self.state = "REJECTED"
        else:
            self.started = x.now
            self.last = x
            self.move("REQUESTED", x.now)
        return self.reason

    def finish(self, state, reason, now):
        if state != "COMPLETE":
            self.g.stop(now, True)
            self.a.locked = True
        self.a.active = False
        self.a.charged += max(0, self.loss-self.target)
        self.a.cooldown = now+1800000
        self.reason = reason
        self.move(state, now)

    def stable(self, x):
        # Require a fresh pair spanning the hold window, not repeated reads
        # of a still-fresh cached pair. Restart on drift or vibration.
        if not x.stable or min(x.h_ms,x.b_ms) < self.since:
            self.anchor = None
        elif (not self.anchor or abs(x.hopper-self.anchor.hopper) > .25 or
              abs(x.bowl-self.anchor.bowl) > .25):
            self.anchor = x
        else:
            return min(x.h_ms-self.anchor.h_ms,x.b_ms-self.anchor.b_ms) >= 300
        return False

    def step(self, x, cancel=False):
        if self.state in ("IDLE","FAULT","CANCELLED","COMPLETE","REJECTED"):
            return
        if cancel:
            return self.finish("CANCELLED","USER_CANCEL",x.now)
        try:
            self._step(x)
        except (ValueError, PermissionError) as e:
            self.finish("FAULT",str(e),x.now)

    def _step(self, x):
        now, g, c = x.now, self.g, self.g.cal
        if x.check():
            raise ValueError(x.check())
        if (now < self.last.now or x.utc < self.last.utc or x.h_ms < self.last.h_ms or
                x.b_ms < self.last.b_ms):
            raise ValueError("TIME_ROLLBACK")
        if now-self.started >= 15000:
            raise ValueError("TRANSACTION_TIMEOUT")
        if x.revisions != self.last.revisions:
            raise ValueError("CALIBRATION_CHANGED")
        if abs(x.hopper-self.last.hopper)>12 or abs(x.bowl-self.last.bowl)>12:
            raise ValueError("WEIGHT_JUMP")
        self.last = x
        self.a.now, self.a.utc = now,x.utc
        if g.state == "CLOSED_CONFIRMED" and (x.closed is False or
                (g.confirmation=="SENSOR" and x.closed is not True)):
            raise ValueError("CLOSURE_LOST")
        if self.base:
            loss, gain = self.base.hopper-x.hopper, x.bowl-self.base.bowl
            if gain < self.prev_gain-1 or gain > loss+4:
                raise ValueError("BOWL_CONTACT")
            if loss < self.prev_loss-1:
                raise ValueError("HOPPER_INCREASE")
            if loss > self.target+5:
                raise ValueError("EXCESS_GUARD")
        if (self.source=="AUTO" and not g.cycles and
                (not self.a.present or not 0<=now-self.a.vision_ms<2000)):
            raise ValueError("VISION_LOST")
        if self.state == "REQUESTED":
            self.move("PRECHECK",now)
        elif self.state == "PRECHECK":
            if g.state!="CLOSED_CONFIRMED":
                raise ValueError("NOT_CLOSED")
            self.move("BASELINE",now)
        elif self.state == "BASELINE":
            if now-self.since>=3000:
                raise ValueError("BASELINE_TIMEOUT")
            if self.stable(x):
                if x.hopper < self.target+5 or x.bowl>5:
                    raise ValueError("BASELINE_CHANGED")
                self.base = x
                self.next_cycle(now)
        elif self.state in ("COARSE_DISPENSE","FINE_DISPENSE"):
            if not x.stable or abs(loss-self.prev_loss)>.4 or abs(gain-self.prev_gain)>.4:
                raise ValueError("PRE_OPEN_DRIFT")
            g.open(now,self.state=="FINE_DISPENSE")
            self.move(g.state,now)
        elif self.state in ("OPENING","DISPENSING","CLOSING"):
            if self.state=="DISPENSING" and x.closed is True:
                raise ValueError("GATE_NOT_OPEN")
            g.tick(now)
            if g.state=="CLOSED_ESTIMATED":
                self.move("CHECK_CLOSE",now)
            elif g.state!=self.state:
                self.move(g.state,now)
        elif self.state=="CHECK_CLOSE":
            if x.closed is True:
                g.confirm_closed("SENSOR",now)
            if g.state=="CLOSED_CONFIRMED" and (x.closed is True or
                    (x.closed is None and g.confirmation=="MANUAL" and self.source!="AUTO")):
                self.closed_at=now
                self.move("SETTLE",now)
            elif now-self.since>=300:
                raise ValueError("CLOSE_FAILED")
        elif self.state=="SETTLE":
            if now-self.since>=3000:
                raise ValueError("LEAK_OR_UNSTABLE")
            if self.stable(x) and min(x.h_ms,x.b_ms)-self.closed_at>=c.settle_duration_ms:
                self.settled=x
                self.move("MEASURE",now)
        elif self.state=="MEASURE":
            if not x.stable or abs(x.hopper-self.settled.hopper)>.25 or abs(x.bowl-self.settled.bowl)>.25:
                raise ValueError("POST_SETTLE_DRIFT")
            self.loss,self.gain=loss,gain
            if loss-self.prev_loss<.4:
                raise ValueError("NO_FLOW_OR_JAM")
            if abs(loss-gain)>2:
                raise ValueError("MASS_MISMATCH")
            if loss>self.target+2:
                raise ValueError("OVERSHOOT")
            self.move("VERIFY",now)
        elif self.state=="VERIFY":
            if now-self.since>=3000 or abs(loss-self.loss)>.4 or abs(gain-self.gain)>.4:
                raise ValueError("LEAK_OR_CONTACT")
            if self.stable(x):
                self.loss,self.gain=loss,gain
                if self.a.charged-self.target+loss>60:
                    raise ValueError("DAILY_EXCESS")
                if abs(loss-gain)>2 or loss>self.target+2:
                    raise ValueError("FINAL_MISMATCH")
                if abs(loss-self.target)<=2:
                    self.finish("COMPLETE","TARGET",now)
                else:
                    self.prev_loss,self.prev_gain=loss,gain
                    self.next_cycle(now)

    def next_cycle(self, now):
        remaining=self.target-self.loss
        safe=min(remaining+2,60-self.a.charged+remaining)
        if self.g.cal.fine_upper_g>safe:
            raise ValueError("INSUFFICIENT_SAFE_DOSE")
        if self.g.cycles>=self.g.cal.max_cycles:
            raise ValueError("UNDER_TARGET_CYCLE_LIMIT")
        self.move("COARSE_DISPENSE" if self.g.cal.coarse_upper_g<=safe else "FINE_DISPENSE",now)

    def snapshot(self,x):
        moving=self.g.state in ("OPENING","CLOSING")
        return dict(schema="ACT01/1",ms=x.now,actuator=self.g.io.kind,request_id=self.ident,
                    source=self.source,state=self.state,gate=self.g.state,close_proof=self.g.confirmation,
                    target_g=self.target,h=x.hopper,b=x.bowl,stable=x.stable,
                    hopper_loss_g=round(self.loss,3),bowl_gain_g=round(self.gain,3),
                    mass_difference_g=round(self.loss-self.gain,3),pulse_us=self.g.io.pulse,
                    runtime_ms=self.g.used+(x.now-self.g.start if moving else 0),
                    pulses=self.g.pulses,cycles=self.g.cycles,reason=self.reason or "ACCEPTED",
                    fault=self.state=="FAULT",result=self.state if self.state in
                    ("COMPLETE","FAULT","CANCELLED","REJECTED") else "PENDING")
