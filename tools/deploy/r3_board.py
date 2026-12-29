"""Plot Final_1 B rail pad centres. Run from project root with matplotlib."""
import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

source = Path("reference/hardware/ProDoc_Deploy-Borad_2026-12-16_Final_1.epro2")
digest = hashlib.sha256(source.read_bytes()).hexdigest()
print(source, digest)
assert digest == "f33aab402a87af12877543d8b40b1e2c336bfec25f7a4a3aee01b082a3e60911"
attrs, footprints, nets, endpoints = (defaultdict(dict) for _ in range(4))
components, names = {}, {}
pins = defaultdict(dict)
with ZipFile(source) as z:
    filename, = (p for p in z.namelist() if p.endswith(".epru"))
    records = z.read(filename).decode().splitlines()
for row, record in enumerate(records, 1):
    if "||" not in record.rstrip("|"):
        continue
    h,d = map(json.loads, record.rstrip("|").split("||",1))
    t = h["type"]
    if t=="DOCHEAD":
        doc, uuid = d["docType"],d["uuid"]
    elif t=="META" and "attributes" in d:
        names[d["title"]]=d["attributes"].get("LCSC Part Name","")
    elif t=="ATTR" and d.get("partId")=="XL-2012UBC.1":
        pins[d["parentId"]][d["key"]]=d["value"]
    elif doc=="FOOTPRINT" and t=="PAD":
        footprints[uuid][h["id"]]=d
    elif doc=="PCB":
        if t=="COMPONENT":
            components[h["id"]]=d
        elif t=="ATTR":
            attrs[d["parentId"]][d["key"]]=d["value"]
        elif t=="PAD_NET":
            _,key,num,pad=json.loads(h["id"])
            nets[key][pad]=(num,d["padNet"],row)
        elif t=="LINE":
            for end in ("start","end"):
                endpoints[d["netName"]][(d[end+"X"],d[end+"Y"])]=row
        elif t=="POLY" and d.get("polyType")=="BOARD_OUTLINE" and d["path"][0]=="R":
            outline=d["path"]
print("outline",outline)
led = {p["Pin Number"]:p["Pin Name"] for p in pins.values() if "Pin Number" in p}
assert led=={"1":"K","2":"A"}
print("XL-2012UBC", led)
focus="CN2 F1 SW1 R14 D3 Q2 Q6 H8 U6 R3 R4 Q4 Q5 R17 R18 C24 U7 U15 C40 C42 D5 L4 R28 R29 R27 C33 C43 U4 LED3 R31 C2 C45 U3 C36".split()
pads={}
for key,c in components.items():
    ref=attrs[key].get("Designator")
    if ref not in focus:
        continue
    assert c["layerId"]==1
    name=json.loads(c["attrs"]["DeviceName"])["name"]
    print(ref,name,names.get(name,""))
    a=math.radians(c["angle"])
    for pid,(num,net,row) in nets[key].items():
        p=footprints[attrs[key]["Footprint"]][pid]
        assert p["num"]==num
        dx,dy=p["centerX"],p["centerY"]
        x=c["x"]+dx*math.cos(a)-dy*math.sin(a)
        y=c["y"]+dx*math.sin(a)+dy*math.cos(a)
        dist,edge=min(((math.hypot(x-u,y-v),n) for (u,v),n in endpoints[net].items()),default=(9999,0))
        point=ref+"."+num
        if point in ("Q4.1","R3.2","R4.1","U6.3","Q5.3","U7.1","U7.3","R17.1","R18.2"):
            assert dist<.05,(point,dist)
        xy=(x*.0254,(outline[2]-y)*.0254)
        print("  L%d %s %s %.3f %.3f mm"%(row,point,net,*xy),
              "line L"+str(edge) if dist<.05 else "")
        pads[point]=(*xy,net)
points = [
 ("CN2.1","B return"), ("CN2.2","BAT_B raw"), ("F1.2","Fused"), ("R14.1","Q2/Q6 gates"),
 ("R14.2","Common S"), ("C40.1","VBAT_B"), ("R17.1","U7 INA+"), ("U6.3","GPIO1"),
 ("R3.2","Q4 gate"), ("R4.1","Q5 gate"), ("Q5.3","ENA_B"), ("C42.2","VIN"),
 ("R28.1","VSENSE"), ("L4.2","Output"), ("U4.1","Return"), ("U4.2","5V_SERVO"),
 ("R31.1","LED feed"), ("LED3.2","Anode"), ("LED3.1","Cathode"), ("U6.4","GPIO2")]
with open("docs/r3-measurements.csv","w",encoding="utf-8-sig",newline="") as f:
    w=csv.writer(f,lineterminator="\n")
    w.writerow(["图号","焊盘","网络","用途","距左边 mm","距上边 mm","可达性待现场复核","默认 V","使能期 V","关断后 V","时间基准/波形文件","备注"])
    for n,(key,label) in enumerate(points,1):
        x,y,net=pads[key]
        w.writerow([n,key,net,label,round(x,3),round(y,3),
                    "连接器先查遮挡" if key.split(".")[0] in ("U4","U6","CN2") else "仅限断电预置绝缘微探头或跳过",
                    "","","","",""])
fig=plt.figure(figsize=(13,11),facecolor="white")
ink="#112e40"
fig.text(.055,.95,"B1   /   B supply and GPIO readback",fontsize=23,weight="bold",color=ink)
fig.text(.055,.916,"FINAL_1    •    Component side, right-hand detail    •    mm from top left    •    CN2 at top, U4 at bottom",fontsize=11,color="#426078")
ax=fig.add_axes([.045,.095,.49,.79])
ax.set(xlim=(60,100),ylim=(60,0),aspect="equal",facecolor="#edf3f6")
ax.grid(alpha=.18)
ax.set_axisbelow(True)
ax.tick_params(colors="#43627a")
for ref in focus:
    coords=[(x,y) for k,(x,y,net) in pads.items() if k.split(".")[0]==ref]
    xx,yy=zip(*coords)
    ax.add_patch(Rectangle((min(xx)-.55,min(yy)-.55),max(xx)-min(xx)+1.1,max(yy)-min(yy)+1.1,
                           fc="white",ec="#b7cad5",lw=.9,clip_on=True))
    ax.scatter(xx,yy,s=16,c="#8ca2ae",zorder=2)
def color(n):
    return "#186c73" if n<=6 else "#3256ad" if n<=12 or n==20 else "#ab4b20"
for n,(k,label) in enumerate(points,1):
    x,y,net=pads[k]
    ax.scatter([x],[y],s=168,c=color(n),edgecolor="white",zorder=3)
    ax.text(x,y,str(n),ha="center",va="center",fontsize=8,weight="bold",color="white",zorder=4)
    y0=.831-.034*n
    for x0,word in zip([.545,.595,.693,.841],[f"{n:02}",k,label,net]):
        fig.text(x0,y0,word,fontsize=10,color=color(n),weight="bold" if x0<.68 else "normal")
for x,word in zip([.545,.595,.693,.841],["ID","PAD","NODE","NET"]):
    fig.text(x,.841,word,fontsize=10,weight="bold",color=ink)
fig.text(.545,.102,"Centres only. Grey dots show selected nearby pads.\nNo live work authorized. No jumpers or bypasses.",color=ink,fontsize=10)
fig.text(.055,.042,"PetFeeder     /     H05-B1-PWR-R3                                     Layout reference only   •   Check access and orientation on the assembled board.",color="#426078",fontsize=10)
fig.savefig("docs/r3-pad-map.pdf")
fig.savefig("docs/r3-pad-map.png",dpi=145)
