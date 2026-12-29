"""Run from project root in IDF v5.5.4 after packaging both R3 profiles."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

for dry in (True, False):
    profile = "H05-B1-PWR-R3" + ("-DRY" if dry else "")
    build = Path("firmware/petfeeder/build/deploy-"+profile)
    elf = build/"petfeeder.elf"
    archive = Path("dist/windows_flash")/(profile+".zip")
    print(profile)
    with ZipFile(archive) as z:
        m = json.loads(z.read("manifest.json"))
        assert m["sealed"] == (not dry)
        assert "H05-B1-PWR-R3-DRY" in z.read("flash.ps1").decode()
        assert "'H05-B1-PWR-R3'" not in z.read("flash.ps1").decode()
        assert m["profile"] == "Deploy-SAFE-"+profile
        assert m["elf_sha256"] == sha256(elf.read_bytes()).hexdigest()
        assert m["features"] == ["BOARD_DEPLOY","HX_CAL","HX_RAW","SSD1309","UART_ENVIRONMENT"]
        assert z.read("power.py") == Path("tools/deploy/power_r3.py").read_bytes()
        assert z.read("r2_transport.py") == Path("tools/deploy/power.py").read_bytes()
        assert z.read("weight.py") == Path("tools/deploy/weight.py").read_bytes()
        assert z.read("README.md") == Path("docs/h05b1-r3.md").read_bytes()
        assert z.read("flash_args") == (build/"flash_args").read_bytes()
        sums = z.read("SHA256SUMS").decode().splitlines()
        assert len(sums) == len(z.namelist())-1
        for line in sums:
            digest, name = line.split()
            assert sha256(z.read(name)).hexdigest() == digest
        for entry in m["images"]:
            assert sha256(z.read(entry["file"])).hexdigest() == entry["sha256"]
        print(m)
    nm = subprocess.check_output(["xtensa-esp-elf-nm","-SC",elf],text=True)
    asm = subprocess.check_output(["xtensa-esp-elf-objdump","-dC",elf],text=True)
    assert not re.search(r"\b(ledc_\w+|petfeeder::(servo|dispense|feeding|onenet)::|usb_serial_jtag_vfs)",nm)
    for name in ("usb_serial_jtag_read_bytes","usb_serial_jtag_write_bytes","usb_serial_jtag_driver_install"):
        calls = re.findall(r"call\d+\s+\w+ <"+name+r">",asm)
        assert len(calls)==1, calls
        print(*calls)
    assert "usb_serial_jtag_sof_tick_hook" in nm
    blocks = [b for b in asm.split("\n\n") if re.match(r"\w+ <petfeeder::bench::",b)]
    tick, = [b for b in blocks if "::tick()>:" in b]
    assert tick.startswith("403") and "6000400c" in tick
    assert "60004004" in tick and "6000403c" in tick and "60004008" not in tick
    assert re.search(r"\bs32i(?:\.n)?\s+[^\n]+\n[^\n]+memw\s*\n[^\n]+l32i",tick)
    assert ("usb bench inject " in (build/"petfeeder.bin").read_bytes().decode("latin1")) == dry
    for line in tick.splitlines():
        if "call" in line:
            assert re.search(r"call\d+\s+403\w+ <(esp_timer_get_time|xPortEnterCriticalTimeout|vPortExitCritical)>",line),line
    enable = [l for b in blocks for l in b.splitlines() if "60004008" in l]
    assert bool(enable) != dry,enable
    Path("logs",profile+"-r3-asm.log").write_text("\n\n".join(blocks))
    print("GPIO W1TS references in bench",enable)
    for line in nm.splitlines():
        if re.search(r"bench::|usb_serial_jtag_sof_tick_hook|esp_timer_get_time|usb_serial_jtag_is_connected",line):
            print(line)
    print("PASS archive, feature locks, USB call sites, IRAM tick and B1 GPIO isolation")
