"""Run from the project root in the exported IDF environment."""
import hashlib
from pathlib import Path
import re
import subprocess

base=Path('firmware/petfeeder/build')
out=Path('logs/actuator01')
def dump(tool,*args):
    return subprocess.check_output(['xtensa-esp-elf-'+tool,*args],text=True)
def asm(d):
    return re.split(r'(?m)(?=^[0-9a-f]+ <)',dump('objdump','-dC',d/'petfeeder.elf'))
def function(blocks,name):
    matches=[s for s in blocks if name in s.split('\n',1)[0]]
    assert len(matches)==1,(name,len(matches))
    return matches[0]
def instructions(block):
    return re.findall(r'(?m)^\w+:\s+[0-9a-f]+\s+([.\w]+)',block)
def ordered(s):
    return re.search(r'\bs32i(?:\.n)?\s+[^\n]+\n[^\n]+memw\s*\n[^\n]+l32i[^\n]*\n[^\n]+memw\s*\n[^\n]+l32i',s)

old=base/'deploy-H05-B1-PWR-R3'
old_tick=function(asm(old),'::tick()>:')
for name in ('GPIO-DIAG','PWM-HOLD'):
    d=base/('deploy-ACT01-'+name)
    cfg=(d/'sdkconfig').read_text()
    for key in ('PF_R3_DIAG','PF_R2_USB','PETFEEDER_SSD1309','PETFEEDER_HX_CAL',
                'PETFEEDER_HX_RAW','PETFEEDER_UART_ENVIRONMENT','PETFEEDER_BOARD_DEPLOY'):
        assert 'CONFIG_'+key+'=y' in cfg
    for key in ('PETFEEDER_SERVO','PETFEEDER_DISPENSE','PETFEEDER_FEEDING','PETFEEDER_NETWORK','PF_R2_DRY','PM_ENABLE'):
        assert 'CONFIG_'+key+'=y' not in cfg
    part='partition_table/partition-table.bin'
    assert (d/part).read_bytes()==(old/part).read_bytes()
    for f in ('petfeeder.bin','petfeeder.elf',part,'bootloader/bootloader.bin'):
        data=(d/f).read_bytes()
        print(name,f,len(data),hashlib.sha256(data).hexdigest())
    symbols=dump('nm','-SC',d/'petfeeder.elf')
    assert 'nvs_set_blob' not in symbols and 'petfeeder::vision::' in symbols
    blocks=asm(d)
    tick=function(blocks,'::tick()>:')
    assert tick.startswith('403') and '6000400c' in tick and '60004008' not in tick
    assert not re.search(r'call\w*\s+42[0-9a-f]{6}',tick)
    relevant=[s for s in blocks if re.search(r'petfeeder::bench|9petfeeder5bench',s.split('\n',1)[0])]
    (out/(name+'.asm')).write_text(''.join(relevant))
    print('IRAM',tick.splitlines()[:2])
    if name=='GPIO-DIAG':
        after=function(blocks,'Pins5after')
        rx=function(blocks,'4linkEbx')
        assert 'ledc_timer_config' not in symbols and 'ledc_update_duty' not in symbols
        assert re.search(r'3fc\w+ 00000058 \w .*::burst$',symbols,re.M)
        for s in (tick,rx):
            assert all(reg in s for reg in ('6000400c','6000403c','60004004'))
            assert ordered(s) and 'Pins5after' in s and 'rsr.ccount' not in s
            m=ordered(s)
            print(s.splitlines()[0],s[m.start()-80:m.end()+24])
        assert after.startswith('403') and re.search(r'rsr.ccount\s+memw l32i(?:.n)? memw l32i(?:.n)? rsr.ccount',' '.join(instructions(after)))
        print('IRAM burst',after.splitlines()[:2])
        pos=tick.index('Pins5after')
        print('retry branch',tick[pos-630:pos+25])
        prefix=lambda b: instructions(b[:ordered(b).end()])
        print('tick opcode prefix through first pair vs sealed R3',len(prefix(tick)),len(prefix(old_tick)),prefix(tick)==prefix(old_tick))
    else:
        assert 'CONFIG_LEDC_CTRL_FUNC_IN_IRAM=y' in cfg
        assert all(s in symbols for s in ('ledc_timer_config','ledc_set_duty_with_hpoint','ledc_timer_resume'))
        assert all(re.search('403[0-9a-f]+ .* T '+s+'$',symbols,re.M) for s in ('ledc_stop','ledc_update_duty'))
        assert ordered(tick)
    print('PASS',name,'static inspection only')
