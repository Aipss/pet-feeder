"""Reconstruct an isolated source overlay. No edits to ACT01 or production."""
from pathlib import Path
import shutil,subprocess

here=Path(__file__).resolve().parent
src=here.parents[1]/'firmware/petfeeder'
dst=src/'build/act02a-diag'
dst.mkdir(exist_ok=True)
for d in ['components','main','managed_components']:
    shutil.copytree(src/d,dst/d,dirs_exist_ok=True,ignore=shutil.ignore_patterns('*.private.*','*.pem'))
for file in ['CMakeLists.txt','dependencies.lock','partitions.csv',
             *('sdkconfig.'+x for x in 'defaults defaults.esp32s3 deploy ssd1309 environment_uart raw cal power r2 r3'.split())]:
    shutil.copy2(src/file,dst/file)
servo=dst/'components/servo'
fw=here.parent/'actuator01/fw'
for f in fw.glob('*.patch'):
    p=(dst/'components/hx711' if f.stem=='weighing_task.cpp' else servo)/f.stem
    subprocess.run(['patch','--batch','--fuzz=0',str(p),str(f)],check=True)
for f in ['short_trace.hpp','requests.hpp']:
    shutil.copy2(fw/f,servo/f)
(servo/'profile.hpp').write_text('#pragma once\n#define ACT_PWM 0\n')
def change(name,a,b):
    p=servo/name
    s=p.read_text()
    assert s.count(a)==1,a
    p.write_text(s.replace(a,b))

change('requests.hpp','// No serial command can supply the release decision. The two candidate\n// firmware images grant neither permission. STOP is independent of identity.',
       '// ACT02A: isolated GPIO1 only. No legacy GO, power or PWM grammar.')
change('requests.hpp','diag arm ISOLATED','diag arm B_REMOVED SERVO_REMOVED')
change('usb_r2.cpp','ACT01-GPIO-DIAG','ACT02-GPIO-DIAG')
change('usb_r2.cpp','diagnostic(line,false)','diagnostic(line,true)')
# Nothing added in Guard::off before W1TC or before its safety rewrite.
# bad_config reflects exactly the initial register predicate when capture runs.
change('short_trace.hpp','    bool isr{};','''    bool isr{}, first_config{};
    int64_t slow_us[4]{};''')
change('short_trace.hpp','        cpu = io.core();','''        first_config = !g.trace.bad_config;
        cpu = io.core();''')
change('usb_r2.cpp','    guard.check(pins.time(),true);','''    guard.check(pins.time(),true);
    const auto count=guard.trace.samples;
    if (count>=2 && count<=5 && !burst.slow_us[count-2])
        burst.slow_us[count-2]=guard.trace.last_us;''')
change('usb_r2.cpp','"class=%s path=%s cpu=%u mhz=%u rewrite_before=%u rewrite_fast=%u pairs=%u ",','''"first_config_ok=%u t1=%lld t2=%lld t3=%lld t4=%lld "
                    "class=%s path=%s cpu=%u mhz=%u rewrite_before=%u rewrite_fast=%u pairs=%u ",
                    b.first_config,(long long)b.slow_us[0],(long long)b.slow_us[1],
                    (long long)b.slow_us[2],(long long)b.slow_us[3],''')
# GPIO only. Refuse weight traffic during a trial, even read-only queries.
change('usb_r2.cpp','if (line && !strncmp(line,"weight ",7))','if (!busy && line && !strncmp(line,"weight ",7))')
# Avoid relying solely on host checks after lost control evidence.
change('usb_r2.cpp','    const uint32_t nonce = r.op == Op::arm ? esp_random() : r.seq;', '''    if ((r.op==Op::arm || r.op==Op::confirm) && (lost || truncated || rx.bad)) {
        shutdown();
        report("denied");
        return;
    }
    const uint32_t nonce = r.op == Op::arm ? esp_random() : r.seq;''')
