"""Offline evaluation of independent, image-level behavior labels and predictions."""
import csv,json,math,sys,hashlib
from pathlib import Path
E,N='EATING','NOT_EATING'
def read(p,key,allowed):
 rows={}
 with open(p,encoding='utf-8-sig',newline='') as f:
  reader=csv.DictReader(f)
  if not {'sample_id',key}<=set(reader.fieldnames or []):raise ValueError('missing columns')
  for r in reader:
   i=r['sample_id'].strip()
   if not i or i in rows or r[key] not in allowed:raise ValueError('duplicate ID or invalid row '+i)
   rows[i]=r
 return rows
def ratio(x,n):return x/n if n else None
def wilson(x,n):
 if not n:return None
 z=1.95996398454;a=x/n+z*z/(2*n);b=z*math.sqrt(x*(n-x)/n**3+z*z/(4*n*n))
 return [(a-b)/(1+z*z/n),(a+b)/(1+z*z/n)]
def metrics(rows):
 n=len(rows);t=lambda a,b:sum(x==a and y==b for x,y,_ in rows)
 tp,tn,fp,fn=t(E,E),t(N,N),t(N,E),t(E,N)
 v=tp+tn+fp+fn;ok=tp+tn;rec=ratio(tp,tp+fn);spec=ratio(tn,tn+fp)
 return dict(n=n,eating=sum(x==E for x,y,r in rows),not_eating=sum(x==N for x,y,r in rows),
  pet_not_eating_confirmed=sum(x==N and r.get('pet_present','').lower() in ('1','yes','true') for x,y,r in rows),
  TP=tp,TN=tn,FP=fp,FN=fn,precision=ratio(tp,tp+fp),recall=rec,specificity=spec,
  f1=ratio(2*tp,2*tp+fp+fn),balanced_accuracy=None if None in (rec,spec) else (rec+spec)/2,
  conservative_accuracy=ratio(ok,n),conditional_accuracy=ratio(ok,v),coverage=ratio(v,n),
  wilson95_all=wilson(ok,n),wilson95_valid=wilson(ok,v),
  **{k:sum(y==k for x,y,r in rows)for k in ['UNKNOWN','FAILED','MISSING']})
def evaluate(truth,pred,out):
 g=read(truth,'eating_label',[E,N,'EXCLUDE','UNKNOWN'])
 p=read(pred,'prediction',[E,N,'UNKNOWN','FAILED'])
 if p.keys()-g.keys():raise ValueError('unmatched prediction')
 rows=[(r['eating_label'],p.get(i,{}).get('prediction','MISSING'),r) for i,r in g.items() if r['eating_label'] in (E,N)]
 if not rows:raise ValueError('no ground truth')
 if len({r.get('split','') for x,y,r in rows})>1:raise ValueError('mixed splits')
 a=metrics(rows);a['excluded_truth']=len(g)-len(rows)
 a['input_sha256']=[hashlib.sha256(Path(k).read_bytes()).hexdigest() for k in (truth,pred)]
 groups=sorted(set(r.get('source_video_id','') for x,y,r in rows)-{''})
 a['video_count_known']=len(groups);a['videos']={k:metrics([z for z in rows if z[2].get('source_video_id')==k]) for k in groups}
 for key,check in [('low',lambda l:0<=l<50),('high',lambda l:l>1000)]:
  subset=[z for z in rows if z[2].get('lux') and check(float(z[2]['lux'])) and math.isfinite(float(z[2]['lux']))]
  if subset:a[key]=metrics(subset)
 out=Path(out);out.mkdir(exist_ok=False)
 (out/'report.json').write_text(json.dumps(a,indent=2))
 with open(out/'confusion.csv','w') as f:
  w=csv.writer(f);cols=[E,N,'UNKNOWN','FAILED','MISSING'];w.writerow(['truth']+cols)
  for k in [E,N]:w.writerow([k]+[sum(x==k and y==v for x,y,r in rows) for v in cols])
 with open(out/'errors.csv','w') as f:
  w=csv.writer(f);w.writerow(['sample_id','truth','prediction']);w.writerows((r['sample_id'],x,y)for x,y,r in rows if x!=y)
 return a
if __name__=='__main__':evaluate(*sys.argv[1:])
