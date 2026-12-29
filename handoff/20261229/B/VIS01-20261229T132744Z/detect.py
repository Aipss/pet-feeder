import os,torch,cv2,ultralytics,glob
from pathlib import Path
D=Path(os.environ['R'])/'reference/esp-detection'
torch.set_num_threads(1)
cv2.setNumThreads(1)
print(torch.__version__,cv2.__version__,ultralytics.__version__)
for p in sorted(D.glob('examples/*/*.pt')):
 c=torch.load(p,map_location='cpu',weights_only=False)
 m=c['model'].float().eval()
 print(p.name,c.get('version'),m.names,c.get('train_args',{}).get('imgsz'),str(c.get('train_args',{}).get('data')).split('/')[-1],m.stride)
 h,w=map(int,p.stem.split('_')[2:4])
 with torch.no_grad():print(m(torch.zeros(1,3,h,w))[0].shape)
 import numpy as np,time,csv
 from torchvision.ops import nms
 with open(p.stem+'.csv','w') as f,torch.inference_mode():
  out=csv.writer(f);out.writerow(['id','forward_ms','boxes_xyxy_score'])
  for im in sorted(D.glob('datasets/coco_cat/images/val/*.jpg')):
   a=cv2.imread(str(im));ih,iw=a.shape[:2];r=min(w/iw,h/ih)
   nw,nh=round(iw*r),round(ih*r);x,y=(w-nw)//2,(h-nh)//2
   b=np.full((h,w,3),114,np.uint8);b[y:y+nh,x:x+nw]=cv2.resize(a,(nw,nh))
   inp=torch.from_numpy(b[:,:,::-1].copy()).permute(2,0,1)[None].float()/255
   t=time.perf_counter();q=m(inp)[0][0].T;ms=(time.perf_counter()-t)*1000
   q=q[q[:,4]>=.001];s=q[:,4];b=torch.cat((q[:,:2]-q[:,2:4]/2,q[:,:2]+q[:,2:4]/2),1)
   k=nms(b,s,.7)[:10];b=(b[k]-torch.tensor([x,y,x,y]))/r
   b[:,::2].clamp_(0,iw);b[:,1::2].clamp_(0,ih)
   out.writerow([im.stem,ms,torch.cat((b,s[k,None]),1).tolist()])
