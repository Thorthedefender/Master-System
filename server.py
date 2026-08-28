#!/usr/bin/env python3
"""Master System: self-hosted owner command center.

Single-container runtime. SQLite-backed state, filesystem/doc inspection, safe
proposal/decision workflows, local backups, and a read-only project inspector.
Dangerous execution/deployment/model actions remain explicitly gated off.
"""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import json, os, sqlite3, uuid, datetime, hashlib, re, shutil, subprocess

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "apps" / "master-system" / "web"
DOCS = ROOT / "docs"
CONTRACTS = ROOT / "apps" / "master-system" / "route-contracts"
DEV_DATA = ROOT / "apps" / "master-system" / "dev-data"
STATE_DIR = Path(os.environ.get("MASTER_DATA_DIR", str(ROOT / ".master-runtime")))
STATE_DIR.mkdir(parents=True, exist_ok=True)
DB = STATE_DIR / "master.db"
MAX_BODY = 2_000_000


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()

def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    c=db(); c.executescript('''
    CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY, created_at TEXT, action TEXT, target TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, created_at TEXT, title TEXT, summary TEXT, status TEXT, risk TEXT, target TEXT);
    CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, created_at TEXT, area TEXT, title TEXT, body TEXT);
    CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, created_at TEXT, title TEXT, area TEXT, status TEXT, priority TEXT, source TEXT);
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created_at TEXT, kind TEXT, target TEXT, status TEXT, result TEXT);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
    '''); c.commit(); c.close()
init_db()


def q(sql,args=()):
    c=db(); rows=c.execute(sql,args).fetchall(); c.close(); return [dict(r) for r in rows]
def one(sql,args=()):
    r=q(sql,args); return r[0] if r else None
def write(sql,args=()):
    c=db(); c.execute(sql,args); c.commit(); c.close()

def load_json(p, default=None):
    try: return json.loads(p.read_text(encoding='utf-8'))
    except Exception: return default

def all_contracts():
    out=[]
    for p in sorted(CONTRACTS.glob('*.json')):
        d=load_json(p,{}) or {}; d['_file']=str(p.relative_to(ROOT)).replace('\\','/')
        out.append(d)
    return out

def route_registry():
    base=WEB/'routes'/'master'; routes=[]
    for p in sorted(base.rglob('index.html')):
        rel=p.relative_to(base).as_posix(); route='/master' + ('' if rel=='index.html' else '/'+rel[:-10].rstrip('/'))
        key=route.lstrip('/').replace('/','-') or 'master'
        contract=next((c for c in all_contracts() if c.get('route')==route),{})
        routes.append({'route':route,'file':str(p.relative_to(ROOT)).replace('\\','/'),'title':contract.get('title',route),'status':contract.get('status','implemented'),'contract':bool(contract)})
    return routes

def roadmap_snapshot():
    r=load_json(ROOT/'full-roadmap.json',{}) or {}
    return {'versions':len(r.get('versions',[])) if isinstance(r,dict) else 0,'current_slice':'v015-p3-s8','current_version':'v0.1.5','status':'owner_review_lock','next_version':'v0.2.x'}

def project_files():
    files=[]
    roots=[ROOT/'apps',ROOT/'services',ROOT/'docs']
    for base in roots:
        if not base.exists(): continue
        for p in base.rglob('*'):
            if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts:
                try: size=p.stat().st_size
                except OSError: size=0
                files.append({'path':str(p.relative_to(ROOT)).replace('\\','/'),'size':size,'ext':p.suffix.lower()})
    return sorted(files,key=lambda x:x['path'])

