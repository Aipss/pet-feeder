"""Correct W1 provenance in new unregistered copies, leaving A's archive intact."""
import json,os,zipfile
from pathlib import Path
import switch as sw
os.umask(0o077)
kit=Path(__file__).resolve().parents[3].parents[1]/'logs/int01b-field/W2'
output=kit/'FINAL-R3'
for mode in ('CORE','FULL'):
    sw.ROOT=output/('INT01B-'+mode)
    m,app,sense=sw.package()
    archive=output/f'PetFeeder-INT01B-{mode}-PRIVATE-FINAL-R3.zip'
    with zipfile.ZipFile(archive) as z:
        assert z.read('app.bin')==app and z.read('sense.bin')==sense
    original=kit/'ACT06-R1-FINAL/redacted'/mode/'W2_IMAGE_HANDOFF.json'
    d=json.loads(original.read_bytes())
    b=d['before_deployment']
    assert d['status']=='UNREGISTERED' and not d['allowed_transitions']
    assert all(v is None for v in d['after_deployment'].values())
    assert b['app_sha256']==sw.sha(app) and b['candidate_bootloader_sha256']==m['build_bootloader_sha256']
    assert sw.sha(Path(b['release_zip']).read_bytes())==b['release_sha256']
    b['source_provenance'].update(windows_package=str(archive),windows_package_sha256=sw.sha(archive.read_bytes()))
    b['retained_bootloader_sha256']=sw.BOOT
    b['compatibility_basis'].update(expected_w1_prefix_sha256=sw.BOOT,observed_board_state=dict(
        evidence='W1-R1 verified.json fields confirmed by project coordinator. Recheck on Windows.',
        boot_source='H05-B1-PWR-R3',installed_bootloader_sha256=sw.BOOT,boot_length=22272,
        sense_sha256=sw.sha(sense),sense_bytes=len(sense),readback_range=[sw.OFF,sw.OFF+len(sense)],
        readback_equal=True,partition_sha256=sw.TABLE_SHA,nvs_unchanged_before_reset=True),
        conditions='Retain R3. Validate board, boot, layout, source and security on every switch. APP only. No ACT04 direction.')
    assert b['retained_boot_region_sha256'] is None
    dest=output/'handoff'/mode
    dest.mkdir(parents=True)
    sw.save(dest/'W2_IMAGE_HANDOFF.json',d)
with zipfile.ZipFile(output/'W2-R3-REDACTED.zip','x',zipfile.ZIP_DEFLATED) as z:
    for p in sorted((output/'handoff').glob('*/W2_IMAGE_HANDOFF.json')):
        z.write(p,str(p.relative_to(output/'handoff')))
