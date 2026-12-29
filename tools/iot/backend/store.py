import json, re, sqlite3, uuid
from datetime import datetime, timezone, timedelta
from threading import RLock

# Asia/Shanghai since 1992, no Windows tzdata dependency.
CN = timezone(timedelta(hours=8), 'Asia/Shanghai')

def now():
    return datetime.now(CN)

CAPABILITIES = dict(min_target_g=5, max_target_g=20, default_target_g=20, step_g=1)
TARGET_ERROR = '目标重量须为 5–20 整克'

def grams(g):
    return type(g) is int and CAPABILITIES['min_target_g'] <= g <= CAPABILITIES['max_target_g']

def due(day, hm):
    return datetime.fromisoformat(str(day)+'T'+hm).replace(tzinfo=CN)

class Simulator:
    def decide(self, request, fault):
        if request.get('mode') != 'SIMULATED':
            return 'REJECTED', '实机锁定，仅允许模拟'
        if fault:
            return 'REJECTED', '模拟故障锁定'
        return 'ACCEPTED_SIMULATED', '已模拟受理，未出粮'

class Store:
    def __init__(self, path, clock=now, window=60, fault=False):
        if not 1 <= window <= 60:
            raise ValueError('window 1..60')
        self.clock, self.window, self.fault = clock, window, fault
        self.session = uuid.uuid4().hex
        self.adapter = Simulator()
        self.host = None
        self.lock = RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS plans(
          id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, target_g INTEGER,
          enabled INTEGER, updated TEXT);
        CREATE TABLE IF NOT EXISTS d01_ids(
          n INTEGER PRIMARY KEY AUTOINCREMENT, rid TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS audit(
          id TEXT PRIMARY KEY, plan INTEGER, data TEXT);
        """)

    def change(self, p, i=None, delete=False):
        with self.lock, self.db:
            if delete:
                cur = self.db.execute('DELETE FROM plans WHERE id=?',(i,))
            else:
                if not (isinstance(p.get('time'),str) and
                        re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',p['time'])
                        and grams(p.get('target_g')) and type(p.get('enabled')) is bool):
                    raise ValueError
                args = (p['time'],p['target_g'],p['enabled'],self.clock().isoformat())
                if i is None:
                    return dict(id=self.db.execute('INSERT INTO plans VALUES(NULL,?,?,?,?)',args).lastrowid)
                cur = self.db.execute('UPDATE plans SET time=?,target_g=?,enabled=?,updated=? WHERE id=?',args+(i,))
            if not cur.rowcount:
                raise KeyError
            return dict(id=i)

    def plans(self):
        with self.lock:
            t = self.clock()
            items = []
            for row in self.db.execute('SELECT * FROM plans ORDER BY time,id'):
                p = dict(row)
                p['stored_enabled'] = bool(p['enabled'])
                p['blocked_reason'] = None if grams(p['target_g']) else TARGET_ERROR
                p['enabled'] = p['stored_enabled'] and not p['blocked_reason']
                d = due(t.date(),p['time'])
                if d <= t:
                    d += timedelta(days=1)
                p['next'] = d.isoformat() if p['enabled'] else None
                last = self.db.execute('SELECT data FROM audit WHERE plan=? ORDER BY rowid DESC LIMIT 1',(p['id'],)).fetchone()
                p['last'] = json.loads(last[0]) if last else None
                items.append(p)
            return items

    def get(self, rid):
        with self.lock:
            row = self.db.execute('SELECT data FROM audit WHERE id=?',(rid,)).fetchone()
            if not row:
                raise KeyError
            return json.loads(row[0])

    def events(self, week=False):
        with self.lock:
            sql = 'SELECT data FROM audit ORDER BY rowid DESC'
            if not week:
                sql += ' LIMIT 50'
            start = str(self.clock().date()-timedelta(days=6))
            return [x for x in map(lambda r:json.loads(r[0]),self.db.execute(sql))
                    if not week or x['created_at'][:10]>=start]

    def feed(self, p, plan=None, scheduled=None):
        rid = p.get('request_id')
        if not isinstance(rid,str) or not re.fullmatch('[a-zA-Z0-9_-]{1,80}',rid) or (plan is None and rid.startswith('timer-')):
            raise ValueError
        with self.lock, self.db:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                return self.get(rid)
            except KeyError:
                pass
            t = self.clock()
            raw_exp = p.get('expires_at')
            if not isinstance(raw_exp, str):
                raise ValueError
            exp = datetime.fromisoformat(raw_exp.replace('Z','+00:00'))
            if exp.tzinfo is None:
                raise ValueError
            g = p.get('target_g')
            delay = (t-scheduled).total_seconds() if scheduled else None
            if exp <= t:
                state,reason = 'EXPIRED','请求已过期'
            elif not grams(g):
                state,reason = 'REJECTED',TARGET_ERROR
            elif exp > t+timedelta(seconds=120):
                state,reason = 'REJECTED','有效期最多 120 秒'
            else:
                try:
                    state,reason = self.adapter.decide(p,self.fault)
                except Exception:
                    state,reason = 'FAILED','模拟处理失败'
            event = dict(request_id=rid,source='SCHEDULE' if plan else 'MANUAL',
                         mode='SIMULATED',session_id=self.session,created_at=t.isoformat(),
                         expires_at=exp.isoformat(),schedule_id=plan,target_g=g if type(g) is int else None,
                         scheduled_at=scheduled.isoformat() if scheduled else None,
                         delay_s=delay,status=state,reason=reason)
            if self.host and state=='ACCEPTED_SIMULATED':
                number=self.db.execute('INSERT INTO d01_ids(rid) VALUES(?)',(rid,)).lastrowid
                try:
                    d=self.host.run(event,number)
                    event['d01']=d
                    if d['decision']!='ACCEPTED':
                        event.update(status='EXPIRED' if d['reason']=='Expired' else 'REJECTED',
                                     reason='D01 模拟拒绝 · '+d['reason'])
                    elif d['result']['status']=='COMPLETED':
                        event.update(reason='D01 模拟完成，未实际出粮')
                    else:
                        event.update(status='FAILED',reason='D01 模拟未完成 · '+d['result']['reason'])
                except Exception:
                    event.update(status='FAILED',reason='D01 模拟接口不可用')
            self.db.execute('INSERT INTO audit VALUES(?,?,?)',(rid,plan,json.dumps(event)))
            return event

    def tick(self):
        with self.lock:
            t = self.clock()
            for p in self.db.execute('SELECT * FROM plans WHERE enabled=1'):
                if not grams(p['target_g']):
                    continue
                d = due(t.date(),p['time'])
                if not (datetime.fromisoformat(p['updated']) <= d <= t < d+timedelta(seconds=self.window)):
                    continue
                rid = f"timer-{p['id']}-{d:%Y%m%d%H%M}"
                if not self.db.execute('SELECT 1 FROM audit WHERE id=?',(rid,)).fetchone():
                    self.feed(dict(request_id=rid,target_g=p['target_g'],mode='SIMULATED',
                                   expires_at=(d+timedelta(seconds=self.window)).isoformat()),p['id'],d)
