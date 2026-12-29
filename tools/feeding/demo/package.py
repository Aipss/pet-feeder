from pathlib import Path
import csv,json,zipfile
def read(file):
 with open('data/'+file+'.csv') as f:return list(csv.DictReader(f))
clips={};decisions={}
for key in ['225210','215939']:
 clips[key]=[[float(r['h_seconds'])]+[float(r[k+'_weight_g']) if r[k+'_valid']=='True' else None for k in 'hb'] for r in read('real/'+key+'_pairs')]
for r in read('simulation/trace'):
 key=r['case']
 if r['reason'] not in ['None','-'] and r['phase'] not in ['Restart','Finished']:continue
 if key in clips and clips[key][-1][-1]['status']!='RUNNING':continue
 for k in ['hopper_loss_g','bowl_gain_g','balance_residual_g','target_error_g','stop_confirmed','weight_confirmed','actions']:r[k]=float(r[k])
 clips.setdefault(key,[]).append([int(r['ms'])/1000,float(r['H']),float(r['B']),r])
for r in read('simulation/requests'):
 if r['ms']=='0':
    k=r['case'];decisions[k]=decisions.get(k,'')+r['source']+' '+('接受' if r['status']=='ACCEPTED' else '拒绝 · '+r['reason'])+'　'
src=Path(__file__).resolve().parent;web=src.parents[1]/'demo01/web'
js=(web/'app.js').read_text()
code=js[:js.index('function msg')]+js[js.index('function path'):js.index('for(let b of document')].replace('Math.round(t)','num(t,span<3?2:0)').replace('p[0]-last>3','p[0]-last>3')
code+='\nconst clips='+json.dumps(clips,allow_nan=False)+';const decisions='+json.dumps(decisions)+';\n'
code+=(src/'manual.js').read_text()+(src/'player.js').read_text()
page=(src/'page.html').read_text().replace('BASE',(web/'style.css').read_text().split('*{')[0]).replace('CODE',code)
Path('demo/offline.html').write_text(page)
