import io
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from bench import VirtualBench,save_csv,statistics_report,FEED,templates
from flap_gate import RealLocked,Calibration,FlapGate
from feeding import Arbiter,Feed
from protocol import Session, sense_snapshot, demo_snapshot
from simulation import Plant,SIM,simulate


class BenchTests(unittest.TestCase):
    def test_codec(self):
        s=Session("PWM-HOLD")
        self.assertEqual(s.query(),b"pwm status\n")
        self.assertEqual(s.stop(),b"\x03")
        frame="@ACT ACT01-PWM-HOLD status state=0 reason=0 us=0 ms=0 GPIO1=0 rewrite=0 #"
        self.assertTrue(s.decode(frame)["inhibit"])
        self.assertTrue(s.decode(frame.replace("state=0","state=4"))["unsafe"])
        self.assertTrue(s.decode(frame)["unsafe"])
        self.assertRaises(ValueError,s.decode,frame.replace("PWM-HOLD","R3"))
        self.assertRaises(ValueError,s.decode,frame[:-1])

    def test_deny(self):
        for answer in ("GO 1","STOP","", " GO"):
            b=VirtualBench(io.StringIO())
            self.assertFalse(b.trial(1500,100,lambda _:answer))
            self.assertFalse(b.on)
            self.assertRaises(ValueError,b.trial,1500,100)

    def test_duration(self):
        for u,d in ((1299,60),(1701,60),(1500,59),(1500,320),(1500,65)):
            self.assertRaises(ValueError,VirtualBench(io.StringIO()).trial,u,d)

    def test_single(self):
        b=VirtualBench(io.StringIO())
        self.assertTrue(b.trial(1510,200,lambda s:s.split("type ")[1].split(" within")[0]))
        self.assertFalse(b.on)
        self.assertEqual(b.seq,4)

    def test_independent_stop(self):
        b=VirtualBench(io.StringIO())
        self.assertFalse(b.trial(1490,200,lambda s:s.split("type ")[1].split(" within")[0],
                                 cancel=lambda:b.seq==1))
        self.assertEqual(b.fault,"USER_STOP")
        self.assertFalse(b.on)

    def test_stop_lease(self):
        b=VirtualBench(io.StringIO())
        b.on=True
        b.end,b.lease=300,130
        b.check(130)
        self.assertTrue(b.fault)
        b.stop()
        self.assertFalse(b.on)
        self.assertRaises(ValueError,b.trial,1500,60)

    def test_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            templates(Path(tmp))
            self.assertRaises(ValueError,statistics_report,Path(tmp)/"dispense.csv")

    def test_stats_synthetic_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"unit.csv"
            save_csv(p,[dict(zip(FEED,[i,"FIELD",20,100,100-i,0,i,int(i==18)])) for i in (18,23)],FEED)
            s=statistics_report(p)
            self.assertEqual((s["mean_g"],s["mae_g"],s["max_abs_g"],s["within_2g"],s["action_success"]),
                             (20.5,2.5,3,.5,.5))


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.a=Arbiter()
        self.io=Plant("normal")
        self.g=FlapGate(self.io,SIM)
        self.x=self.io.sample(1000)
        self.a.vision(10,10,True,1)
        self.a.vision(1000,1000,True,2)
        self.g.confirm_closed("SENSOR",1000)

    def req(self,source="AUTO",target=20,ident="1",**kw):
        x=replace(self.x,**kw)
        return Feed(self.a,self.g).request(ident,source,x.now,x,target)

    def test_demo01(self):
        d=dict(profile="DEMO-01-SENSE",ms=1000,hms=990,bms=980,h=80,b=1,hv=1,bv=1,
               hs=1,bs=1,hc=1,bc=1,hrev=7,brev=12,h_age=.01,b_age=.02,pin1=0,pin2=0)
        x=sense_snapshot(d,utc=self.x.utc,trusted=True)
        self.assertFalse(x.check())
        self.assertIsNone(x.closed)
        self.assertTrue(sense_snapshot(dict(d,h_age=.75),utc=x.utc,trusted=True).check())
        self.assertEqual(demo_snapshot(d,Feed(self.a,self.g),x)["act01"]["actuator"],"SIM")

    def test_sources(self):
        for source in ("AUTO","MANUAL","SCHEDULE","REMOTE"):
            r=simulate(source=source)
            self.assertEqual(r[-1]["state"],"COMPLETE")
            self.assertLessEqual(abs(r[-1]["hopper_loss_g"]-20),2)
            self.assertEqual(r[-1]["cycles"],3)
            self.assertIn("FINE_DISPENSE",{x["state"] for x in r})
            self.assertTrue(all(x["actuator"]=="SIM" for x in r))
            self.assertEqual(r[-1]["pulse_us"],0)
            self.assertTrue(all(x["hopper_loss_g"]==0 for x in r if x["cycles"]==1 and x["state"]=="OPENING"))

    def test_faults(self):
        for case,reason in dict(jam="NO_FLOW_OR_JAM",stale="WEIGHT_STALE",excess="OVERSHOOT",
            low="UNDER_TARGET_CYCLE_LIMIT",spill="MASS_MISMATCH",contact="BOWL_CONTACT",
            disconnect="LINK_LOST",timeout="MOTION_TIMEOUT",leak="LEAK_OR_UNSTABLE",
            drift="GATE_MOVED",**{"failed-close":"CLOSE_FAILED"}).items():
            with self.subTest(case=case):
                x=simulate(case)[-1]
                self.assertEqual((x["reason"],x["result"],x["pulse_us"]),(reason,"FAULT",0))
                self.assertLessEqual(x["pulses"],8)

    def test_refuse(self):
        for kw,reason in [({"trusted":False},"TIME_UNKNOWN"),({"valid":False},"WEIGHT_INVALID"),
            ({"h_ms":250},"WEIGHT_STALE"),({"b_ms":1001},"WEIGHT_STALE"),({"b_ms":700},"WEIGHT_STALE"),
            ({"hopper":float("nan")},"WEIGHT_INVALID"),({"hopper":24},"STOCK"),({"bowl":6},"BOWL_NOT_LOW"),
            ({"target":51},"INVALID_REQUEST"),({"stable":False},"UNSTABLE"),({"fault":"LOCK"},"LOCK")]:
            self.assertEqual(self.req("REMOTE",**kw),reason)
        self.assertEqual(self.io.commands,[])

    def test_cancel_and_latch(self):
        self.assertEqual(simulate("cancel")[-1]["state"],"CANCELLED")
        f=Feed(self.a,self.g)
        f.request("1","AUTO",1000,self.x)
        f.step(self.x,True)
        self.assertEqual(self.req("MANUAL"),"RECOVERY_REQUIRED")
        self.g.stop(1020)
        self.assertFalse(self.g.confirm_closed("MANUAL",1020))

    def test_stable_baseline(self):
        f=Feed(self.a,self.g)
        f.request("A","MANUAL",1000,self.x)
        for t in range(1000,1740,20):
            f.step(replace(self.x,now=t))
        self.assertFalse(self.io.commands)
        f.step(replace(self.x,now=1750))
        self.assertEqual(f.reason,"WEIGHT_STALE")

    def test_duplicate(self):
        self.assertFalse(self.req())
        self.assertEqual(self.req(),"BUSY")
        self.a.active=False
        self.assertEqual(self.req(),"DUPLICATE")
        self.a.cooldown=1801000
        self.assertEqual(self.req(ident="other"),"COOLDOWN")
        self.a.cooldown=0
        self.assertEqual(self.req(ident="other"),"VISIT")
        self.a.vision(1001,1001,False,1)
        self.a.vision(1002,1002,True,2)
        self.assertTrue(self.a.visit)
        self.a.vision(1010,1010,True,1)
        self.a.vision(1020,1020,True,2)
        self.assertFalse(self.req(ident="other",now=1020))

    def test_caps(self):
        self.a.day=self.x.utc//86400
        self.a.charged=41
        self.assertEqual(self.req("SCHEDULE"),"DAILY_LIMIT")
        self.a.charged=0
        self.a.count=3
        self.assertEqual(self.req("REMOTE"),"DAILY_LIMIT")

    def test_visit_fresh(self):
        self.assertEqual(self.req(now=3000,h_ms=3000,b_ms=3000),"VISION")
        self.assertEqual(self.req("REMOTE"),"TIME_ROLLBACK")

    def test_closure(self):
        self.assertEqual(simulate("unknown")[-1]["reason"],"NOT_CLOSED")
        g=FlapGate(self.io,SIM)
        self.assertEqual(g.state,"UNKNOWN")
        g.confirm_closed("MANUAL",0)
        self.g=g
        self.assertEqual(self.req(closed=None),"NO_CLOSE_SENSOR")
        g.open(0,False)
        g.tick(180)
        g.tick(240)
        g.tick(460)
        self.assertEqual((g.state,g.confirmation),("CLOSED_ESTIMATED","NONE"))
        self.assertTrue(g.confirm_closed("MANUAL",470))
        self.assertEqual(g.confirmation,"MANUAL")
        self.assertEqual(FlapGate(self.io,SIM).state,"UNKNOWN")

    def test_limits(self):
        self.assertEqual(simulate(cal=replace(SIM,max_total_motion_ms=400))[-1]["reason"],"MOTION_BUDGET")
        self.assertEqual(simulate(target=5,cal=replace(SIM,fine_upper_g=8))[-1]["reason"],"INSUFFICIENT_SAFE_DOSE")
        self.assertFalse(Calibration().ready())
        self.assertEqual(simulate(cal=replace(SIM,calibration_valid=False))[-1]["reason"],"ACTUATOR_LOCKED")
        self.g=FlapGate(RealLocked(),SIM)
        self.assertEqual(self.req("REMOTE"),"ACTUATOR_LOCKED")
        self.assertRaises(PermissionError,self.g.io.command,1500)

    def test_revision(self):
        f=Feed(self.a,self.g)
        f.request("A","REMOTE",1000,self.x)
        f.step(replace(self.x,revisions=(1,12)))
        self.assertEqual(f.reason,"CALIBRATION_CHANGED")
        self.assertEqual(self.req(),"RECOVERY_REQUIRED")


if __name__=="__main__":
    unittest.main(verbosity=2)
