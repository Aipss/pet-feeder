"""Generate a separate F-based source tree. Never patch production in place."""
from pathlib import Path
import shutil
here=Path(__file__).resolve().parent
src=here.parents[2]/'firmware/petfeeder'
dst=src/'build/demo01-src'
dst.mkdir(exist_ok=True)
for d in ['components','main','managed_components']:
    shutil.copytree(src/d,dst/d,dirs_exist_ok=True,ignore=shutil.ignore_patterns('*.private.hpp','*.private.h','*.pem'))
for name in ['CMakeLists.txt','dependencies.lock','partitions.csv','sdkconfig.defaults','sdkconfig.defaults.esp32s3','sdkconfig.deploy','sdkconfig.ssd1309','sdkconfig.environment_uart','sdkconfig.raw','sdkconfig.cal']:
    shutil.copy2(src/name,dst/name)
def change(file, old,new):
    p=dst/file
    s=p.read_text()
    assert s.count(old)==1,old
    p.write_text(s.replace(old,new))
def cut(s,a,b,replacement=''):
    i=s.index(a)
    return s[:i]+replacement+s[s.index(b,i):]
p=dst/'components/hx711/weighing_task.cpp'
s=p.read_text()
s=cut(s,'#include "weight_input.hpp"','namespace petfeeder::hx711', '''#include "raw.hpp"
#endif
''')
s=cut(s,'esp_err_t save(','void init(')
s=cut(s,'#if CONFIG_PETFEEDER_HX_CAL\nstruct Write','void run(void *)')
s=cut(s,'    auto last = now_ms();','        vTaskDelay(1);','''    for (;;) {
        poll(hopper, now_ms());
        poll(bowl, now_ms());
        const auto now = now_ms();
        system_state::publish_weight({bowl.snapshot(now), hopper.snapshot(now)});
''')
s=cut(s,'    static StaticQueue_t control','    return xTaskCreateStatic(run','''    static StaticTask_t tasks[2];
    static StackType_t sampler[6144 / sizeof(StackType_t)];
''')
p.write_text(s)
v='components/vision/vision_task.cpp'
change(v,'namespace petfeeder::vision {','''extern void demo_image(const unsigned char*,size_t,uint32_t);
extern void demo_metrics(uint32_t,int,float);
namespace petfeeder::vision {''')
change(v,'#if CONFIG_PETFEEDER_USB_DEBUG\n            jpeg_size','            demo_image(jpeg.data(),jpeg.size(),frame_id+1);\n#if CONFIG_PETFEEDER_USB_DEBUG\n            jpeg_size')
change(v,'        system_state::publish_vision(roi,','''        float best=-1;
        for (size_t i=0;i<batch.count;i++) if(batch.entries[i].score>best) best=batch.entries[i].score;
        demo_metrics(frame_id, int(result.cat_us+result.dog_us),best);
        system_state::publish_vision(roi,''')
change('main/app_main.cpp','extern "C" void app_main()\n{','extern void demo_start();\nextern "C" void app_main()\n{\n    demo_start();')
change('main/CMakeLists.txt','set(sources app_main.cpp)','set(sources app_main.cpp sense.cpp)')
change('main/CMakeLists.txt','PRIV_REQUIRES esp_driver_uart','PRIV_REQUIRES system_state esp_driver_usb_serial_jtag esp_driver_uart')
shutil.copy2(here/'sense.cpp',dst/'main/sense.cpp')
# In this isolated tree HX_CAL selects the H04-B record format only.
change('components/hx711/Kconfig','PETFEEDER_HX_RAW && (ESP_CONSOLE_SECONDARY_USB_SERIAL_JTAG || PF_R2_USB)','PETFEEDER_HX_RAW && ESP_CONSOLE_SECONDARY_NONE')
