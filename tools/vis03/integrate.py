"""Apply only to the generated DEMO-01-SENSE staging directory."""
from pathlib import Path
import sys,shutil,os
src=Path(__file__).resolve().parent
dst=Path(sys.argv[1]).resolve()
if dst!=src.parents[1]/'firmware/petfeeder/build/demo01-src':
    raise SystemExit('Require isolated SENSE stage')
def patch(name,edits):
    p=dst/name
    s=p.read_text()
    for old,new in edits:
        assert s.count(old)==1,old
        s=s.replace(old,new)
    p.write_text(s)
v=dst/'components/vision'
for name in ['device.cpp','device.hpp','runtime.hpp']:
    shutil.copy2(src/name,v)
patch('components/vision/CMakeLists.txt',[
 ('"vision_task.cpp"','"vision_task.cpp" "device.cpp"'),
 ('PRIV_REQUIRES board','REQUIRES behavior_core PRIV_REQUIRES esp_driver_usb_serial_jtag esp_hw_support board')])
patch('components/vision/vision_task.cpp',[
 ('#include "vision_task.hpp"','#include "vision_task.hpp"\n#include "device.hpp"'),
 ('            demo_image(jpeg.data(),jpeg.size(),frame_id+1);','            // VIS03 records metadata only.'),
 ('ESP_LOGW(TAG, "JPEG capture failed");','vis03::emit(frame_id,1);'),
 ('ESP_LOGW(TAG, "JPEG decode failed");','vis03::emit(frame_id,2,captured_ms);'),
 ('ESP_LOGW(TAG, "Detector result exceeded the configured capacity");','vis03::emit(frame_id,3,captured_ms,result.completed_ms,-1,result.cat_us,result.dog_us);'),
 ('        vTaskDelete(nullptr);','        vis03::emit(0,4);\n        vTaskDelete(nullptr);'),
 ('        float best=-1;', '        const auto roi_ms=esp_timer_get_time()/1000;\n        float best=-1;'),
 ('        system_state::publish_vision(roi, frame_id, captured_ms, result.completed_ms);',
  '''        system_state::publish_vision(roi, frame_id, captured_ms, result.completed_ms);
        vis03::emit(frame_id,0,captured_ms,result.completed_ms,roi_ms,result.cat_us,result.dog_us);''')])
patch('main/sense.cpp',[
 ('#include "board.hpp"','#include "board.hpp"\n#include "device.hpp"'),
 ('    photo=(uint8_t*)heap_caps_malloc(limit,MALLOC_CAP_SPIRAM|MALLOC_CAP_8BIT);','    petfeeder::vis03::start();'),
 ('        }else if(size_t len=ready.load()){','''        }else if(petfeeder::vis03::service(line,sizeof line)){
            // The next D1 packet keeps priority.
        }else if(size_t len=ready.load()){'''),
 ('            send(line,n);','''            send(line,n);
            const auto live=petfeeder::vis03::read();
            static bool valid=false;
            if(valid && !live.rule_a_valid) {
                const int count=snprintf(line,sizeof line,"\\n@B3X %lld %d #\\n",
                    (long long)(esp_timer_get_time()/1000),int(live.rule_a_reason));
                send(line,count);
            }
            valid=live.rule_a_valid;''')])

mode=os.environ.get('VIS04_MODE','EXPERIMENT_MANUAL')
if mode=='STANDALONE':
    with (v/'CMakeLists.txt').open('a') as f:
        f.write('\ntarget_compile_definitions(${COMPONENT_LIB} PUBLIC VIS04_STANDALONE=1)\n')
    # Initialize the observer even when USB driver setup fails.
    patch('main/sense.cpp',[
        ('    petfeeder::vis03::start();',''),
        ('void demo_start(){','void demo_start(){\n    petfeeder::vis03::start();')])
elif mode!='EXPERIMENT_MANUAL':
    raise ValueError('unknown VIS04_MODE')
