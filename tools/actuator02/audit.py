"""Read-only static checks on the exact sealed ELF and prior release."""
from pathlib import Path
import sys,subprocess,re,hashlib
sys.path.insert(0,str(Path(__file__).parent/'windows'))
from deploy import APP,PART,PREVIOUS,digest
root=Path('firmware/petfeeder')
base=root/'build'
old=base/'deploy-H05-B1-PWR-R3'
image=base/'deploy-ACT02-GPIO-DIAG'
src=base/'act02a-diag'
usb=(src/'components/servo/usb_r2.cpp').read_text()
regs=(src/'components/servo/gpio_diag.hpp').read_text()
hx=(src/'components/hx711/weighing_task.cpp').read_text()
guard=(src/'components/servo/power_control.hpp').read_text()
def run(*args):
    return subprocess.check_output(args,text=True)
def sections(d):
    raw=run('xtensa-esp-elf-objdump','-dC',d/'petfeeder.elf')
    return [s for s in re.split(r'(?m)(?=^[0-9a-f]+ <)',raw)
            if re.search(r'petfeeder::bench|9petfeeder5bench',s.partition('\n')[0])]
def one(blocks,name):
    b,=[s for s in blocks if name in s.partition('\n')[0]]
    return b
def opcodes(s):
    return re.findall(r'(?m)^\w+:\s+[a-f0-9]+\s+([.\w]+)',s)
def shutdown(s):
    m=re.search(r'\bs32i(?:\.n)?\s+[^\n]+\n[^\n]+memw\s*\n[^\n]+l32i[^\n]*\n[^\n]+memw\s*\n[^\n]+l32i[^\n]*',s)
    assert m and all(reg in s[:m.end()] for reg in ("6000400c","6000403c","60004004"))
    return m
for d,f,expected in [(old,'petfeeder.bin',PREVIOUS),(image,'petfeeder.bin',APP),
    (image,'petfeeder.elf','d082d739bb9a19a2ed217e4548b53cc0cefa3d98b215e3c68ee73abc639dd20f'),
    (old,'partition_table/partition-table.bin',PART),(image,'partition_table/partition-table.bin',PART)]:
    assert digest(d/f)==expected
    print('verified',d.name,f,expected)
assert (image/'petfeeder.bin').stat().st_size==2980736
assert (src/'dependencies.lock').read_bytes()==(root/'dependencies.lock').read_bytes()
cfg=(image/'sdkconfig').read_text()
for k in ('PF_R3_DIAG','PF_R2_USB','PETFEEDER_SSD1309','PETFEEDER_HX_CAL','PETFEEDER_UART_ENVIRONMENT',
          'PETFEEDER_BOARD_DEPLOY','ESP_CONSOLE_SECONDARY_NONE','ESP_MAIN_TASK_AFFINITY_CPU0'):
    assert 'CONFIG_'+k+'=y' in cfg
for k in ('PETFEEDER_FEEDING','PETFEEDER_SERVO','PETFEEDER_DISPENSE','PETFEEDER_NETWORK','PETFEEDER_ONENET','PM_ENABLE','PF_R2_DRY'):
    assert 'CONFIG_'+k+'=y' not in cfg
assert 'CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ=240' in cfg and 'CONFIG_FREERTOS_HZ=100' in cfg
assert 'const auto r = diagnostic(line,true);' in usb and 'NVS_READONLY' in hx and 'NVS_READWRITE' not in hx
requests=(src/'components/servo/requests.hpp').read_text()
assert 'diag arm B_REMOVED SERVO_REMOVED' in requests and 'servo power on' not in requests
assert 'trace.pending()'  in guard and 'previous || trace.samples || r.value != 100' in guard
assert 'pin_bit_mask = BIT64(sense)' in usb and 'cfg.pull_down_en = GPIO_PULLDOWN_ENABLE' in usb
assert '!(oe & BIT(2))' in regs and '&& gpio2()' in regs
names=run('xtensa-esp-elf-nm','-SC',image/'petfeeder.elf')
for sym in ('ledc_timer_config','ledc_channel_config','ledc_update_duty','nvs_set_blob','nvs_flash_erase',
            'petfeeder::feeding::','petfeeder::dispense::','petfeeder::servo::'):
    assert sym not in names,sym
assert 'nvs_get_blob' in names and 'petfeeder::vision::' in names
assert re.search(r'3fc\w+ 00000078 \w .*::burst$',names,re.M)
print("PASS ACT02 isolated decoder; GPIO2 input PD/OE checks; no active LEDC/feed/servo/NVS calibration writer symbols")
sections_now=sections(image)
tick=one(sections_now,'::tick()>:')
link=one(sections_now,'4linkEbx')
after=one(sections_now,'Pins5after')
for s in (tick,link):
    m=shutdown(s)
    assert 'rsr.ccount' not in s and 'Pins5after' in s
    print(s.partition('\n')[0],s[m.start()-65:m.end()])
assert tick.startswith('403') and after.startswith('403') and '60004008' not in tick
assert '60004008' in ''.join(sections_now)
print('W1TS remains in linked guard. Only isolated handshake can request one 100 ms GPIO1 pulse.')
orig=one(sections(old),'::tick()>:')
print('tick same opcode prefix?',opcodes(tick[:shutdown(tick).end()])==opcodes(orig[:shutdown(orig).end()]))
print('tick prefix instruction count',len(opcodes(tick[:shutdown(tick).end()])))
end=tick.index("Pins5after")
print('tick retry -> after',tick[end-620:end+20])
assert re.search(r'rsr.ccount memw l32i(?:.n)? memw l32i(?:.n)? rsr.ccount',' '.join(opcodes(after)))
print('IRAM after',after.splitlines()[:2])
print('PASS static only. GPIO1 rail, short sequence timings, USB performance and physical pads NOT TESTED.')
