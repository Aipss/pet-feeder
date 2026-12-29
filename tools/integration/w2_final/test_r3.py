"""Test the extracted FINAL-R3 code with authentic binaries and synthetic Flash, no port."""
import csv, io, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
os.umask(0o077)
root=Path(__file__).resolve().parents[3]
project=root.parents[1]
kits=project/'logs/int01b-field/W2/FINAL-R3'
build=project/'firmware/petfeeder/build'
sys.path[:0]=[str(kits/'INT01B-CORE'),str(root/'tools/integration')]
import switch as sw
from w2_test import Flash, S1, V4, frame, parsed
import logs

def fixture():
    return dict(boot_source='H05-B1-PWR-R3',boot_length=22272,
        boot_sha256='15c58e07fe33f0fc478f3589fc2003ae07a7f6ee7e3f3507590498a54d62b43a',
        partition_sha256='0081ad9f402785199ae371371d9492ac61c9f77a9520280ad4135309bcaaae2e',
        old='18f0d567c646fb0168db831c619a0cf7696080fdc0b597b2878bb0b1cd0d1d40',
        sense='dd22bd2d53b5c74630bc940d32881ec206f2ba475101e1fe6d5f7dbca92a4c65',
        length=2955632,offset='0x10000',end_exclusive='0x2E1970',
        nvs_unchanged_before_reset=True,readback_equal=True)