def snapshot():
    dnt=load_json(DEV_DATA/'do-not-touch-yet.json',{}) or {}
    ai=load_json(DEV_DATA/'ai-handoff-boundary.json',{}) or {}
    return {'system':'Master System','platform':'Market Manager Platform','classification':'MY_EYES_ONLY','visibility':'private_owner_developer_only','runtime':'docker/local','safe_mode':True,'current_slice':roadmap_snapshot()['current_slice'],'current_version':roadmap_snapshot()['current_version'],'next_version':'v0.2.x','route_count':len(route_registry()),'contract_count':len(all_contracts()),'project_file_count':len(project_files()),'docs_count':len(project_files()),'do_not_touch_count':len(dnt.get('initial_entries',[])),'ai_mode':'proposal_only','ai_flow':ai.get('ai_flow'),'decisions':one('SELECT COUNT(*) n FROM decisions')['n'],'proposals':one('SELECT COUNT(*) n FROM proposals')['n'],'tasks':one("SELECT COUNT(*) n FROM tasks WHERE status!='done'")['n']}


def safe_path(rel):
    p=(ROOT/rel).resolve()
    return p if p==ROOT or ROOT in p.parents else None

def api(method,path,body):
    if path=='/api/health': return 200, {'ok':True,'service':'master-system','time':now(),'safe_mode':True,'storage':'sqlite'}
    if path=='/api/master/status': return 200,snapshot()
    if path=='/api/master/routes': return 200,{'items':route_registry(),'count':len(route_registry())}
    if path=='/api/master/apps': return 200,{'items':route_registry(),'count':len(route_registry())}
    if path=='/api/master/contracts': return 200,{'items':all_contracts(),'count':len(all_contracts())}
    if path=='/api/master/roadmap': return 200,roadmap_snapshot() | {'files':['full-roadmap.md','full-roadmap.json']}
    if path=='/api/master/docs':
        items=[f for f in project_files() if f['path'].startswith('docs/')]
        return 200,{'items':items,'count':len(items)}
    if path=='/api/master/dnt': return 200,load_json(DEV_DATA/'do-not-touch-yet.json',{})
    if path=='/api/master/ai':
        return 200,{'mode':'proposal_only','execution_enabled':False,'flow':load_json(DEV_DATA/'ai-handoff-boundary.json',{}).get('ai_flow'),'handoffs':load_json(DEV_DATA/'ai-handoff-boundary.json',{}).get('handoff_steps',[]),'queue':load_json(DEV_DATA/'ai-review-queue.json',{}),'proposals':q('SELECT * FROM proposals ORDER BY created_at DESC')}
    if path=='/api/master/decisions':
        if method=='GET': return 200,{'items':q('SELECT * FROM decisions ORDER BY created_at DESC LIMIT 200')}
        if method=='POST':
            if body.get('action') not in {'approve','reject','defer'}: return 400,{'error':'action must be approve, reject, or defer'}
            i=str(uuid.uuid4()); write('INSERT INTO decisions VALUES (?,?,?,?,?)',(i,now(),body['action'],str(body.get('target',''))[:240],str(body.get('note',''))[:2000])); return 201,{'ok':True,'item':one('SELECT * FROM decisions WHERE id=?',(i,))}
    if path=='/api/master/proposals':
        if method=='GET': return 200,{'items':q('SELECT * FROM proposals ORDER BY created_at DESC')}
        if method=='POST':
            title=str(body.get('title','')).strip(); summary=str(body.get('summary','')).strip()
            if not title or not summary:return 400,{'error':'title and summary are required'}
            i=str(uuid.uuid4()); write('INSERT INTO proposals VALUES (?,?,?,?,?,?,?)',(i,now(),title[:200],summary[:5000],'draft',str(body.get('risk','unknown'))[:40],str(body.get('target',''))[:240])); return 201,{'ok':True,'item':one('SELECT * FROM proposals WHERE id=?',(i,))}
    if path=='/api/master/tasks':
        if method=='GET': return 200,{'items':q('SELECT * FROM tasks ORDER BY created_at DESC')}
        title=str(body.get('title','')).strip()
        if not title:return 400,{'error':'title required'}
        i=str(uuid.uuid4()); write('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',(i,now(),title[:240],str(body.get('area','general'))[:80],str(body.get('status','todo'))[:40],str(body.get('priority','normal'))[:30],str(body.get('source','manual'))[:80])); return 201,{'ok':True,'item':one('SELECT * FROM tasks WHERE id=?',(i,))}
    if path=='/api/master/notes':
        if method=='GET': return 200,{'items':q('SELECT * FROM notes ORDER BY created_at DESC')}
        if not body.get('title') or not body.get('body'):return 400,{'error':'title and body required'}
        i=str(uuid.uuid4()); write('INSERT INTO notes VALUES (?,?,?,?,?)',(i,now(),str(body.get('area','general'))[:80],str(body['title'])[:200],str(body['body'])[:10000])); return 201,{'ok':True,'item':one('SELECT * FROM notes WHERE id=?',(i,))}
    if path=='/api/master/runs':
        if method=='GET': return 200,{'items':q('SELECT * FROM runs ORDER BY created_at DESC')}
        return 403,{'ok':False,'error':'execution is disabled; use proposals and owner decisions'}
    if path=='/api/master/settings':
        if method=='GET': return 200,{'items':q('SELECT * FROM settings ORDER BY key')}
        for k,v in (body or {}).items(): write('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(str(k),json.dumps(v)))
        return 200,{'ok':True}
    if path=='/api/master/backup':
        if method!='POST': return 405,{'error':'POST required'}
        backup_dir=STATE_DIR/'backups'; backup_dir.mkdir(exist_ok=True); stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S'); dest=backup_dir/f'master-state-{stamp}.db'; shutil.copy2(DB,dest)
        return 201,{'ok':True,'backup':str(dest.relative_to(STATE_DIR)).replace('\\','/'),'size':dest.stat().st_size}
    if path=='/api/master/files':
        qs=parse_qs(urlparse(path+'?').query)
    m=re.match(r'^/api/master/file\?path=(.*)$',path)
    return 404,{'ok':False,'error':'not found'}

# Backward-compatible API helper used by the repository smoke tests.
def api_payload(path, method, body=None):
    return api(method, path, body or {})

HTML='''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Master System</title><link rel="stylesheet" href="/assets/master.css"></head><body><div id="app"></div><script src="/assets/master.js"></script></body></html>'''

class H(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): print('[master]',fmt%args)
    def json(self,status,obj):
        raw=json.dumps(obj,indent=2,default=str).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def page(self):
        raw=HTML.encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path.startswith('/api/'):
            status,p=api('GET',u.path,{}); return self.json(status,p)
        if u.path.startswith('/assets/'):
            # Serve only the known Master web asset directory. Do not resolve the
            # request against a relative string because Docker/runtime cwd changes
            # can make an otherwise valid asset appear to be missing.
            rel = u.path[len('/assets/'):].lstrip('/')
            p = (WEB / rel).resolve()
            if WEB.resolve() in p.parents and p.is_file():
                raw=p.read_bytes()
                types={'.css':'text/css; charset=utf-8','.js':'application/javascript; charset=utf-8','.json':'application/json; charset=utf-8','.ico':'image/x-icon','.svg':'image/svg+xml'}
                ct=types.get(p.suffix.lower(),'application/octet-stream')
                self.send_response(200); self.send_header('Content-Type',ct); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            self.send_error(404)
            return
        if u.path=='/' or u.path.startswith('/master'): return self.page()
        self.send_error(404)
    def do_POST(self):
        u=urlparse(self.path); n=int(self.headers.get('Content-Length','0'))
        if n>MAX_BODY:return self.json(413,{'error':'payload too large'})
        try: body=json.loads(self.rfile.read(n) or b'{}')
        except Exception:return self.json(400,{'error':'invalid JSON'})
        status,p=api('POST',u.path,body); self.json(status,p)

if __name__=='__main__':
    host=os.environ.get('MASTER_HOST','0.0.0.0'); port=int(os.environ.get('MASTER_PORT','8000')); print(f'Master System: http://{host}:{port}/master'); ThreadingHTTPServer((host,port),H).serve_forever()
