"""Opt-in schedule notices only. No feeding service or actuator interface."""
import argparse
import hashlib
import json
import os
import re
from datetime import datetime
import threading
import time
import uuid
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from . import cloud, server, staging
from .store import Store, now, grams, due, timedelta

SERVICE = 'schedule_notice'
MODE = 'LIVE_LOCKED'


def inspect_model():
    query, auth = cloud.config()
    conn = HTTPSConnection('iot-api.heclouds.com', timeout=7)
    try:
        conn.request('GET', '/thingmodel/query-thing-model?' + query.split('&')[0],
                     headers={'Authorization': auth})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit('Model HTTP ' + str(response.status))
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise SystemExit('Model too large')
        obj = json.loads(raw)
        if not isinstance(obj,dict) or type(obj.get('code')) is not int:
            raise SystemExit('MODEL_QUERY_PASS=NOT_VERIFIED invalid envelope')
        if obj['code'] != 0:
            raise SystemExit('Model API code ' + str(obj['code'])[:12])
        data = obj.get('data')
        if not isinstance(data,dict) or not isinstance(data.get('services'),list):
            print('Data type',type(data).__name__)
            raise SystemExit('MODEL_QUERY_PASS=NOT_VERIFIED unknown structure')
        print('MODEL_QUERY_PASS=PASS')
        props = data.get('properties')
        print('Properties',len(props) if isinstance(props,list) else 'UNKNOWN')
        found = [x for x in data['services'] if isinstance(x, dict) and x.get('identifier') == SERVICE]
        if len(found) != 1:
            raise SystemExit('SCHEDULE_NOTICE_DEFINED=' + ('AMBIGUOUS' if found else 'NO'))
        print('SCHEDULE_NOTICE_DEFINED=YES')
        template = json.loads(Path(__file__).with_name('schedule_notice.json').read_text(encoding='utf8'))
        service = found[0]
        mismatches = []
        missing = object()

        def mismatch(path, expected, actual):
            mismatches.append(path)
            absent = actual is missing
            safe = '<missing>' if absent else '<redacted>'
            if actual is None or isinstance(actual, bool):
                safe = actual
            elif isinstance(actual, (int, float, str)) and (
                    str(actual) in ('', 's', 'a', 'sync', 'async', 'u', 'service', 'string',
                                    'int32', 'int64', 'float', 'double', 'bool', 'date') or
                    re.fullmatch(r'-?[0-9]{1,12}(?:[.][0-9]{1,8})?', str(actual))):
                safe = actual
            print('MODEL_DIFF', json.dumps(dict(path=path, expected=expected, actual=safe,
                  actual_type='MISSING' if absent else type(actual).__name__, missing=absent),
                  allow_nan=False))

        if service.get('callType') not in ('s', 'sync'):
            mismatch('callType', 'sync', service.get('callType', missing))
        kinds = [k for k in ('functionType','fuctionType') if k in service]
        for key in kinds or ['functionType']:
            if service.get(key) != template['functionType']:
                mismatch(key, template['functionType'], service.get(key, missing))
        if service.get('functionMode', 'service') != 'service':
            mismatch('functionMode', 'service', service['functionMode'])
        for side in ('input', 'output'):
            rows = service.get(side, missing)
            if not isinstance(rows, list):
                mismatch(side, 'list', rows)
                continue
            if len(rows) != len(template[side]):
                mismatch(side+'.count', len(template[side]), len(rows))
            for expected in template[side]:
                name = expected['identifier']
                matches = [r for r in rows if isinstance(r,dict) and r.get('identifier') == name]
                field = side+'.'+name
                if len(matches) != 1:
                    mismatch(field, 1, len(matches) if matches else missing)
                    continue
                actual = matches[0].get('dataType', missing)
                want = expected['dataType']
                if not isinstance(actual, dict):
                    mismatch(field+'.dataType', 'object', actual)
                    continue
                if actual.get('type') != want['type']:
                    mismatch(field+'.type', want['type'], actual.get('type',missing))
                specs = actual.get('specs', missing)
                if not isinstance(specs, dict):
                    mismatch(field+'.specs', 'object', specs)
                    continue
                for k,v in want['specs'].items():
                    value = specs.get(k, missing)
                    if value is missing or type(value) not in (str,int) or str(value) != str(v):
                        mismatch(field+'.'+k, v, value)
        if mismatches:
            raise SystemExit('MODEL_CONTRACT_MATCH=FAIL '+', '.join(mismatches))
        print('MODEL_CONTRACT_MATCH=PASS')
    except Exception as e:
        raise SystemExit('Model check failed: '+type(e).__name__) from None
    finally:
        conn.close()


