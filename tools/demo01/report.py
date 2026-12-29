"""Summarise actual packets, never use USB refresh count as a sample count."""
from pathlib import Path
import sys, hashlib
from data import lines,Decoder,csvtext,COLS
def report(p,dest,mode):
    d=Decoder()
    if 'H04-F' in p.name:d.d['profile']='H04-F'
    counts={k:[] for k in 'hbrtv'}
    dst=dest/(p.stem+'-samples.csv')
    with dst.open('w',encoding='utf-8-sig',newline='') as out:
        cols=['report']+COLS
        out.write(csvtext([],cols))
        for t,line in lines(p):
            if not d.feed(line,t):continue
            a=d.snapshot(t)
            kinds='hbrtv' if line.startswith('@D1 ') else next((k for text,k in [
                ('DATA hopper','h'),('DATA bowl','b'),('uart_env: ROOM','r'),('uart_env: TANK','t'),('vision: frame=','v')] if text in line),'')
            for k in kinds:counts[k].append(int(bool(d.d[k+'v'])))
            a.update(report=kinds or 'system',source=p.name,mode=mode)
            out.write(csvtext([a],cols).split('\r\n',1)[1])
            d.event=''
    for k,values in counts.items():
        yield dict(source=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
              channel=dict(h='hopper',b='bowl',r='ROOM',t='TANK',v='vision')[k],
              reports=len(values),valid=sum(values),valid_pct=round(sum(values)*100/len(values),3) if values else None,
              rejected_lines_file=d.bad)
if __name__=='__main__':
    out=Path('report')
    out.mkdir(exist_ok=True)
    rows=[r for name in sys.argv[1:] for r in report(Path(name),out,'recorded')]
    if rows:(out/'summary.csv').write_text(csvtext(rows,list(rows[0])),encoding='utf-8-sig')

def chart(samples,path):
    """Plot the first two minutes. Keep no signal and dropped intervals blank."""
    import csv, html
    with samples.open(encoding='utf-8-sig') as f:
        points=[r for r in csv.DictReader(f) if float(r['seconds'])<=120]
    if not points:return
    name=html.escape(points[0]['source'])
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="820" viewBox="0 0 1440 820" font-family="Microsoft YaHei,Noto Sans CJK SC,sans-serif" font-size="21" fill="#163636"><rect width="1440" height="820" fill="#fff"/>',
         '<text x="68" y="65" font-size="36" font-weight="bold">PetFeeder　双路载荷变化</text>',
         f'<text x="68" y="110">历史标定记录 · {name}　|　前 120 s · 分轴显示 · 无效数据留空</text>']
    for k,base,title,color in [('h',195,'粮仓重量 (g)','#008b79'),('b',505,'猫碗重量 (g)','#cf6916')]:
        data=[(float(r['seconds']),float(r[k]) if r[k] else None) for r in points if k in r['report']]
        vs=[v for t,v in data if v is not None]
        if not vs:continue
        hi=max(vs)+.5
        lo=min(vs)-.5
        svg.append(f'<text x="136" y="{base-24}" fill="{color}" font-weight="bold">━━　{title}</text>')
        for j in range(5):
            svg.append(f'<path d="M135 {base+j*50}h1200" stroke="#d3e4df"/><text x="122" text-anchor="end" y="{base+j*50+6}">{hi-(hi-lo)*j/4:.2f}</text>')
        seg=[];last=-999
        for t,v in data:
            if v is None:last=-999;continue
            seg.append(('M' if t-last>3 else 'L')+f'{135+t*10:.1f} {base+200*(hi-v)/(hi-lo):.2f}')
            last=t
        svg.append('<path stroke="'+color+'" stroke-width="3" fill="none" d="'+' '.join(seg)+'"/>')
    for j in range(0,121,20):svg.append(f'<text x="{135+j*10}" y="743" text-anchor="middle">{j}</text>')
    svg.append('<text x="735" text-anchor="middle" y="790">相对时间 (s)</text></svg>')
    path.write_text(''.join(svg),encoding='utf-8')
