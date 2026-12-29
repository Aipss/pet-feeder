"""Synthetic plant only. None of the pulse, time, flow or sensor values are measurements."""
from dataclasses import replace
from math import sin
from flap_gate import Calibration, FlapGate
from feeding import Sample, Arbiter, Feed

SIM = Calibration(profile="SIM", neutral_min_us=1496, neutral_max_us=1504,
                  open_pulse_us=1560, close_pulse_us=1430, opening_direction="CW",
                  closing_direction="CCW", open_duration_ms=180, close_duration_ms=220,
                  coarse_open_duration_ms=180, fine_open_duration_ms=100, fine_close_duration_ms=120,
                  dispense_hold_ms=60, settle_duration_ms=500, max_motion_duration_ms=260,
                  max_total_motion_ms=1600, max_cycles=4, calibration_valid=True,
                  coarse_upper_g=10., fine_upper_g=3.8)
SCENARIOS = "normal jam failed-close leak timeout cancel unknown stale contact disconnect spill excess low drift".split()


class Plant:
    kind = "SIM"

    def __init__(self, scenario, cal=SIM):
        self.scenario, self.cal = scenario, cal
        self.pulse = self.start = self.deadline = self.angle_fraction = 0
        self.loss = self.gain = self.vibrate_until = 0
        self.falling = []
        self.commands = []

    def command(self, us, now, deadline):
        self.start,self.pulse,self.deadline=now,us,deadline
        self.commands.append((now,us,deadline))

    def stop(self):
        self.pulse=0

    def sample(self,t):
        # 20 ms simulation tick. Different transit times with 20 ms dead time.
        v=self.scenario
        if self.pulse and t-self.start>20 and t<=self.deadline:
            if self.pulse==self.cal.open_pulse_us:
                self.angle_fraction=min(1,self.angle_fraction+20/160)
            elif self.pulse==self.cal.close_pulse_us and v!="failed-close":
                self.angle_fraction=max(0,self.angle_fraction-20/200)
        if t>=self.deadline:
            self.stop()
        if self.angle_fraction<1e-6:
            self.angle_fraction=0
        flow={"jam":0,"excess":.046,"low":.006}.get(v,.032)
        amount=20*flow*self.angle_fraction
        if self.loss and v=="leak":
            amount+=.025
        if amount:
            self.loss+=amount
            self.falling.append((t+160,amount))
        while self.falling and self.falling[0][0]<=t:
            _,g=self.falling.pop(0)
            if v!="spill":
                self.gain+=g
        if self.pulse or self.falling or amount:
            self.vibrate_until=t+180
        noise=.025*sin(t/33)
        x=Sample(t,1798329600+t//1000,True,round(120-self.loss+noise,3),round(2+self.gain-noise,3),
                 t,t,True,t>=self.vibrate_until,(7,12),self.angle_fraction==0)
        if t>=500:
            if v=="stale": return replace(x,h_ms=t-800)
            if v=="contact": return replace(x,bowl=x.bowl+8)
            if v=="disconnect": return replace(x,link=False)
            if v=="drift": return replace(x,moved=True)
        return x


def simulate(scenario="normal",source="AUTO",target=20,cal=SIM):
    if scenario not in SCENARIOS:
        raise ValueError("unknown scenario")
    io=Plant(scenario,cal)
    gate=FlapGate(io,cal)
    a=Arbiter()
    a.vision(0,0,True,1)
    a.vision(20,20,True,2)
    first=io.sample(20)
    if scenario!="unknown":
        gate.confirm_closed("SENSOR",20)
    job=Feed(a,gate)
    job.request("SIM-1",source,20,first,target)
    rows=[job.snapshot(first)]
    for t in range(40,16021,20):
        if rows[-1]["result"]!="PENDING":
            break
        x=io.sample(t)
        if scenario=="timeout" and t==gate.deadline and gate.state=="OPENING":
            continue
        job.step(x,cancel=scenario=="cancel" and t>=500)
        rows.append(job.snapshot(x))
    if rows[-1]["result"]=="PENDING" or io.pulse:
        raise AssertionError("unbounded run")
    return rows