class TestR3(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=kits)
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.original=self.base/'verified.json'
        self.original.write_text(json.dumps(fixture()))
        self.boot=(build/'deploy-H05-B1-PWR-R3/bootloader/bootloader.bin').read_bytes()
        self.table=(build/'deploy-DEMO-01-SENSE/partition_table/partition-table.bin').read_bytes()
        self.images={'SENSE':(build/'deploy-DEMO-01-SENSE/petfeeder.bin').read_bytes()}
        for mode in ['FULL','CORE']:
            z=kits/f'PetFeeder-INT01B-{mode}-PRIVATE-FINAL-R3.zip'
            self.assertEqual(sw.sha(z.read_bytes()),z.with_suffix('.zip.sha256').read_text().split()[0])
            with zipfile.ZipFile(z) as archive:
                self.assertEqual(archive.read('switch.py'),Path(sw.__file__).read_bytes())
                self.assertEqual(archive.read('switch.py'),Path(__file__).with_name('switch.py').read_bytes())
                archive.extractall(self.base/mode)
            self.images[mode]=(self.base/mode/'app.bin').read_bytes()
        self.flash=Flash(self.images['SENSE'],self.boot,self.table)
        self.flash.data[0xa000:0xf000]=b'Z'*20480
        sw.ROOT=self.base/'CORE'

    def run_route(self,src,dst):
        sw.ROOT=self.base/(src if dst=='SENSE' else dst)
        plan=sw.plan(src,dst=='SENSE',self.original)
        return sw.execute(Flash,self.flash,plan,lambda prompt:None,0)

    def test_all_five_routes(self):
        visited=set()
        fixed=bytes(self.flash.data[:sw.OFF])
        for src,dst in [('SENSE','FULL'),('FULL','CORE'),('CORE','SENSE'),
                        ('SENSE','CORE'),('CORE','SENSE'),('SENSE','FULL'),('FULL','SENSE')]:
            folder=self.run_route(src,dst)
            r=json.loads((folder/'readback.json').read_bytes())
            self.assertEqual(r['installed_bootloader_sha256'],fixture()['boot_sha256'])
            self.assertNotEqual(r['installed_bootloader_sha256'],r['build_bootloader_sha256'])
            self.assertEqual(r['source_app_sha256'],sw.sha(self.images[src]))
            self.assertEqual(r['readback_sha256'],sw.sha(self.images[dst]))
            self.assertEqual(r['end_exclusive'],sw.OFF+len(self.images[dst]))
            self.assertEqual((folder/'source-app.bin').read_bytes(),self.images[src])
            self.assertEqual(bytes(self.flash.data[:sw.OFF]),fixed)
            self.assertEqual(self.flash.read_flash(sw.OFF,len(self.images[dst])),self.images[dst])
            visited.add((src,dst))
        self.assertEqual(visited,sw.ROUTES)
        self.assertEqual(self.flash.writes,7)

    def test_refuse_wrong_loader(self):
        for version in ['act04','DEMO-01-SENSE']:
            wrong=(build/f'deploy-{version}/bootloader/bootloader.bin').read_bytes()
            self.flash=Flash(self.images['SENSE'],wrong,self.table)
            with self.assertRaisesRegex(RuntimeError,'R3 bootloader'):self.run_route('SENSE','FULL')
            self.assertEqual(self.flash.writes,0)

    def test_unknown_source_and_partition(self):
        for addr in [0,sw.TABLE,sw.TABLE+3600,sw.OFF,0x2e196f]:
            self.flash.data[addr]^=1
            with self.assertRaises(RuntimeError):self.run_route('SENSE','CORE')
            self.flash.data[addr]^=1
        with self.assertRaises(RuntimeError):self.run_route('FULL','CORE')
        with self.assertRaises(RuntimeError):self.run_route('CORE','FULL')
        self.assertEqual(self.flash.writes,0)

    def test_receipt(self):
        for key in fixture():
            for bad in (None,'wrong'):
                with self.assertRaises((RuntimeError,ValueError)):
                    sw.receipt(json.dumps(dict(fixture(),**{key:bad})).encode())
        self.assertEqual(self.flash.writes,0)

    def test_post_failure(self):
        self.flash.corrupt=True
        with self.assertRaisesRegex(RuntimeError,'readback'):self.run_route('SENSE','FULL')
        self.assertEqual(self.flash.writes,1)
        self.assertFalse(list(sw.ROOT.glob('W2-*/readback.json')))

    def test_startup(self):
        folder=self.run_route('SENSE','FULL')
        raw=('BOOT TEST\n'+'\n'.join([S1,V4,frame(3200),frame(3600),frame(4000)])+'\n').encode()
        with patch.object(logs,'capture',return_value=[raw]):
            sw.capture(120,True)
        cap,=folder.glob('capture-*')
        self.assertEqual((cap/'monitor.log').read_bytes(),raw)
        r=json.loads((cap/'ACT06-R1-installed.json').read_bytes())
        self.assertTrue(r['platform_ack_observed'] and r['online_observed'])
        self.assertEqual(r['stable_pairs'],3)
        rows=parsed(S1,frame(),frame(1400),frame(1800))
        self.assertIsNone(sw.summary(rows,'CORE')['behavior_events'])
        for row in rows[1:]:row['rv']=0
        with self.assertRaises(RuntimeError):sw.summary(rows,'CORE')

    def test_w1_baseline(self):
        p=project/'field/W1/raw/FIELD_20261230_051705_7e5c38.zip'
        self.assertEqual(sw.sha(p.read_bytes()),'724478837342e3d92362978102d1cc8dde7e47a434843aa3a3f89801cce287f2')
        with zipfile.ZipFile(p) as z:
            rows=list(csv.DictReader(io.StringIO(z.read('pairs.csv').decode('utf-8-sig'))))
            self.assertEqual(sum(n.lower().endswith(('.jpg','.jpeg')) for n in z.namelist()),372)
        self.assertEqual(len(rows),1866)
        self.assertTrue(all((x['hrev'],x['brev'],x['vv'],x['pin1'],x['pin2'])==('7','12','1','0','0') for x in rows))
        self.assertEqual([sum(x[k]=='True' for x in rows) for k in ('valid','stable')],[1859,1762])
        self.assertEqual([sum(x[k+'v']=='1' and 0<=int(x['ms'])-int(x[k+'ms'])<3500 for x in rows)
                         for k in ('r','t')],[1860,1860])

if __name__=='__main__':unittest.main()
