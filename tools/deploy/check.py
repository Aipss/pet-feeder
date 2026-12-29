"""Run from the repository root after packaging all profiles."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

fw = Path("firmware/petfeeder")
src = " ".join((fw/"main/uart_probe.cpp").read_text().split())
assert "uart_set_pin(uart, UART_PIN_NO_CHANGE, rx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE)" in src
assert "uart_write" not in src and "uart_driver_install(uart, 1024, 0, 0, nullptr" in src
for profile in ("ABCDEF" if Path("dist/windows_flash/F.zip").exists() else "ABCDE" if Path("dist/windows_flash/E.zip").exists() else "ABCD" if Path("dist/windows_flash/D.zip").exists() else "ABC"):
    build = fw/"build"/f"deploy-{profile}"
    if profile == "D":
        build = fw/"build"/"h03c-dashboard-D"
    with ZipFile(f"dist/windows_flash/{profile}.zip") as z:
        assert all(Path(n).name == n and "\\" not in n for n in z.namelist())
        m = json.loads(z.read("manifest.json"))
        assert m["profile"] == "Deploy-SAFE-"+profile
        assert m["elf_sha256"] == hashlib.sha256((build/"petfeeder.elf").read_bytes()).hexdigest()
        if profile == "F":
            assert sorted(m["features"]) == ["BOARD_DEPLOY", "HX_CAL", "HX_RAW", "SSD1309", "UART_ENVIRONMENT"]
            assert z.read("weight.py") == Path("tools/deploy/weight.py").read_bytes()
            assert z.read("README.md") == Path("docs/h04b.md").read_bytes()
        if profile == "E":
            assert sorted(m["features"]) == ["BOARD_DEPLOY", "HX_RAW", "SSD1309", "UART_ENVIRONMENT"]
        if profile == "D":
            assert sorted(m["features"]) == ["BOARD_DEPLOY", "SSD1309", "UART_ENVIRONMENT"]
        assert z.read("flash_args") == (build/"flash_args").read_bytes()
        lines = z.read("windows_args.txt").decode().splitlines()
        original = z.read("flash_args").decode().splitlines()
        assert lines[0] == original[0] and len(lines) == len(original)
        for raw, converted in zip(original[1:], lines[1:]):
            offset, path = raw.split()
            name = Path(path).name
            assert converted == f"{offset} {name}" and z.read(name) == (build/path).read_bytes()
        sums = z.read("SHA256SUMS").decode().splitlines()
        assert len(sums) == len(z.namelist()) - 1
        for line in sums:
            digest, name = line.split()
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        print(profile, m["features"], m["elf_sha256"], "OK")
