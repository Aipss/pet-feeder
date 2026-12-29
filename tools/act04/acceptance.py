"""Local loopback of the packaged receiver against emitted C++ frames. No serial driver."""
from pathlib import Path
import tempfile,zipfile,sys,subprocess
archive=Path("dist/windows_flash/PetFeeder-ACT04-SERVO-HOLD.zip")
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(archive) as z:z.extractall(tmp)
    sys.path.insert(0,tmp)
    import bench as b,board
    from unittest.mock import patch
    import shutil
    src=Path("firmware/petfeeder/build/deploy-act03")
    assert board.digest(src/"2/petfeeder.bin")==board.PREVIOUS
    for major in (4,5):
        for wrong in (-1,0,1):
            with tempfile.TemporaryDirectory() as work:
                calls=[]
                def runner(cmd,**kwargs):
                    i=len(calls)
                    calls.append(cmd)
                    if i<2:
                        if wrong==i: Path(cmd[-1]).write_bytes(b"bad")
                        else: shutil.copyfile(src/("2/petfeeder.bin" if i else "partition_table/partition-table.bin"),cmd[-1])
                    else:assert cmd[-2]=="0x10000" and board.digest(Path(cmd[-1]))==board.APP
                with patch.object(board.time,"sleep"):
                    try:board.deploy(major,Path(work),board.BOARD,lambda x:None,runner)
                    except ValueError:assert wrong>=0
                assert len(calls)==(3 if wrong<0 else wrong+1)
    print("PASS six mock deployments")
    lines=[x+b'\n' for x in (Path(tmp)/"example.log").read_bytes().splitlines() if x]
    class Fake:
        in_waiting=0
        def __init__(self,stop=True):
            self.q=b""
            self.sent=[]
            self.stop=stop
        def write(self,x):
            self.sent.append(x)
            if x==b'\x03':
                if self.stop:self.q=lines[-1]
            elif x.startswith(b'D beat'):
                if x.endswith(b' 3\n'):self.q=lines[3]
            else:self.q=lines[len(self.sent)-1]
            return len(x)
        def read(self,n):
            a,self.q=self.q[:n],self.q[n:]
            if not a:b.time.sleep(.002)
            return a
    for stop in [True,False]:
        with tempfile.TemporaryDirectory() as folder,patch.object(b.secrets,"randbelow",return_value=41):
            port=Fake(stop)
            link=b.Link(port,Path(folder))
            try:
                d=link.run("neutral",Path(folder)/"used",1500,ask=lambda _:"GO 77")
                assert stop and d["exchange"] and d["digital_samples_ok"]
            except TimeoutError:
                assert not stop and link.go=="ACK"
            assert port.sent.count(b"D GO 77 42\n")==port.sent.count(b'\x03')==1
            print("PASS mock exchange stop ack",stop)
