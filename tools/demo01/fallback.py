import app,json
def create(folder):
    app.ROOT=folder
    clips=[]
    for key,label in [('225210','H04-F 双路载荷'),('215939','R3-DRY 正常通信'),('211553','R3 首读异常')]:
        s=app.System(folder/'records')
        s.replay(next(f for f in s.files() if key in f))
        rows=[]
        events=[]
        while True:
            s.advance(min(len(rows)*.5,s.total))
            rows.append([s.pos,s.dec.snapshot(s.pos)])
            events.extend(s.dec.events)
            s.dec.events.clear()
            if s.pos>=s.total:break
        points=[[r.get(k) for k in ('seconds','h','b','rtemp','ttemp','rrh','trh','fps')] for r in s.dec.rows]
        clips.append(dict(file=s.name,title=label,rows=rows,points=points,events=events))
    w=folder/'web'
    script=(w/'app.js').read_text().split('files();refresh();setInterval')[0]
    script+='\nconst clips='+json.dumps(clips,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')+';\n'+(__import__('pathlib').Path(__file__).with_name('fallback.js')).read_text()
    page=(w/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','<style>'+(w/'style.css').read_text()+'</style>').replace('<script src="/app.js"></script>','<script>'+script+'</script>')
    (folder/'offline.html').write_text(page)
