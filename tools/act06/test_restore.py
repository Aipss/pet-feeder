"""SIM ONLY. Usage: python -B test_restore.py EXTRACTED_KIT EXTRACTED_W1."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from zipfile import ZipFile

kit,wdir=map(Path,sys.argv[1:3])
sys.path[:0]=[str(kit.resolve()),str((wdir/'tools/d02').resolve())]
import restore as r
import registry as g
import review
import w1
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec

ACT='ACT04'
S='SENSE'
I='SENSE-IOT'
app=(kit/'app.bin').read_bytes()
sense=(kit/'sense.bin').read_bytes()
vault=kit.parent/'workstation'


class Fake:
    CHIP_NAME='ESP32-S3'
    secure_download_mode=False
    def __init__(self):
        self.mac=bytes(range(6))
        self.mem=bytearray(b'\xff'*r.FLASH)
        self.writes=self.resets=0
        self.put(0,(vault/ACT/'bootloader.bin').read_bytes())
        self.put(0x9000,(kit/'act.pt').read_bytes())
        self.put(r.OFF,app)
        self.put(0xa000,b'SIM-Hopper7-Bowl12')
    def put(self,pos,data):
        self.mem[pos:pos+len(data)]=data
    def read_flash(self,pos,n):
        return bytes(self.mem[pos:pos+n])
    def flash_md5sum(self,pos,n):
        return hashlib.md5(self.mem[pos:pos+n]).hexdigest()
    def read_mac(self):
        return self.mac
    def hard_reset(self):
        self.resets+=1
    def get_flash_encryption_enabled(self):
        return False
    get_secure_boot_enabled=get_flash_encryption_enabled
    def run_stub(self):
        return self
    def flash_set_parameters(self,n):
        assert n==r.FLASH
    def write_flash(self,stub,args):
        assert stub is self and not args.force and not args.erase_all and not args.encrypt
        assert args.flash_mode==args.flash_size==args.flash_freq=='keep'
        assert self.WRITE_FLASH_ATTEMPTS==1
        [(off,file)]=args.addr_filename
        assert off==r.OFF
        data=file.read()
        self.put(off,data+b'\xff'*(-len(data)%4096))
        self.writes+=1


def snapshot(d,e):
    d.mkdir()
    wrk={}
    for name in g.RELEASES:
        shutil.copy(vault/name,d/name)
        wrk['dist/windows_flash/'+name]=g.RELEASES[name]
    base='firmware/petfeeder/build/deploy-'
    for name,suffix,src in [('act.pt','partition_table/partition-table.bin','partition-table.bin'),
                            ('act.boot','bootloader/bootloader.bin','bootloader.bin')]:
        shutil.copy(vault/ACT/src,d/name)
        wrk[base+'act04/'+suffix]=r.sha((d/name).read_bytes())
    wrk[base+'act04/petfeeder.bin']=g.APP
    wrk[base+'DEMO-01-SENSE/petfeeder.bin']=g.SENSE
    r.save(d/'wrk.sha256',''.join(h+'  '+k+'\n' for k,h in wrk.items()).encode())
    with ZipFile(d/g.ACT_ZIP) as z:
        r.save(d/'board.py',z.read('board.py'))
    r.save(d/'app.bin',app)
    r.save(d/'installed.sha256',g.APP.encode())
    r.record(d/'device.json',dict(mac=e.mac.hex(),chip=e.CHIP_NAME,flash='16MB',port='COM17'))
    with contextlib.redirect_stdout(io.StringIO()):
        w1.snapshot(e,d,app)
    e.put(r.OFF,sense)
    r.record(d/'verified.json',dict(old=g.APP,sense=g.SENSE,nvs_unchanged_before_reset=True))


class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.state=self.root/ACT
        self.state.mkdir()
        r.save(self.state/'installed.sha256',g.APP.encode())
        r.save(self.state/'0.used',b'SIM used')
        r.save(self.state/'0.review',b'SIM record')
        self.w=self.root/'W1'
        self.e=Fake()
        self.audit=self.root/'audit'
        self.images=g.registry()
        snapshot(self.w,self.e)
        self.e.put(0xa000,b'SIM-W2-new-network-and-calibration')
    def go(self,src=S,dst=ACT,data=app,writer=None):
        return r.transact(self.e,writer or (lambda e,b:r.write_one(e,e,b)),self.images,
                          src,dst,data,self.w,self.state,self.audit,lambda _:None)
    def reject(self,pattern):
        with self.assertRaisesRegex(ValueError,pattern):
            self.go()
        self.assertEqual((self.e.writes,self.e.resets),(0,0))
    def test_actual_esptool_writer_on_simulated_stub(self):
        import esptool
        import ast
        import zlib
        # Reuse only the published W1 Fake class. No entry point or installation routine.
        tree=ast.parse((wdir/'tools/d02/test_w1.py').read_bytes())
        fake,=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Fake']
        ns=dict(zlib=zlib,hashlib=hashlib,BASE=r.OFF,SIZE=r.LIMIT)
        exec(compile(ast.Module(body=[fake],type_ignores=[]),'W1-Fake','exec'),ns)
        stub=ns['Fake']()
        # IDF's local 4.14 adds encrypted_write=False to the 4.9 fake API.
        begin=stub.flash_defl_begin
        def compatible_begin(n,c,a,encrypted_write=False):
            self.assertFalse(encrypted_write)
            return begin(n,c,a)
        stub.flash_defl_begin=compatible_begin
        finish=stub.flash_defl_finish
        stub.flash_defl_finish=lambda reboot,timeout=None:finish(reboot)
        with contextlib.redirect_stdout(io.StringIO()):
            r.write_one(esptool,stub,app)
        self.assertEqual(stub.writes,[(r.OFF,len(app))])
        self.assertEqual(stub.read_flash(r.OFF,len(app)),app)
        self.assertFalse(stub.reset)
    def test_recovery_tamper(self):
        tmp=self.root/'copy'
        shutil.copytree(kit,tmp)
        (tmp/'app.bin').write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'checksum'):
            r.verify(tmp)
    def test_invalid_w2_config(self):
        for k,v in [('nvs_compatibility','unknown'),('bootloader_compatibility','wrong'),
                    ('target_chip','esp32'),('flash_size',8192),('app_offset',0)]:
            with self.subTest(k=k),self.assertRaises(ValueError):
                g.validate(dict(self.images[S],**{k:v}),sense)
    def test_w1_unchanged(self):
        old={p.name:g.sha(p.read_bytes()) for p in self.w.iterdir()}
        self.go()
        self.assertEqual(old,{p.name:g.sha(p.read_bytes()) for p in self.w.iterdir()})

    def test_restore_preserves_w2_nvs_history(self):
        nvs=self.e.read_flash(0xa000,0x5000)
        prior=r.history(self.state)
        self.assertEqual(self.go(),'RESTORED')
        self.assertEqual((self.e.writes,self.e.resets),(1,1))
        self.assertEqual((self.audit/'previous.bin').read_bytes(),sense)
        self.assertEqual((self.audit/'flash-before.bin').stat().st_size,r.FLASH)
        self.assertEqual(nvs,self.e.read_flash(0xa000,0x5000))
        self.assertEqual(prior,r.history(self.state))
        result=r.load(self.audit/'reset-requested.json')
        self.assertEqual((result['motion'],result['preflight']),('HOLD','REQUIRED'))
    def test_reverse_shorter(self):
        self.e.put(r.OFF,app)
        self.assertEqual(self.go(ACT,S,sense),'RESTORED')
        self.assertEqual(self.e.read_flash(r.OFF,len(sense)),sense)
    def test_same(self):
        self.e.put(r.OFF,app)
        self.assertEqual(self.go(ACT,ACT),'ALREADY_TARGET')
        self.assertEqual(self.e.writes,0)
    def test_already_sense(self):
        self.assertEqual(self.go(ACT,S,sense),'ALREADY_TARGET')
        self.assertEqual(self.e.writes,0)
    def test_wrong_chip_id(self):
        self.e.mac=b'xxxxxx'
        self.reject('wrong chip')
    def test_chip_flash(self):
        self.e.CHIP_NAME='wrong'
        with self.assertRaises(ValueError):
            r.open_checked(None,self.e,self.e.mac.hex())
        self.e.CHIP_NAME='ESP32-S3'
        with self.assertRaisesRegex(ValueError,'flash'):
            r.open_checked(type('Mock',(),{'detect_flash_size':lambda e:'8MB'}),self.e,self.e.mac.hex())
    def test_partition(self):
        self.e.mem[0x9001]^=1
        self.reject('partition')
    def test_boot(self):
        self.e.mem[1]^=1
        self.reject('bootloader')
    def test_forged_version(self):
        self.e.mem[r.OFF+800]^=1
        self.reject('hash')
    def test_bad_size(self):
        self.images[S]['app_size']-=4
        self.reject('length')
    def test_bad_flash_config(self):
        self.images[ACT]['flash_mode']='qio'
        self.reject('configuration')
    def test_bad_backup(self):
        (self.w/'factory.bin').write_bytes(app)
        self.reject('checksum')
    def test_missing_w1_file(self):
        (self.w/'nvs.bin').rename(self.root/'removed')
        self.reject('missing')
    def test_missing_w1_receipt(self):
        (self.w/'installed.sha256').rename(self.root/'removed')
        self.reject('missing')
    def test_missing_local_receipt(self):
        (self.state/'installed.sha256').rename(self.root/'removed')
        with self.assertRaises(FileNotFoundError):
            self.go()
        self.assertEqual(self.e.writes,0)
    def test_failed_w1(self):
        (self.w/'verified.json').write_text('{}')
        self.reject('completion')
    def test_interrupted_no_retry(self):
        def interrupt(e,data):
            e.writes+=1
            e.put(r.OFF,data[:100])
            raise IOError('interrupted')
        with self.assertRaises(IOError):
            self.go(writer=interrupt)
        self.assertEqual((self.e.writes,self.e.resets),(1,0))
        self.assertFalse((self.audit/'readback.json').exists())
    def test_bad_readback(self):
        with self.assertRaisesRegex(ValueError,'readback'):
            self.go(writer=lambda e,b:e.put(r.OFF,b[:120]))
        self.assertEqual(self.e.resets,0)
        self.assertFalse((self.audit/'readback.json').exists())
    def test_nvs_change_during_write(self):
        def corrupt(e,b):
            r.write_one(e,e,b)
            e.mem[0xa040]^=1
        with self.assertRaisesRegex(ValueError,'non-target'):
            self.go(writer=corrupt)
        self.assertEqual(self.e.resets,0)
    def test_unregistered(self):
        for pair in [(S,I),(I,ACT),(ACT,I),(I,I),('ANY',ACT)]:
            with self.assertRaises(ValueError):
                r.plan(self.images,*pair)
    def test_unauthorized_edge(self):
        self.images[ACT]['allowed_transitions']=[]
        with self.assertRaisesRegex(ValueError,'transition'):
            self.go(ACT,S,sense)
    def test_sim_w1_w2_w3(self):
        # Synthetic fixture. W2 is a separate operation, outside W3 transitions.
        tree=self.root/'fixture'
        tree.mkdir()
        for f in ('partition_table','bootloader'):
            (tree/f).mkdir()
        shutil.copy(vault/ACT/'bootloader.bin',tree/'bootloader/bootloader.bin')
        shutil.copy(kit/'act.pt',tree/'partition_table/partition-table.bin')
        shutil.copy(vault/ACT/'sdkconfig',tree/'sdkconfig')
        (tree/'petfeeder.elf').write_bytes(b'SIMULATION')
        body=bytearray(sense[:-32])
        body[176:208]=hashlib.sha256(b'SIMULATION').digest()
        data=bytes(body)+hashlib.sha256(body).digest()
        (tree/'petfeeder.bin').write_bytes(data)
        archive=tree/'SIMULATION.zip'
        with ZipFile(archive,'x') as z:
            for file in tree.rglob('*.bin'):
                z.write(file,file.name)
        item=g.entry(I,'SIMULATION',r.sha(data),len(data),archive.name,'sense-iot.bin',[ACT])
        item.update(elf_sha256=r.sha(b'SIMULATION'),release_sha256=r.sha(archive.read_bytes()),
                    sdkconfig_sha256=r.sha((tree/'sdkconfig').read_bytes()),nvs_startup_review='COMPATIBLE')
        self.images[I]=g.register_iot(item,archive,tree)
        self.images[ACT]['allowed_transitions'].append(I)
        self.e.put(r.OFF,data)
        self.e.put(0xa000,b'SIM W2')
        self.go(I,ACT)
        self.audit=self.root/'reverse'
        self.go(ACT,I,data)
        self.assertEqual(self.e.read_flash(0xa000,6),b'SIM W2')
        self.assertEqual(self.e.writes,2)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.m=review.manifest()
        self.field=r.load(kit/'field.json')
        self.req=review.read(next(vault.glob('2026*.zip')))
    def request(self,boot,name='request.zip'):
        self.req['status']['boot']=boot
        with ZipFile(self.root/name,'x') as z:
            z.writestr('request.json',json.dumps(self.req))
        return self.root/name
    def test_stale_requests(self):
        old=self.request(self.m['retired_boots'][0])
        new=self.request(123,'new.zip')
        for path in (old,self.request(456,'other.zip')):
            report=review.report(path,new,self.m,self.field)
            self.assertEqual(report['request'],'EXPIRED')
            self.assertEqual(report['permit'],'NOT_ISSUED')
            self.assertFalse(report['request_format_ready'])
    def test_observed_motion_without_voltage(self):
        path=self.request(123)
        out=review.report(path,path,self.m,self.field,observation={'motion':'YES','rail':'UNKNOWN'})
        r.record(self.root/'record.json',out)
        self.assertEqual(out['dynamic_electrical'],'INCOMPLETE')
        self.assertEqual(out['motion'],'YES')
        self.assertEqual(out['permit'],'NOT_ISSUED')
        self.assertEqual(out['next_action'],'HOLD')
        self.assertIsNone(out['field']['R28_ohm'])
        self.assertTrue(out['request_format_ready'])
    def test_sim_signature_and_boot(self):
        key=ec.generate_private_key(ec.SECP256R1())
        self.m['public_der']=key.public_key().public_bytes(serialization.Encoding.DER,
                             serialization.PublicFormat.SubjectPublicKeyInfo).hex()
        rec=hashlib.sha256(b'SIM').digest()
        evidence=review.pcb.evidence(rec)
        msg=b'ACT04'+(123).to_bytes(4,'little')+bytes.fromhex(self.m['elf'])+evidence
        sig=key.sign(msg,ec.ECDSA(hashes.SHA256()))
        ticket=dict(app=g.APP,supply=review.pcb.POWER,boot=123,record=rec.hex(),permit=(evidence+sig).hex())
        for boot,expected in [(123,'ISSUED'),(124,'EXPIRED')]:
            path=self.request(boot,str(boot)+'.zip')
            self.assertEqual(review.report(path,path,self.m,self.field,ticket)['permit'],expected)
    def test_voltage_warning(self):
        path=self.request(789)
        x=review.report(path,path,self.m,self.field,observation={'motion':'YES','peak_v':6})
        self.assertEqual(x['dynamic_electrical'],'ABNORMAL')
        self.assertEqual(x['next_action'],'HOLD')
    def test_used_rejected(self):
        self.req['status']['used']=1
        path=self.request(789)
        x=review.report(path,path,self.m,self.field,decision='REJECTED')
        self.assertEqual((x['permit'],x['approval'],x['next_action']),('USED','REJECTED','HOLD'))


if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]],verbosity=2)
