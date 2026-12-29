"""Apply reviewed deltas to disposable, independent R3 trees."""
from pathlib import Path
import shutil, subprocess, sys

here = Path(__file__).resolve().parent
base = here.parents[1] / 'firmware/petfeeder'
profile = sys.argv[1]
if profile not in ('GPIO-DIAG', 'PWM-HOLD'):
    raise SystemExit('invalid profile')
dst = base / 'build' / ('act01-' + profile)
dst.mkdir(exist_ok=True)
for name in ('components', 'main', 'managed_components'):
    shutil.copytree(base/name, dst/name, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('*.private.*','*.pem'))
for name in ('CMakeLists.txt','dependencies.lock','partitions.csv','sdkconfig.defaults.esp32s3',
             *('sdkconfig.'+x for x in 'defaults deploy ssd1309 environment_uart raw cal power r2 r3 bench'.split())):
    shutil.copy2(base/name, dst/name)
servo = dst/'components/servo'
for f in (here/'fw').glob('*.patch'):
    target = (dst/'components/hx711' if f.stem == 'weighing_task.cpp' else servo)/f.stem
    subprocess.run(['patch','--batch','--fuzz=0',str(target),str(f)],check=True)
for f in (here/'fw').glob('*.hpp'):
    shutil.copy2(f,servo)
(servo/'profile.hpp').write_text('#pragma once\n#define ACT_PWM '+str(int(profile=='PWM-HOLD'))+'\n')
print(dst)
if profile == 'PWM-HOLD':
    shutil.copy2(here/'fw/pwm_usb.cpp',servo/'usb_r2.cpp')
