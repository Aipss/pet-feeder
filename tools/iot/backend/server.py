import argparse, json, threading, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from . import data
from .store import Store, now, timedelta, CAPABILITIES, TARGET_ERROR

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def route(self):
        s,mode=self.server.store,self.server.mode
        path=urlsplit(self.path).path
        op=self.command
        if op=='GET':
            if path=='/health':
                return dict(source=mode,ok=True,simulation_only=True,session_id=s.session,
                            capabilities=CAPABILITIES, d01_host=s.host is not None)
            if path=='/api/status':
                try:
                    return data.status(mode,s)
                except data.CloudError as e:
                    code=str(e)
                    return dict(self.error(502,'OneNET 查询失败 · '+code),error_code=code,
                                connection='OFFLINE' if code=='OFFLINE' else 'UNKNOWN')
                except Exception:
                    return self.error(502,'数据不可用，请检查只读授权、网络和属性时间戳')
            if path=='/api/schedules':
                return s.plans()
            if path=='/api/history':
                t=now().date()
                return dict(days=[str(t-timedelta(days=i)) for i in range(6,-1,-1)],
                            events=s.events(True),photos=[],source=mode,
                            telemetry=data.replay_rows(s) if mode=='REPLAY' else [])
            if path=='/api/events':
                return s.events()
            if path.startswith('/api/requests/'):
                return s.get(path.split('/')[-1])
        else:
            if self.headers.get('X-Pet')!='1':
                return self.error(403,'缺少本地请求标记')
            if op!='DELETE':
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=4096:
                    raise ValueError
                p=json.loads(self.rfile.read(n))
                if not isinstance(p,dict):
                    raise ValueError
            if op=='POST':
                if path=='/api/feed':
                    return s.feed(p)
                if path=='/api/schedules':
                    return s.change(p)
            if op in ('PUT','DELETE') and re.fullmatch('/api/schedules/[0-9]{1,18}',path):
                return s.change(None if op=='DELETE' else p,int(path.split('/')[-1]),op=='DELETE')
        raise KeyError

    def error(self,code,msg):
        self.code=code
        return dict(source=self.server.mode,error=msg)

    def handle_api(self):
        self.code=200
        try:
            obj=self.route()
        except KeyError:
            obj=self.error(404,'未找到记录或接口')
        except (ValueError,TypeError,OverflowError):
            obj=self.error(400,'请检查时间、请求标识和参数。'+TARGET_ERROR)
        except Exception:
            obj=self.error(500,'本地处理失败')
        body=json.dumps(obj,ensure_ascii=True).encode()
        self.send_response(self.code)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET=do_POST=do_PUT=do_DELETE=handle_api

def make(addr,mode,store):
    server=ThreadingHTTPServer(addr,Handler)
    server.mode,server.store=mode,store
    return server

def schedule(stop,store):
    while not stop.is_set():
        try:
            store.tick()
        except Exception:
            print('Scheduler error, check local database',flush=True)
        stop.wait(.5)

def main(argv=None):
    a=argparse.ArgumentParser()
    a.add_argument('--mode',required=True,choices=['REPLAY','MOCK','LIVE'])
    a.add_argument('--host',default='127.0.0.1')
    a.add_argument('--port',type=int,default=8765)
    a.add_argument('--db',default='demo.sqlite')
    a.add_argument('--window',type=int,default=60)
    a.add_argument('--fault',action='store_true')
    a.add_argument('--prompt',action='store_true')
    a.add_argument('--d01-weights',action='store_true')
    a.add_argument('--vis02-events',metavar='OFFLINE_JSONL')
    a.add_argument('--d01-host',metavar='TRUSTED_SIM_DIR')
    p=a.parse_args(argv)
    if p.d01_weights and p.mode!='REPLAY' or p.d01_host and p.mode=='LIVE':
        a.error('D01 history requires REPLAY, host requires REPLAY or MOCK')
    if p.vis02_events and (p.mode!='REPLAY' or p.d01_weights or p.d01_host):
        a.error('VIS02 offline files require standalone REPLAY')
    if p.prompt:
        if p.mode!='LIVE':
            a.error('--prompt requires LIVE')
        from .cloud import prompt
        prompt()
    store=Store(':memory:' if p.vis02_events else p.db,window=p.window,fault=p.fault)
    store.weights=p.d01_weights
    if p.vis02_events:
        from .vision import read_events
        store.vision=read_events(p.vis02_events)
    if p.d01_host:
        from .d01 import Host
        store.host=Host(p.d01_host)
    stop=threading.Event()
    with make((p.host,p.port),p.mode,store) as server:
        thread=threading.Thread(target=schedule,args=(stop,store),daemon=True)
        thread.start()
        print(f'{p.mode} http://{p.host}:{p.port}/health SIMULATION ONLY',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            thread.join(6)

if __name__=='__main__':
    main()
