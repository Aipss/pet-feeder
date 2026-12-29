"""Only synthetic frames and a memory transport. Never touches COM ports."""
import io
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import client
from diagnostic import Frames,Session,pristine,loss,replay

example=Path(__file__).with_name("example-sim.log")
lines=[x+b"\n" for x in example.read_bytes().splitlines() if x]

class Port:
    def __init__(self,replies):
        self.replies=iter(replies)
        self.buffer=b""
        self.tx=[]
    @property
    def in_waiting(self):
        return len(self.buffer)
    def write(self,data):
        self.tx.append(data)
        if data!=b"\x03":
            self.buffer=next(self.replies)
        return len(data)
    def read(self,n):
        data,self.buffer=self.buffer[:n],self.buffer[n:]
        return data


def changed(line,**fields):
    parts=line.rstrip().split()
    for k,v in fields.items():
        idx,=[i for i,x in enumerate(parts) if x.startswith(k.encode()+b"=")]
        parts[idx]=f"{k}={v}".encode()
    return b" ".join(parts)+b"\n"


class Offline(unittest.TestCase):
    def test_defaults(self):
        with patch.object(client.sys,"argv",["client.py"]),patch.object(client,"hardware") as mock:
            client.main()
            mock.assert_not_called()
        self.assertFalse(client.MANIFEST["flash"])

    def test_pristine_history(self):
        data=b"".join(changed(x,tx_fail=26335,log_drop=26335) for x in lines[:2])
        stream=Frames()
        for b in data: list(stream.feed(bytes([b])))
        self.assertTrue(pristine(stream.last))
        self.assertEqual(stream.last["tx_fail_delta"],0)

    def test_unequal_or_control_loss(self):
        for k in ("lost","trunc","malformed","tx_fail","log_drop","invalid","missing","GPIO1","fault","config_ok","id"):
            p=Port([changed(lines[0],**{k:0 if k=="config_ok" else 1})])
            s=Session(p,io.BytesIO(),io.StringIO())
            with self.assertRaises(ValueError):
                s.run("once",reserve=self.fail)
            self.assertEqual(p.tx,[b"diag status\n"])

    def test_no_arm_on_new_loss(self):
        p=Port([lines[0],changed(lines[1],tx_fail=4,log_drop=4)])
        s=Session(p,io.BytesIO(),io.StringIO())
        with self.assertRaises(ValueError):
            s.run("once",reserve=self.fail)
        self.assertEqual(p.tx,[b"diag status\n"]*2)

    def test_no_go_on_loss_during_prompt(self):
        p=Port(lines[:3]+[changed(lines[3],tx_fail=4,log_drop=4)])
        used=[]
        with self.assertRaises(ValueError):
            Session(p,io.BytesIO(),io.StringIO()).run("once",lambda _:"ISOLATED 77",lambda:used.append(1))
        self.assertEqual(used,[1])
        self.assertEqual(p.tx[-1],b"\x03")
        self.assertFalse(any(b"GO" in x for x in p.tx))

    def test_stale_status(self):
        p=Port(lines[:1]*2)
        with self.assertRaises(ValueError):
            Session(p,io.BytesIO(),io.StringIO()).run("once",reserve=self.fail)
        self.assertEqual(p.tx,[b"diag status\n"]*2)

    def test_no_promote(self):
        d=replay(example)
        self.assertEqual(d["class"],"SHUTDOWN_UNCONFIRMED")
        self.assertEqual(d["observed_sequence"],"IMMEDIATE_LOW")
        self.assertTrue(d["complete_exchange"])
        self.assertFalse(d["digital_only"] or d["release"])

    def test_incomplete(self):
        f=Frames()
        for x in lines[:-1]: list(f.feed(x))
        list(f.feed(changed(lines[-1],lost=1)))
        self.assertFalse(f.final["complete_exchange"])
        self.assertTrue(loss(f.last))

    def test_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)
            (state/"installed.sha256").write_text(client.APP)
            self.assertRaises(ValueError,client.check_install,state,"once")
            (state/"ACT02-FLASH.used").touch()
            marker=client.check_install(state,"once")
            marker.touch(exist_ok=False)
            self.assertRaises(ValueError,client.check_install,state,"once")
            self.assertEqual(client.check_install(state,"stop"),marker)
            self.assertTrue(marker.exists())

if __name__=="__main__":
    unittest.main(verbosity=2)
