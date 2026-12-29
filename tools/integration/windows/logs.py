"""VIS05 receive-only, bounded decoder. No host time in firmware metrics."""
import argparse, json, math, re, sys, time
from pathlib import Path

FIELDS={
'@D1':'ms heap psram drops pin1 pin2 frame vv presence roi reason capture infer score h hv hs hc hrev hms hraw b bv bs bc brev bms braw rtemp rrh rv rms ttemp trh tv tms',
'@V4':'boot_id seq frame_id captured_ms inference_completed_ms behavior_completed_ms bowl_sample_ms bowl_weight_g bowl_valid bowl_stable bowl_revision hopper_sample_ms hopper_weight_g hopper_valid hopper_stable hopper_revision vision_valid pet_detected pet_in_roi_raw pet_present behavior_valid rule_a_state rule_b_state rule_a_reason rule_b_reason failure skipped vision_reason',
'@S1':'boot_id ms reset wifi wifi_connections reconnects mqtt error mqtt_connections tls_failures submitted broker_ack accepted rejected timeout lost offline skipped camera_frames frame_held camera_errors inferences behavior_valid behavior_state utc_valid fault_active room_valid tank_valid',
'PLAN':'sid id reason due now next',
'STAT':'sid ms due ps pt pc es et ec retry fail timeout dup late other disc reset_due',
'MSG':'sid id ms utc stage code retry',
'PAIR':'sid id seq hv bv hs bs hr br ht bt hg bg',
'NET':'reconnects mqtt lost attempts submitted accepted rejected timeout',
'STAMP':'sid id hu bu utc encoded',
'BOOT':'reset watchdog',
'MEM':'stage task stack free min largest psram psmin dma fail size caps'}
FLOATS='score h b rtemp rrh ttemp trh bowl_weight_g hopper_weight_g hg bg'.split()
FLAGS='pin1 pin2 vv roi hv hs hc bv bs bc rv tv bowl_valid bowl_stable hopper_valid hopper_stable vision_valid pet_detected pet_in_roi_raw pet_present behavior_valid utc_valid fault_active room_valid tank_valid encoded watchdog'.split()
STAGES='SUBMIT FAILED REPLY UNMATCHED TIMEOUT DISCONNECT boot sensors_ready startup monitor uart hx wifi_before wifi_after wifi_ip wifi_connect mqtt_connected first_post post cloud_phase tls_before first_ack oled utc_ok utc_wait camera_before camera_after models_before models_after first_inference inference'.split()

def parse(raw):
    if len(raw)>1024 or not raw.endswith(b'\n'): return None
    try:
        s=raw.decode('ascii').strip()
        if not s.startswith('@'):
            s=s.split(' W2: ',1)[1]
        tag,*parts=s.split()
        names=FIELDS[tag].split()
        if tag.startswith('@'):
            if parts.pop()!='#': return None
        if len(parts)!=len(names): return None
        d={'type':tag}
        for k,x in zip(names,parts):
            if not tag.startswith('@'):
                if not x.startswith(k+'='):return None
                x=x[len(k)+1:]
            if k=='sid':
                if not re.fullmatch('[A-Fa-f0-9]{8}',x):return None
                d['boot_id']=int(x,16)
            elif tag=='PLAN' and k=='reason':
                if x not in ('EVENT','PERIODIC'):return None
                d[k]=x
            elif k=='stage':
                if x not in STAGES:return None
                d[k]=x
            elif k=='task':
                if not re.fullmatch('[a-zA-Z0-9_/-]{1,24}',x):return None
                d[k]=x
            elif k in FLOATS:
                d[k]=float(x) if math.isfinite(float(x)) else None
            else:
                d[k]=int(x)
                if k in FLAGS and d[k] not in (0,1):return None
        if tag=='@V4':
            a,i,b=d['captured_ms'],d['inference_completed_ms'],d['behavior_completed_ms']
            if any(d[k] not in (0,1,2) for k in ('rule_a_state','rule_b_state')):return None
            d['behavior_state']=d['rule_a_state'] if d['behavior_valid'] else 0
            if not d['vision_valid']:d['pet_present']=None
            if not d['failure'] and 0<=a<=i<=b:
                d.update(capture_to_inference_ms=i-a,capture_to_behavior_ms=b-a)
            if d['behavior_valid'] and (not d['behavior_state'] or not d['vision_valid']
                    or not d['bowl_valid'] or d['bowl_weight_g'] is None or 'capture_to_behavior_ms' not in d):
                return None
        return d
    except (IndexError,KeyError,ValueError,OverflowError):return None

def records(chunks):
    buf=bytearray()
    long=False
    previous=None
    for chunk in chunks:
        for x in chunk:
            if not long:buf.append(x)
            if len(buf)>1024:long=True
            if x!=10:continue
            d=None if long else parse(bytes(buf))
            buf.clear()
            long=False
            if not d:continue
            if d['type']=='@V4':
                if previous and previous[0]==d['boot_id']:
                    d['sequence_delta']=(d['seq']-previous[1])%2**32
                previous=(d['boot_id'],d['seq'])
            yield d

def capture(seconds):
    from switch import identify
    identify()
    import serial
    port=serial.Serial(None,115200,timeout=.25)
    port.dtr=port.rts=False
    port.port='COM17'
    with port:
        end=time.monotonic()+seconds
        while time.monotonic()<end:yield port.read(512)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--file',type=Path)
    group.add_argument('--capture',type=int,choices=range(1,601),metavar='SECONDS')
    args=parser.parse_args()
    src=args.file.open('rb') if args.file else None
    try:
        for record in records(iter(lambda:src.read(4096),b'') if src else capture(args.capture)):
            print(json.dumps(record,allow_nan=False),flush=True)
    finally:
        if src:src.close()