def invoke(params):
    query, auth = cloud.config()
    payload = {k: v[0] for k, v in parse_qs(query).items()}
    payload.update(identifier=SERVICE, params=params)
    conn = HTTPSConnection('iot-api.heclouds.com', timeout=7)
    try:
        conn.request('POST', '/thingmodel/call-service', json.dumps(payload).encode(),
                     {'Authorization': auth, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise cloud.CloudError('HTTP_' + str(response.status))
        return json.loads(response.read(16384))
    finally:
        conn.close()


def checked(call, params):
    try:
        reply = call(params)
        code = reply['code']
        if type(code) is not int:
            return 'BAD_REPLY'
        if code:
            return 'CLOUD_' + str(code)
        data = reply['data']
        expected = {'SYNC':'SYNCED','DUE':'ACTUATOR_LOCKED','PROBE':'PROBE_LOCKED'}[params['kind']]
        if (data['ack_id'] == params['notice_id'] and data['result'] == expected
                and type(data['ack_rev']) is int and data['ack_rev'] == params['rev']
                and type(data['ack_next']) is int and data['ack_next'] == params['next_utc']):
            return expected
        return 'UNVERIFIED'
    except cloud.CloudError as exc:
        return str(exc)
    except (ValueError, TypeError, KeyError):
        return 'BAD_REPLY'
    except Exception:
        return 'NO_REPLY'


class RemotePlans(Store):
    def __init__(self, path, binding, clock=now, call=invoke):
        if not path or str(path) == ':memory:':
            raise ValueError('Persistent C07 database required')
        staging.reject_staging(path)
        super().__init__(path, clock=clock, window=30)
        self.call = call
        # A later SYNC must not overtake a DUE already carrying a snapshot.
        # Take this lock before the DB lock. Plan edits never wait for HTTP.
        self.delivery = threading.Lock()
        self.changed = threading.Event()
        self.dispatch = threading.Event()
        with self.db:
            self.db.execute('''CREATE TABLE IF NOT EXISTS snapshot(
                k INTEGER PRIMARY KEY CHECK(k=1), binding TEXT, rev INTEGER,
                next_utc INTEGER, label TEXT, checked_at TEXT)''')
            row = self.db.execute('SELECT binding FROM snapshot').fetchone()
            if row is None:
                if any(self.db.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone()
                       for table in ('plans', 'audit')):
                    raise ValueError('Do not import simulation databases')
                self.db.execute('INSERT INTO snapshot VALUES(1,?,0,-1,?,NULL)', (binding,'PENDING'))
            elif row[0] != binding:
                raise ValueError('Database belongs to another device')
            self.db.execute("UPDATE snapshot SET label='PENDING'")
            for op in ('INSERT','UPDATE','DELETE'):
                self.db.execute(f'''CREATE TRIGGER IF NOT EXISTS changed_{op}
                    AFTER {op} ON plans BEGIN
                    UPDATE snapshot SET rev=rev+1,label='PENDING',checked_at=NULL;
                    END''')
            # Ambiguous sends survive crashes. Do not send them a second time.
            for rid, raw in self.db.execute("SELECT id,data FROM audit WHERE data LIKE '%SENDING%'").fetchall():
                item = json.loads(raw)
                if item['status'] == 'SENDING':
                    self._save(item, 'NO_REPLY', '进程中断，设备响应未知')
        self.tick()
        self.changed.set()
        self.dispatch.set()

    def _refresh(self):
        t = self.clock()
        candidates = []
        for r in self.db.execute('SELECT * FROM plans WHERE enabled=1'):
            if grams(r['target_g']):
                at = due(t.date(), r['time'])
                candidates.append(at if at > t else at + timedelta(days=1))
        target = int(min(candidates).timestamp()) if candidates else 0
        with self.db:
            updated = self.db.execute("""UPDATE snapshot SET next_utc=?,rev=rev+1,
                label='PENDING',checked_at=NULL WHERE next_utc<>?""", (target,target))
        if updated.rowcount:
            self.changed.set()

    def snapshot(self):
        with self.lock:
            return dict(self.db.execute('SELECT rev,next_utc,label,checked_at FROM snapshot').fetchone())

    def change(self, *args, **kw):
        with self.lock:
            result = super().change(*args, **kw)
            self._refresh()
            self.changed.set()
            return result

    def tick(self):
        with self.lock:
            self._refresh()
            super().tick()

    def feed(self, p, plan=None, scheduled=None):
        # Entry only from Store.tick; all public manual POSTs are refused.
        if plan is None or scheduled is None or not grams(p['target_g']):
            raise ValueError
        t = self.clock()
        item = dict(request_id=p['request_id'], notice_id=uuid.uuid4().hex,
                    mode=MODE, source='SCHEDULE', schedule_id=plan,
                    created_at=t.isoformat(), scheduled_at=scheduled.isoformat(),
                    target_g=p['target_g'], expires_at=p['expires_at'],
                    status='PENDING', reason='等待发送，未确认送达')
        with self.lock, self.db:
            self.db.execute('INSERT OR IGNORE INTO audit VALUES(?,?,?)',
                            (item['request_id'], plan, json.dumps(item)))
        self.dispatch.set()

    def _save(self, item, status, reason):
        item.update(status=status, reason=reason, updated_at=self.clock().isoformat())
        self.db.execute('UPDATE audit SET data=? WHERE id=?',(json.dumps(item),item['request_id']))

    def sync(self):
        with self.delivery:
            return self._sync()

    def _sync(self):
        with self.lock:
            self._refresh()
            snap = self.snapshot()
        t = int(self.clock().timestamp())
        params = dict(kind='SYNC', notice_id=uuid.uuid4().hex, rev=snap['rev'],
                      next_utc=snap['next_utc'], due_utc=0, target_g=0, expires_utc=t+30)
        result = checked(self.call, params)
        with self.lock, self.db:
            self.db.execute('UPDATE snapshot SET label=?,checked_at=? WHERE rev=?',
                            (result,self.clock().isoformat(),snap['rev']))
        return result

    def send_one(self):
        with self.delivery:
            return self._send_one()

    def _send_one(self):
        with self.lock, self.db:
            row = self.db.execute("""SELECT data FROM audit WHERE data LIKE '%"PENDING"%'
                                   ORDER BY rowid LIMIT 1""").fetchone()
            if not row:
                return False
            item = json.loads(row[0])
            t = self.clock()
            deadline = datetime.fromisoformat(item['expires_at'])
            at = datetime.fromisoformat(item['scheduled_at'])
            r = self.db.execute('SELECT * FROM plans WHERE id=?',(item['schedule_id'],)).fetchone()
            if not r or not r['enabled'] or datetime.fromisoformat(r['updated']) > at or (
                    r['time'] != at.strftime('%H:%M') or r['target_g'] != item['target_g']):
                self._save(item,'CANCELLED','计划已变更，未发送')
                return True
            if not at <= t < deadline:
                self._save(item,'EXPIRED','已过期，未补发')
                return True
            # tick may straddle the minute boundary or a network wait.
            self._refresh()
            snap = self.snapshot()
            params = dict(kind='DUE', notice_id=item['notice_id'], rev=snap['rev'],
                          next_utc=snap['next_utc'], due_utc=int(at.timestamp()),
                          target_g=item['target_g'], expires_utc=int(deadline.timestamp()))
            item['sent_at'] = t.isoformat()
            item['rev'] = snap['rev']
            self._save(item,'SENDING','正在请求，未确认送达')
        result = checked(self.call,params)
        with self.lock, self.db:
            if result == 'ACTUATOR_LOCKED':
                self._save(item,'DEVICE_LOCKED','请求已送达，设备已响应。执行器锁定，未出粮')
            else:
                self._save(item,'NO_REPLY','未取得匹配的设备回执 · '+result)
        return True


class Handler(server.Handler):
    def route(self):
        path = urlsplit(self.path).path
        s = self.server.store
        if self.headers.get('Origin') not in (None,'https://servicewechat.com') or self.headers.get('Host') != '127.0.0.1:8768':
            return self.error(403, '仅允许本地隧道客户端')
        local = isinstance(s, staging.StagingPlans)
        mode = staging.MODE if local else MODE
        if local and path == '/api/status' and self.command == 'GET':
            return dict(source=mode, schedule_mode=mode, cloud_dispatch=False,
                        connection='UNKNOWN', simulation_allowed=False, actuator_available=False,
                        restriction='预部署 · 仅本地保存，尚未同步', capabilities=server.CAPABILITIES)
        if path == '/api/feed':
            return self.error(403, 'C07 仅接收计划通知，手动模拟请切换独立演示')
        if path == '/api/c07/plans' and self.command == 'GET':
            with s.lock:
                return dict(mode=mode, cloud_dispatch=not local, snapshot=s.snapshot(), rows=s.plans())
        if self.command != 'GET':
            if self.headers.get('X-C07') != mode or not path.startswith('/api/c07/schedules'):
                return self.error(403, '需要 C07 计划客户端')
            self.path = path.replace('/api/c07/', '/api/', 1)
        obj = super().route()
        if path == '/health':
            obj.update(simulation_only=False, schedule_mode=mode, cloud_dispatch=not local, actuator_available=False)
        if path == '/api/status' and self.code == 200:
            obj.update(simulation_allowed=False,restriction='真实计划通知，执行器锁定')
        return obj


def worker(stop, signal, action, delay):
    while not stop.is_set():
        signal.wait(delay)
        if stop.is_set():
            break
        signal.clear()
        try:
            action()
        except Exception:
            print('C07 worker error; inspect local storage',flush=True)
            stop.wait(1)


def serve_staging(path):
    os.umask(0o077)
    with server.ThreadingHTTPServer(('127.0.0.1',8768),Handler) as http:
        http.mode = staging.MODE
        http.store = staging.StagingPlans(path)
        print('C07 STAGING 127.0.0.1:8768 cloud_dispatch=false',flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db')
    p.add_argument('--prompt', action='store_true')
    checks=p.add_mutually_exclusive_group()
    checks.add_argument('--staging', action='store_true', help='Local plan CRUD only, dedicated database')
    checks.add_argument('--model',action='store_true')
    checks.add_argument('--probe', action='store_true',help='Send one real cloud PROBE (requires approval)')
    args = p.parse_args()
    if args.staging:
        if args.prompt or not args.db:
            p.error('--staging requires --db and does not accept credentials')
        return serve_staging(args.db)
    if args.prompt:
        cloud.prompt()
    try:
        query,auth = cloud.config()
    except cloud.CloudError as exc:
        raise SystemExit("Product authorization: "+str(exc)) from None
    print("HTTP authorization remaining seconds",int(parse_qs(auth)["et"][0])-int(time.time()))
    if args.model:
        return inspect_model()
    if args.probe:
        result = checked(invoke, dict(kind='PROBE',notice_id=uuid.uuid4().hex,rev=0,
            next_utc=0,due_utc=0,target_g=0,expires_utc=int(time.time())+30))
        print('C07 PROBE',result)
        raise SystemExit(0 if result=='PROBE_LOCKED' else 1)
    if not args.db:
        p.error('Use --db with a dedicated SQLite path')
    os.umask(0o077)
    with server.ThreadingHTTPServer(('127.0.0.1',8768),Handler) as http:
        s = RemotePlans(Path(args.db),hashlib.sha256(query.encode()).hexdigest())
        http.mode, http.store = 'LIVE',s
        stop = threading.Event()
        def drain():
            while not stop.is_set() and s.send_one():
                pass
        jobs = [(server.schedule,(stop,s)), (worker,(stop,s.dispatch,drain,1)),
                (worker,(stop,s.changed,s.sync,30))]
        threads = [threading.Thread(target=f,args=a,daemon=True) for f,a in jobs]
        for th in threads:
            th.start()
        print('C07 LIVE_LOCKED 127.0.0.1:8768',flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
            s.changed.set()
            s.dispatch.set()
            for th in threads:
                th.join(9)


if __name__ == '__main__':
    main()
