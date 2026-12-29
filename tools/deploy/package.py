"""Package existing ESP-IDF binaries for a Windows ESP-IDF terminal."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import zipfile

SCRIPT = Path(__file__).with_name("flash.ps1")
NAMES = {"0x0": "bootloader.bin", "0x9000": "partition-table.bin", "0x10000": "petfeeder.bin"}
LIMITS = {"0x0": 0x9000, "0x9000": 0x1000, "0x10000": 0x7D0000}


def package(build, destination):
    lines = (build / "flash_args").read_text().splitlines()
    flags = dict(zip(*[iter(shlex.split(lines[0]))] * 2))
    if flags != {"--flash_mode": "dio", "--flash_freq": "80m", "--flash_size": "16MB"}:
        raise ValueError("Unexpected flash settings")
    images = {}
    manifest = {"chip": "esp32s3", "mode": "dio", "freq": "80m", "size": "16MB", "images": []}
    seen = set()
    for line in lines[1:]:
        offset, relative = shlex.split(line)
        path = build / relative
        if offset in seen or path.name != NAMES.get(offset) or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError(f"Unexpected flash entry at {offset}")
        seen.add(offset)
        content = path.read_bytes()
        if not 0 < len(content) <= LIMITS[offset]:
            raise ValueError(f"Image overlaps a protected partition at {offset}")
        images[path.name] = content
        manifest["images"].append({"offset": offset, "file": path.name, "bytes": len(content),
                                   "sha256": hashlib.sha256(content).hexdigest()})
    if seen != NAMES.keys():
        raise ValueError("Incomplete flash image set")
    enabled = {v.split("=")[0] for v in (build/"sdkconfig").read_text().splitlines() if v.endswith("=y")}
    features = {v[len("CONFIG_PETFEEDER_"):] for v in enabled if v.startswith("CONFIG_PETFEEDER_")}
    profiles = {"A": {"BOARD_DEPLOY"}}
    profiles["B"] = profiles["A"] | {"UART_PROBE", "SSD1309"}
    profiles["C"] = profiles["B"] | {"NETWORK", "TIME_SERVICE", "ONENET"}
    profiles["D"] = profiles["A"] | {"UART_ENVIRONMENT", "SSD1309"}
    profiles["E"] = profiles["D"] | {"HX_RAW"}
    profiles["F"] = profiles["E"] | {"HX_CAL"}
    profile = next((k for k,v in profiles.items() if v == features), None)
    r2 = "CONFIG_PF_R2_USB" in enabled
    console = "CONFIG_ESP_CONSOLE_SECONDARY_NONE" if r2 else "CONFIG_ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG"
    if not profile or console not in enabled:
        raise ValueError(f"Unsafe configuration {features}")
    app = images["petfeeder.bin"]
    elf = hashlib.sha256((build/"petfeeder.elf").read_bytes()).digest()
    if app[176:208] != elf or not app[144:176].startswith(b"v5.5.4"):
        raise ValueError("Unexpected application descriptor")
    if r2:
        dry = "CONFIG_PF_R2_DRY" in enabled
        r3 = "CONFIG_PF_R3_DIAG" in enabled
        family = "H05-B1-PWR-R3" if r3 else "H05-B1-PWR-R2"
        expected = family + ("-DRY" if dry else "")
        if (profile != "F" or build.name != "deploy-"+expected or destination.name != expected+".zip"
                or expected.encode()+b"\0" not in app
                or (family.encode()+b"-DRY\0" in app) != dry
                or not {"CONFIG_GPIO_CTRL_FUNC_IN_IRAM", "CONFIG_ESP_CONSOLE_UART_DEFAULT",
                        "CONFIG_USJ_ENABLE_USB_SERIAL_JTAG"} <= enabled
                or "CONFIG_LEDC_CTRL_FUNC_IN_IRAM" in enabled):
            raise ValueError("Wrong R2 power profile")
        profile = expected
        doc = "h05b1-r3.md" if r3 else "h05b1-r2.md"
        images["README.md"] = (SCRIPT.parents[2]/"docs"/doc).read_bytes()
        for client in ("weight.py", "power.py"):
            images[client] = SCRIPT.with_name(client).read_bytes()
        if r3:
            manifest["sealed"] = not dry
            images["r2_transport.py"] = images["power.py"]
            images["power.py"] = SCRIPT.with_name("power_r3.py").read_bytes()
    elif build.name == "deploy-H05-B1-PWR" or b"H05-B1-PWR" in app:
        if (profile != "F" or build.name != "deploy-H05-B1-PWR"
                or b"H05-B1-PWR" not in app or destination.name != "H05-B1-PWR.zip"
                or "CONFIG_GPIO_CTRL_FUNC_IN_IRAM" not in enabled
                or "CONFIG_LEDC_CTRL_FUNC_IN_IRAM" in enabled):
            raise ValueError("Expected independent power-only firmware and archive")
        profile = "H05-B1-PWR"
        images["README.md"] = (SCRIPT.parents[2] / "docs/h05b1-power.md").read_bytes()
        images["weight.py"] = SCRIPT.with_name("weight.py").read_bytes()
        with zipfile.ZipFile(destination.with_name("H05-B1-PWR-client-r1.zip")) as legacy:
            images["power.py"] = legacy.read("power.py")
    elif build.name == "deploy-H05-B" or b"H05-B" in app:
        if (profile != "F" or build.name != "deploy-H05-B" or b"H05-B" not in app
                or destination.name != "H05-B.zip"
                or not {"CONFIG_GPIO_CTRL_FUNC_IN_IRAM", "CONFIG_LEDC_CTRL_FUNC_IN_IRAM"} <= enabled):
            raise ValueError("Expected independent H05-B bench image and archive")
        profile = "H05-B"
        images["README.md"] = (SCRIPT.parents[2] / "docs/h05b.md").read_bytes()
        images["measurements.csv"] = (SCRIPT.parents[2] / "docs/h05b-measurements.csv").read_bytes()
        for client in ("weight.py", "servo_bench.py"):
            images[client] = SCRIPT.with_name(client).read_bytes()
    if build.name == "deploy-H05-A":
        if profile != "F" or b"H05-A" not in app or destination.name != "H05-A.zip":
            raise ValueError("Expected locked H05-A binary and separate archive")
        profile = "H05-A"
        images["README.md"] = (
            "H05-A review only. Keep servo power physically disconnected. "
            "No flashing or actuator testing in this phase. Offline F feature set. "
            "GPIO1 commanded low, GPIO2 reserved, no PWM channel. "
            "Rail voltage and mechanical stop unverified. Windows profile H05-A.\n"
        ).encode()
    manifest.update(profile="Deploy-SAFE-"+profile, features=sorted(features),
                    idf="v5.5.4", esptool="4.14.0", elf_sha256=elf.hex(),
                    mode=flags["--flash_mode"], freq=flags["--flash_freq"], size=flags["--flash_size"])
    images["flash_args"] = (build/"flash_args").read_bytes()
    images["windows_args.txt"] = ("\n".join([lines[0]] + [
        f"{i['offset']} {i['file']}" for i in manifest["images"]])+"\n").encode()
    images["manifest.json"] = json.dumps(manifest, indent=2).encode()
    for script in (SCRIPT, SCRIPT.with_name("capture.ps1")):
        images[script.name] = script.read_bytes()
    if profile == "D":
        images["README"] = f"""PetFeeder H03-C Deploy-SAFE-D
