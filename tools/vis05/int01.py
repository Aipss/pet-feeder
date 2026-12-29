"""Read-only INT01-B e2748f8 monitor protocol. Ignore unrelated traffic."""
V4="""boot_id seq frame_id captured_ms inference_completed_ms behavior_completed_ms
bowl_sample_ms bowl_weight_g bowl_weight_valid bowl_stable bowl_calibration_rev
hopper_sample_ms hopper_weight_g hopper_weight_valid hopper_stable hopper_rev
vision_valid detected roi_hit pet_present behavior_valid a b ar br failure skipped vision_reason""".split()
def monitor(path):
    records=[];pending=None;bad=0
    with path.open('rb') as f:
        for line in f:
            if len(line)>4096:continue
            tokens=line.split()
            if b'@V4' in tokens:
                pending=None
                t=tokens[tokens.index(b'@V4')+1:]
                try:
                    if len(t)!=len(V4)+1 or t[-1]!=b'#':raise ValueError()
                    r={k:(float(x) if k.endswith('_g') else int(x)) for k,x in zip(V4,t)}
                    if any(r[k] not in (0,1) for k in ('vision_valid','roi_hit','pet_present','behavior_valid','bowl_stable','bowl_weight_valid')):raise ValueError()
                    if not all(0<=r[k]<=2 for k in ('a','b')):raise ValueError()
                    if not all(0<=r[k]<18 for k in ('ar','br')):raise ValueError()
                    if bool(r['a'])!=bool(r['behavior_valid']):raise ValueError()
                    r['presence']=1+r['pet_present'] if r['vision_valid'] else 0
                    r['source_gap']=int(bad>0);r['malformed_before']=bad;bad=0
                    records.append(r);pending=r
                except (ValueError,OverflowError):bad+=1
            elif pending is not None and b'@D1' in tokens:
                t=tokens[tokens.index(b'@D1')+1:]
                try:
                    if (len(t)==37 and t[-1]==b'#' and int(t[6])==pending['frame_id'] and
                            int(t[11])==pending['captured_ms'] and int(t[12])>=0 and int(t[7])==1):
                        pending['model_us']=int(t[12])
                except ValueError:pass
                pending=None
    if bad and records:records[-1]['malformed_tail']=bad
    if bad and not records:raise ValueError('no valid V4 rows')
    return records
