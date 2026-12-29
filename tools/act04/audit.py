import re,subprocess,hashlib
from pathlib import Path
b=Path("firmware/petfeeder/build/deploy-act04")
for profile in (3,):
    elf=b/"petfeeder.elf"
    print(profile,hashlib.sha256(elf.read_bytes()).hexdigest())
    def dump(*args):
        return subprocess.check_output(["xtensa-esp-elf-objdump","-dC",*args,elf],text=True)
    blocks=re.split(r'(?m)(?=^[0-9a-f]+ <)',dump())
    bench=[s for s in blocks if 'petfeeder::bench::' in s.partition('\n')[0]]
    def code(n):
        x,=[s for s in bench if '::'+n+'(' in s.partition('\n')[0]]
        return x
    cut=code("cut")
    assert all(code(n).startswith("403") for n in ("cut","check","tick"))
    print(code("authorized"))
    assert "released" in code("authorized")
    assert re.search(r"(?m)^403[0-9a-f]+ <__wrap_esp_panic_handler>:", "\n".join(blocks))
    assert ("60004008" in code("dispatch"))==(profile!=1)
    assert all(x in cut for x in ("6000400c","6000403c","60004004","rsr.ccount"))
    print(cut[:cut.index("bany")+100])
    addr=int(re.search(r'bany\s+[^\n]*?([0-9a-f]{8}) <',cut).group(1),16)
    retry=dump("--start-address="+hex(addr),"--stop-address="+hex(addr+14))
    print(retry)
    assert 's32i' in retry and retry.index('s32i')<retry.index('call')
    print([x for x in cut.splitlines() if "ccount" in x])
    syms=subprocess.check_output(["xtensa-esp-elf-nm","-SC",elf],text=True)
    for sym in ["nvs_flash_erase","nvs_set_blob","petfeeder::feeding::","petfeeder::dispense::"]:
        assert sym not in syms
    for sym in ["mbedtls_pk_verify","__wrap_esp_panic_handler","petfeeder::hx711::","ledc_update_duty","act02_capture_begin","act02_capture_end","mcpwm_capture_default_isr"]:
        assert (sym in syms)==(profile!=2)
    assert 'nvs_get_blob' in syms and 'petfeeder::vision::' in syms
    print("PASS",profile,"EN W1TS dispatch",profile!=1,"wave",profile!=2)
    if profile!=2:
        cb,=[s for s in blocks if '::edge(' in s.partition('\n')[0]]
        assert cb.startswith('403') and 'fenced' in cb and 'fence_us' in cb
        print('\n'.join(l for l in cb.splitlines() if any(k in l for k in ('falls','fenced','fence_us','60004','esp_timer_get_time'))))
