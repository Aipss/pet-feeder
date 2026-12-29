from pathlib import Path
import hashlib, re, zipfile, shutil, tempfile, subprocess
here=Path(__file__).resolve().parent
root=here.parents[1]
dist=root/'dist'
build=root/'firmware/petfeeder/build'
b=build/'deploy-DEMO-01-SENSE'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pack(d,target):
    files=sorted(p for p in d.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
    manifest=d/'SHA256SUMS'
    manifest.write_text(''.join(f'{sha(p)}  {p.relative_to(d).as_posix()}\n' for p in files))
    with zipfile.ZipFile(target,'w',8) as z:
        for p in files+[manifest]:z.writestr(zipfile.ZipInfo(p.relative_to(d).as_posix(),(2026,12,27,0,0,0)),p.read_bytes(),compress_type=8)
    print(target,sha(target))
def app(d):
    for name in ['app.py','data.py','report.py','verify.py','start.bat','start.ps1','requirements.txt']:
        shutil.copy(here/name,d/name)
    shutil.copytree(here/'web',d/'web')
    shutil.copy(root/'docs/demo01.md',d/'README.md')
    (d/'records').mkdir()
    (d/'records/README.txt').write_text('Local private recordings only. JPEG frames may contain personal images.')
    (d/'experiment.csv').write_text('record,conditions,target_g,hopper_initial_g,bowl_initial_g,loss_g,gain_g,difference_g,elapsed_s,notes\n')
    (d/'replay').mkdir()
    for k in '224214 225210 215939 220433 211530 211553'.split():
        p,=(root/'logs').glob('*-'+k+'-*.log')
        with (d/'replay'/p.name).open('w') as f:
            for line in p.read_text(errors='replace').splitlines():
                if not re.match(r'^(?:[0-9.]+ RX )?(?:I \(\d+\) (?:weighing: DATA |vision: frame=|uart_env: (?:ROOM|TANK)|peripheral_i2c: SSD1309 internal free=)|@R2 H05-B1-PWR-R3)',line):continue
                if re.search(r'(?i)passw|token|ssid|auth|secret|key=|challenge| TX ',line):continue
                print(line,file=f)
    import fallback
    fallback.create(d)
    pack(d,dist/'windows_demo/PetFeeder-DEMO-01.zip')
def fw(d):
    assert (b/'flash_args').read_text().split()=='--flash_mode dio --flash_freq 80m --flash_size 16MB 0x0 bootloader/bootloader.bin 0x10000 petfeeder.bin 0x9000 partition_table/partition-table.bin'.split()
    for name in ('bootloader/bootloader.bin','partition_table/partition-table.bin','petfeeder.bin'):
        shutil.copy(b/name,d)
        print(name,sha(b/name),(b/name).stat().st_size)
    print('ELF',sha(b/'petfeeder.elf'))
    assert (d/'partition-table.bin').read_bytes()==zipfile.ZipFile(dist/'windows_flash/F.zip').read('partition-table.bin')
    nm=next(Path.home().glob('.espressif/tools/xtensa-esp-elf/*/xtensa-esp-elf/bin/xtensa-esp-elf-nm'))
    symbols=subprocess.check_output([nm,'-C',b/'petfeeder.elf'],text=True)
    assert not re.search('servo::|feeding::|dispense::|bench::|onenet::|ledc_|nvs_set_blob|usb_serial_jtag_read_bytes',symbols)
    for sym in ['demo_start','demo_image','usb_serial_jtag_write_bytes','nvs_get_blob']:
        assert sym in symbols,sym
    for cfg in ['SSD1309','HX_RAW','HX_CAL','UART_ENVIRONMENT','BOARD_DEPLOY']:
        assert 'CONFIG_PETFEEDER_'+cfg+'=y' in (b/'sdkconfig').read_text()
    assert (build/'demo01-src/main/sense.cpp').read_bytes()==(here/'sense/sense.cpp').read_bytes()
    print('PASS F partition, offline sensor config, ELF symbol exclusions and TX, read-only calibration loader')
    shutil.copy(here/'sense/flash.ps1',d)
    (d/'README.md').write_text('DEMO-01-SENSE 独立候选，未经实机验证。仅 ESP32-S3 N16R8 原 F 分区。电池 B 与 MG996R 必须物理断开。仅核验用 .\\flash.ps1 -VerifyOnly 。后续人工部署需先保存旧包、确认设备及串口独占，在 IDF 5.5.4 PowerShell 用 .\\flash.ps1 -Flash -Port COM17 并人工确认。不会全擦或写入 NVS 分区。保留旧包用于恢复。无执行器控制。')
    pack(d,dist/'windows_flash/PetFeeder-DEMO-01-SENSE.zip')
if __name__=='__main__':
    for action in [app,fw]:
        with tempfile.TemporaryDirectory() as folder:action(Path(folder))
