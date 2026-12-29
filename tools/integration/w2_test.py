"""No pyserial, no ROM, no cloud. Fake flash and real release layout."""
import hashlib, json, sys, tempfile, unittest
from pathlib import Path
root=Path.cwd()
sys.path.insert(0,str(Path(__file__).resolve().parent/'windows'))
sys.path.insert(0,str(root/'tools/feeding/tests'))
from logs import records
from stats import report
import switch as sw
from verify import inspect,verify,sha
from sense_test import Recorder,frame

V4='@V4 77 9 42 2800 3020 3041 3000 2.000000 1 1 12 2980 120.000000 1 1 7 1 1 1 1 1 2 0 0 16 0 2 0 #'
S1='@S1 77 3090 1 5 2 1 6 0 2 1 7 6 6 0 0 0 0 2 45 0 1 42 1 2 1 0 1 1 #'
NET='I (3200) W2: NET reconnects=1 mqtt=7 lost=0 attempts=6 submitted=5 accepted=5 rejected=0 timeout=0'
STAT='I (3100) W2: STAT sid=0000004d ms=3100 due=12000 ps=3 pt=1 pc=1 es=1 et=1 ec=1 retry=0 fail=0 timeout=0 dup=0 late=0 other=0 disc=0 reset_due=1'
MSG='I (3120) W2: MSG sid=0000004d id=4 ms=3120 utc=1800000000 stage=REPLY code=200 retry=0'
PLAN='I (2300) W2: PLAN sid=0000004d id=4 reason=PERIODIC due=2200 now=2300 next=12300'

def parsed(*lines):
    src=('\r\n'.join(lines)+'\n@V4 truncated').encode()
    return list(records(src[i:i+13] for i in range(0,len(src),13)))

class Stream(unittest.TestCase):
    def test_vis05(self):
        a,b=parsed(V4,V4.replace('77 9','77 11'))
        self.assertEqual((a['frame_id'],a['capture_to_behavior_ms'],b['sequence_delta']),(42,241,2))
        self.assertEqual(a['bowl_sample_ms'],3000)
        self.assertEqual(a['behavior_state'],2)
        self.assertFalse(parsed(V4[:-4],V4.replace('2800','4000'),V4.replace('2.000000','nan')))
    def test_mix(self):
        lines=[frame(),V4,S1,NET,NET.replace('mqtt=7','mqtt=6'),STAT,MSG,PLAN,
               'I (3) W2: BOOT reset=1 watchdog=0','@X 5','Z'*3000,'@D1 3','I (8) W2: UNKNOWN x=1']
        rows=parsed(*lines)
        self.assertEqual(len(rows),9)
        self.assertEqual(rows[0]['trh'],56)
        self.assertEqual(rows[4]['mqtt'],6)
        with tempfile.TemporaryDirectory() as tmp:
            rec=Recorder(tmp,'SYNTHETIC')
            try:
                data=('\n'.join(lines[:9])+'\n').encode()
                for i in range(0,len(data),13):rec.event('rx',1,data[i:i+13])
            finally:rec.close()
            self.assertFalse(rec.locked)
            self.assertEqual(len((rec.path/'pairs.csv').read_text().splitlines()),2)
    def test_rates(self):
        before=STAT.replace('ms=3100','ms=10').replace('ps=3 pt=1 pc=1','ps=0 pt=0 pc=0')
        self.assertEqual(report(parsed(before,PLAN,STAT,MSG,MSG))['observed_rate'],1/3)
        self.assertIsNone(report(parsed(before,STAT,MSG))['observed_rate'])
        with self.assertRaises(ValueError):report(parsed(before,STAT.replace('004d','004e')))

class Flash:
    def __init__(self,source,boot,table):
        self.data=bytearray(b'\xff'*(sw.OFF+sw.LIMIT))
        for addr,b in [(sw.OFF,source),(0,boot),(sw.TABLE,table)]:
            self.data[addr:addr+len(b)]=b
        self.writes=0
        self.corrupt=False
    def flash_set_parameters(self,size):assert size==16*1024*1024
    def read_flash(self,addr,n):return bytes(self.data[addr:addr+n])
    def flash_md5sum(self,addr,n):return hashlib.md5(self.read_flash(addr,n)).hexdigest()
    @staticmethod
    def detect_flash_size(stub):return '16MB'
    @staticmethod
    def write_flash(stub,args):
        assert not args.erase_all and not args.force and len(args.addr_filename)==1
        addr,f=args.addr_filename[0]
        assert addr==sw.OFF
        b=f.read()
        stub.data[addr:addr+len(b)]=b
        if stub.corrupt:stub.data[addr]^=1
        stub.writes+=1

class Route(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=root/'../int01b-field')
        self.addCleanup(self.tmp.cleanup)
        self.path=sw.ROOT=Path(self.tmp.name)
        b=root/'../../firmware/petfeeder/build'
        self.w1=(b/'deploy-DEMO-01-SENSE/petfeeder.bin').read_bytes()
        self.boot=(b/'deploy-act04/bootloader/bootloader.bin').read_bytes()
        self.table=(b/'deploy-act04/partition_table/partition-table.bin').read_bytes()
        self.flash=Flash(self.w1,self.boot,self.table)
        self.kit=root/'../int01b-field/W2'
    def setup_plan(self,mode):
        folder=self.kit/('INT01B-'+mode)
        for f in folder.iterdir():
            if f.is_file():(self.path/f.name).write_bytes(f.read_bytes())
        m,data=verify(self.path)
        with self.assertRaises(RuntimeError):sw.prepare()
        d=sw.profile()
        receipt=json.dumps(dict(old=d['prior'],sense=d['app'],nvs_unchanged_before_reset=True)).encode()
        (self.path/'verified.json').write_bytes(receipt)
        policy=dict(w1_installed_sha256=sha(self.w1),boot_sha256=sha(self.boot),w1_receipt_sha256=sha(receipt),
            w1_factory_sha256=sha(self.flash.data[sw.OFF:]),target_sha256=sha(data))
        (self.path/'approved.json').write_text(json.dumps(policy))
        return sw.prepare()
    def run_tx(self,plan,back=False):
        return sw.transact(Flash,self.flash,plan,back,lambda phrase:None)
    def test_roundtrip(self):
        p=self.setup_plan('FULL')
        self.run_tx(p)
        sw.finish(parsed(S1,frame(3200),frame(3600),frame(4000)))
        self.assertTrue(json.loads((self.path/'ACT06-R1-installed.json').read_bytes())['platform_ack_observed'])
        self.run_tx(sw.prepare(True),True)
        self.assertEqual(self.flash.read_flash(sw.OFF,len(self.w1)),self.w1)
    def test_core(self):
        self.run_tx(self.setup_plan('CORE'))
        self.assertEqual(self.flash.writes,1)
    def test_bad_source(self):
        plan=self.setup_plan('CORE')
        for addr in [0,sw.TABLE,sw.OFF+100,sw.OFF+sw.LIMIT-1]:
            self.flash.data[addr]^=1
            with self.assertRaises(RuntimeError):self.run_tx(plan)
            self.flash.data[addr]^=1
        self.assertEqual(self.flash.writes,0)
    def test_readback(self):
        self.flash.corrupt=True
        with self.assertRaises(RuntimeError):self.run_tx(self.setup_plan('CORE'))
        self.assertFalse((self.path/'before-install/readback.json').exists())
    def test_tail(self):
        for b in (self.w1[:-16],self.w1+b'\0'*16,self.w1[:-1]+bytes([self.w1[-1]^1])):
            with self.assertRaises(ValueError):inspect(b)

if __name__=='__main__':unittest.main()