ESP-IDF v5.5.4, ESP32-S3
Application ELF SHA256: {elf.hex()}

Extract the ZIP into a new directory and open ESP-IDF PowerShell there.
Run:
    .\\flash.ps1 -Profile D -Port COM17
Monitor:
    .\\capture.ps1 -Port COM17

Expected boot messages include the ELF SHA256 prefix {elf.hex()[:12]}
and the Deploy Final SAFE profile. The uart_env tag reports first_rx
and first_valid_frame per input, or first_stale when no valid sample
arrives in 3500 ms. Hardware events include pre-flush buffer length.

Flash settings: DIO, 80m, 16MB
0x0      bootloader.bin
0x9000   partition-table.bin
0x10000  petfeeder.bin
NVS at 0xA000 is preserved. Exit the serial monitor before flashing.
""".encode()
    if profile == "E":
        images["README"] = b"H04-A offline raw only. Disconnect servo power. ESP-IDF PowerShell: .\\flash.ps1 -Profile E -Port COM17 then .\\capture.ps1 -Port COM17 (Ctrl+C). No calibration." 
    if profile == "F":
        images["weight.py"] = SCRIPT.with_name("weight.py").read_bytes()
        images["README.md"] = (SCRIPT.parents[2] / "docs/h04b.md").read_bytes()
    images["SHA256SUMS"] = "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n"
                                    for k,v in images.items()).encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, data in images.items():
            bundle.writestr(name, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    package(args.build, args.zip)
