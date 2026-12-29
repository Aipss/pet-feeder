"""Offline PTY smoke tests of the exact packaged R3 clients, from project root."""
import importlib.util
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

for name in ("H05-B1-PWR-R3-DRY", "H05-B1-PWR-R3"):
    print("Archive", name, flush=True)
    with TemporaryDirectory() as temp, ZipFile("dist/windows_flash/"+name+".zip") as z:
        folder = Path(temp)
        for filename in ("power.py", "r2_transport.py"):
            assert z.read(filename) == Path("tools/deploy",
                "power_r3.py" if filename == "power.py" else "power.py").read_bytes()
            z.extract(filename, folder)
        sys.path.insert(0, temp)
        sys.modules.pop("r2_transport", None)
        spec = importlib.util.spec_from_file_location("power_r3",folder/"power.py")
        client = importlib.util.module_from_spec(spec)
        sys.modules["power_r3"] = client
        spec.loader.exec_module(client)
        assert Path(client.base.__file__) == folder/"r2_transport.py"
        test = "test_r3_pty.py" if name.endswith("DRY") else "test_r3_fault.py"
        runpy.run_path(str(Path(__file__).with_name(test)), run_name="__main__")
        sys.path.pop(0)
