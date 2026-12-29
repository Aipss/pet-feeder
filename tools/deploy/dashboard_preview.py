"""Export the host renderer's native monochrome frames and nearest-neighbor PNGs."""
from pathlib import Path
import subprocess
import tempfile
from PIL import Image

root = Path(__file__).resolve().parents[2]
test = root / "firmware/petfeeder/build/host-dashboard/ssd1309_test"
out = root / "docs/reference"
with tempfile.TemporaryDirectory() as temp:
    subprocess.run([test, "--dashboard", temp + "/"], check=True, timeout=10)
    for scene in ("current", "full", "room-off", "edge", "empty"):
        with Image.open(Path(temp) / (scene + ".pgm")) as raw:
            assert raw.size == (128, 64) and len(raw.getcolors()) == 2
            frame = raw.convert("1")
            frame.save(out / f"h03c-{scene}.png")
            frame.resize((768, 384), Image.Resampling.NEAREST).save(out / f"h03c-{scene}-6x.png")
