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
from contextlib import closing
from contextvars import ContextVar
from services.system.msc_master_inspection import (INSPECTION_PATH, inspect_status,
    UnsupportedInspectionVersion, InvalidVersionedInspectionPage)
from services.system.msc_master_state_export import EXPORT_PATH, export_http
from services.system.msc_master_record_integrity import inspect_record, repair_preview, strict_object, INTEGRITY_PATH
from services.system.msc_master_reconstruction import RECONSTRUCTION_PATH, reconstruction_http
from services.system.msc_master_lab_registry import LAB_REGISTRY_PATH, registry_report
from services.system.msc_master_lab_request import LAB_REQUEST_PATH, request_http
from services.system.msc_master_lab_result import LAB_RESULT_PATH, result_http
from services.system.msc_master_coverage import COVERAGE_PATH, coverage_report
from services.system.msc_master_pr36_integration import PATH as PR36_MAP_PATH, integration_report
from services.system.msc_master_architecture_acceptance import ARCHITECTURE_PATH, acceptance_report

from services.system.msc_master_ownership import claim_entrypoint, owned_path, state_root, OwnershipError
from services.system.msc_master_startup_migrations import BASE, apply_startup_migrations
from services.system.msc_master_config import startup_value, startup_snapshot
from services.system.msc_master_feature_matrix import FEATURE_PATH, MATRIX, enabled_features
from services.system.msc_component_contracts import CATALOG_PATH as COMPONENT_CONTRACT_PATH, contract_report
from services.system.msc_master_config_provenance import PROVENANCE_PATH, configuration_provenance
from services.system.msc_master_config_rollout import ROLLOUT_PATH
from services.system.msc_master_entrypoint import CONTRACT_PATH, runtime_contract, serve_master
from services.system.msc_master_inventory import INVENTORY_PATH, component_inventory
from services.system.msc_master_topology import TOPOLOGY_PATH, topology_report
from services.system.msc_master_capabilities import CATALOG_PATH, REGISTRY
from services.system.msc_master_compatibility import COMPATIBILITY_PATH, compatibility_report
from services.system.msc_master_readiness import READINESS_PATH, unmanaged_snapshot, liveness_probe_contract
from services.system.msc_master_lifecycle import LIFECYCLE_PATH, unmanaged_lifecycle
from services.system.msc_capability_health import HEALTH_MATRIX_PATH, capability_health
from services.system.msc_master_degraded_policy import POLICY_PATH, WORLD_READ, degraded_policy, independent_world_read

ROOT = Path(__file__).resolve().parent
if __name__ == "__main__":
    claim_entrypoint("server", ROOT)
WEB = ROOT / "apps" / "master-system" / "web"
ASSETS = WEB / "assets"
DOCS = ROOT / "docs"
CONTRACTS = ROOT / "apps" / "master-system" / "route-contracts"
DEV_DATA = ROOT / "apps" / "master-system" / "dev-data"
STATE_DIR = state_root(ROOT)
STATE_DIR.mkdir(parents=True, exist_ok=True)
DB = owned_path(STATE_DIR, "server", "master.db")
MAX_BODY = 2_000_000


def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()

_INSPECTION_READ = ContextVar('master_inspection_read', default=False)

def db():
    if _INSPECTION_READ.get():
        c = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True, timeout=.5)
        try:
            c.execute('PRAGMA query_only=ON')
            if c.execute('PRAGMA query_only').fetchone()[0] != 1:
                raise sqlite3.OperationalError('inspection_read_only_unavailable')
        except BaseException:
            c.close()
            raise
    else:
        c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    return apply_startup_migrations(DB, (BASE,), allow_create=True)
init_db()


def q(sql,args=()):
    with closing(db()) as c:
        return [dict(r) for r in c.execute(sql,args).fetchall()]
def one(sql,args=()):
    r=q(sql,args); return r[0] if r else None
def write(sql,args=()):
    with closing(db()) as c, c:
        c.execute(sql,args)

# The first scan is created lazily after the DB helpers are defined.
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

def capability_registry():
    """Build a deterministic capability inventory from route files + contracts + actual runtime code paths."""
    contracts=all_contracts()
    by_route={c.get('route'):c for c in contracts if c.get('route')}
    # Routes handled by the current functional frontend rather than placeholder HTML shells.
    functional_ui={
        '/master/dashboard','/master/node','/master/control','/master/ingest','/master/people',
        '/master/handoff-lab','/master/updates','/master/fabrics','/master/brain',
        '/master/memory','/master/world','/master/attention','/master/decision',
        '/master/homeostasis','/master/skills','/master/capabilities','/master/audit',
        '/master/learning','/master/medical','/master/financial','/master/calendar','/master/generators','/master/migrations','/master/remote','/master/notifications','/master/connector',
    }
    base=WEB/'routes'/'master'
    rows=[]
    for p in sorted(base.rglob('index.html')) if base.exists() else []:
        rel=p.relative_to(base).as_posix()
        route='/master' + ('' if rel=='index.html' else '/'+rel[:-10].rstrip('/'))
        c=by_route.get(route,{})
        contract_status=str(c.get('status','missing_contract'))
        role=str(c.get('page_role',''))
        if route in functional_ui:
            impl='implemented'
        elif any(token in role.lower() for token in ('placeholder','shell','planned','deferred')):
            impl='placeholder'
        else:
            # A route page exists but is not wired into the functional frontend.
            impl='shell'
        if contract_status in {'placeholder_contract','planned_structure_only','deferred_roadmap_drift','shell'} and impl=='implemented':
            impl='implemented_with_placeholder_contract'
        rows.append({
            'route':route,'title':c.get('title',route),'contract_status':contract_status,
            'contract_file':c.get('_file'),'page_file':str(p.relative_to(ROOT)).replace('\\','/'),
            'page_role':role,'implementation_status':impl,'health_status':'unknown',
            'classification':c.get('classification'),'scope':c.get('scope'),
            'evidence':{'route_file_exists':True,'contract_exists':bool(c),'functional_ui_wiring':route in functional_ui}
        })
    return rows

def scan_capabilities():
    rows=capability_registry(); ts=now()
    # Enrich with latest health observations where the target is the route.
    latest=latest_health() or {}; checks=latest.get('checks',[])
    health_by_target={x.get('target'):x.get('status') for x in checks if x.get('integrity_status') == 'validated'}
    for r in rows:
        r['health_status']=health_by_target.get(r['route'],'unknown')
    c=db()
    c.execute('DELETE FROM capabilities')
    c.executemany('INSERT INTO capabilities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',[
        (r['route'],r['title'],r['contract_status'],r['contract_file'],r['page_file'],r['page_role'],
         r['implementation_status'],r['health_status'],r['classification'],r['scope'],json.dumps(r['evidence'],default=str),ts)
        for r in rows
    ])
    c.commit(); c.close()
    return rows

def latest_capabilities(*, limit=None):
    rows=q('SELECT * FROM capabilities ORDER BY route' + (' LIMIT ?' if limit is not None else ''), (limit,) if limit is not None else ())
    return [inspect_record('capabilities', r) for r in rows]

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

IGNORED_DIRS={'.git','__pycache__','.pytest_cache','.mypy_cache','.venv','venv','node_modules',
              '.next','.nuxt','dist','build','.idea','.vscode','.master-runtime','coverage'}
IGNORED_FILES={'.DS_Store','Thumbs.db'}
TEXT_EXTS={'.py','.js','.ts','.tsx','.jsx','.css','.html','.md','.json','.yaml','.yml','.toml',
           '.ini','.txt','.sh','.ps1','.cmd','.sql','.env.example','.xml','.csv'}
def category_for(rel):
    parts=Path(rel).parts
    if parts and parts[0]=='apps': return 'app'
    if parts and parts[0]=='services': return 'service'
    if parts and parts[0]=='docs': return 'documentation'
    if parts and parts[0] in {'tests','test'}: return 'test'
    if parts and parts[0] in {'scripts','tools'}: return 'tooling'
    if parts and parts[0] in {'CLEANUP','_archive','archive'}: return 'archive'
    if rel in {'Dockerfile','docker-compose.yml','.dockerignore'} or rel.endswith(('.dockerfile',)): return 'infrastructure'
    return 'project'

def scan_project():
    started=now(); items=[]; dirs=0; total=0
    for p in ROOT.rglob('*'):
        try:
            rel=p.relative_to(ROOT).as_posix()
        except ValueError: continue
        if any(part in IGNORED_DIRS for part in p.parts) or p.name in IGNORED_FILES:
            continue
        if p.is_dir():
            dirs+=1; continue
        try:
            st=p.stat()
            digest=hashlib.sha256()
            with p.open('rb') as f:
                for chunk in iter(lambda:f.read(1024*1024),b''): digest.update(chunk)
            size=st.st_size; total+=size
            items.append({'path':rel,'kind':'file','size':size,'mtime':st.st_mtime,
                          'sha256':digest.hexdigest(),'extension':p.suffix.lower(),
                          'category':category_for(rel)})
        except (OSError,PermissionError): continue
    manifest=''.join(f"{x['path']}|{x['size']}|{x['sha256']}\n" for x in sorted(items,key=lambda x:x['path']))
    mh=hashlib.sha256(manifest.encode()).hexdigest()
    sid=str(uuid.uuid4()); ts=now()
    c=db()
    c.execute('INSERT INTO scans VALUES (?,?,?,?,?,?,?,?)',(sid,ts,str(ROOT),len(items),dirs,total,mh,'complete'))
    c.execute('DELETE FROM project_items')
    c.executemany('INSERT INTO project_items VALUES (?,?,?,?,?,?,?,?)',
                  [(x['path'],x['kind'],x['size'],x['mtime'],x['sha256'],x['extension'],x['category'],ts) for x in items])
    c.commit(); c.close()
    issues=[]
    # Detect common structural problems instead of pretending documentation is evidence.
    required=[('server.py','missing_runtime'),('apps/master-system/web/assets/master.js','missing_frontend_js'),
              ('apps/master-system/web/assets/master.css','missing_frontend_css')]
    existing={x['path'] for x in items}
    for path,code in required:
        if path not in existing: issues.append(('error',code,path,f'Required runtime file is missing: {path}'))
    for p in [x['path'] for x in items if x['extension'] in {'.json','.yaml','.yml'}]:
        if p.endswith('.json'):
            try: json.loads((ROOT/p).read_text(encoding='utf-8'))
            except Exception as e: issues.append(('warning','invalid_json',p,f'JSON could not be parsed: {e}'))
    c=db()
    c.executemany('INSERT INTO scan_issues VALUES (?,?,?,?,?,?)',
                  [(str(uuid.uuid4()),sid,*i) for i in issues])
    c.commit(); c.close()
    return {'id':sid,'created_at':ts,'file_count':len(items),'dir_count':dirs,'total_bytes':total,
            'manifest_hash':mh,'status':'complete','issues':len(issues)}

def latest_scan():
    return one('SELECT * FROM scans ORDER BY created_at DESC LIMIT 1')


def create_issue(severity, source, code, title, target, message, evidence):
    existing=one("SELECT * FROM issues WHERE code=? AND target=? AND status='open'",(code,target))
    ts=now()
    if existing:
        write('UPDATE issues SET updated_at=?, severity=?, message=?, evidence=? WHERE id=?',(ts,severity,message,json.dumps(evidence,default=str),existing['id']))
        return existing['id']
    i=str(uuid.uuid4())
    write('INSERT INTO issues VALUES (?,?,?,?,?,?,?,?,?,?,?)',(i,ts,ts,severity,'open',source,code,title[:240],target[:240],message[:2000],json.dumps(evidence,default=str)))
    return i

def resolve_issue(code,target):
    write("UPDATE issues SET status='resolved', updated_at=? WHERE code=? AND target=? AND status='open'",(now(),code,target))

def run_health():
    started=datetime.datetime.now(datetime.timezone.utc)
    checks=[]
    def check(name,status,severity,target,message,evidence=None):
        checks.append((name,status,severity,target,message,evidence or {}))
    # Runtime fundamentals
    check('database','pass' if DB.is_file() else 'fail','critical','sqlite',
          'SQLite state database is available' if DB.is_file() else 'SQLite state database is missing',{'path':str(DB),'size':DB.stat().st_size if DB.is_file() else 0})
    for label,path in [('master.css',ASSETS/'master.css'),('master.js',ASSETS/'master.js')]:
        ok=path.is_file() and path.stat().st_size>0
        check('asset:'+label,'pass' if ok else 'fail','critical',f'/assets/{label}',
              'Asset exists and is non-empty' if ok else 'Asset is missing or empty',{'path':str(path),'size':path.stat().st_size if path.exists() else 0})
    routes=route_registry()
    check('route_registry','pass' if routes else 'warn','warning','/master',f'{len(routes)} route entries discovered',{'count':len(routes)})
    contracts=all_contracts()
    missing_contracts=[r['route'] for r in routes if not r['contract']]
    check('route_contracts','pass' if not missing_contracts else 'warn','warning','route-contracts',
          'All discovered routes have contracts' if not missing_contracts else f'{len(missing_contracts)} discovered routes lack contracts',{'missing':missing_contracts[:100],'count':len(missing_contracts)})
    scan=latest_scan()
    check('state_scan','pass' if scan and scan.get('status')=='complete' else 'fail','critical','repository',
          'Repository state scan is complete' if scan and scan.get('status')=='complete' else 'Repository state scan is unavailable',{'scan':scan})
    # Validate the current API model without network recursion.
    status_payload=snapshot()
    check('runtime_snapshot','pass' if status_payload.get('safe_mode') else 'fail','critical','/api/master/status',
          'Master snapshot is readable and safe mode is enabled' if status_payload.get('safe_mode') else 'Safe mode is disabled',{'safe_mode':status_payload.get('safe_mode')})
    failures=[x for x in checks if x[1]=='fail']; warnings=[x for x in checks if x[1]=='warn']
    overall='failed' if failures else ('degraded' if warnings else 'healthy')
    elapsed=int((datetime.datetime.now(datetime.timezone.utc)-started).total_seconds()*1000)
    rid=str(uuid.uuid4()); ts=now(); summary={'checks':len(checks),'passed':sum(x[1]=='pass' for x in checks),'warnings':len(warnings),'failures':len(failures)}
    write('INSERT INTO health_runs VALUES (?,?,?,?,?)',(rid,ts,overall,json.dumps(summary),elapsed))
    c=db(); c.executemany('INSERT INTO health_checks VALUES (?,?,?,?,?,?,?,?,?)',[(str(uuid.uuid4()),rid,ts,x[0],x[1],x[2],x[3],x[4],json.dumps(x[5],default=str)) for x in checks]); c.commit(); c.close()
    for x in checks:
        name,status,severity,target,message,evidence=x
        code='health_'+name.replace(':','_').replace('/','_')
        if status in {'fail','warn'}:
            create_issue('critical' if severity=='critical' and status=='fail' else 'warning','health',code,name.replace(':',' ').title(),target,message,evidence)
        else:
            resolve_issue(code,target)
    return {'run':one('SELECT * FROM health_runs WHERE id=?',(rid,)),
            'checks':q('SELECT * FROM health_checks WHERE run_id=? ORDER BY status DESC,name',(rid,)),
            'overall':overall}

def latest_health(*, limit=None):
    # One read-only snapshot, not an inferred aggregate across separate reads.
    cap = 2000 if limit is None else limit
    if type(cap) is not int or not 1 <= cap <= 2000:
        raise ValueError('invalid_health_read_limit')
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True,timeout=.5)) as c:
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA query_only=ON')
        c.execute('BEGIN')
        raw=c.execute('SELECT * FROM health_runs ORDER BY created_at DESC,id LIMIT 1').fetchone()
        if raw is None: return None
        run=dict(raw)
        checked_run=inspect_record('health_runs',run)
        if checked_run['integrity_status'] != 'validated':
            return {'run':None,'checks':[],'status':'integrity_held','quarantine':checked_run,
                    'summary_integrity_verified':False,'refresh_required':True}
        total=c.execute('SELECT COUNT(*) FROM health_checks WHERE run_id=?',(run['id'],)).fetchone()[0]
        checks=[inspect_record('health_checks',dict(row)) for row in c.execute(
            'SELECT * FROM health_checks WHERE run_id=? ORDER BY name,id LIMIT ?',(run['id'],cap))]
    held=sum(row['integrity_status'] != 'validated' for row in checks)
    if held or total != len(checks):
        return {'run':None,'checks':checks,'status':'integrity_held' if held else 'partial_scope',
                'quarantined_check_count':held,'total_check_count':total,
                'summary_integrity_verified':False,'refresh_required':True}
    counts={'checks':len(checks),'passed':0,'warnings':0,'failures':0}
    for row in checks:
        counts[{'pass':'passed','warn':'warnings','fail':'failures'}[row['status']]]+=1
    declared=strict_object(run['summary'])
    if any(declared[key]!=value for key,value in counts.items()):
        return {'run':None,'checks':checks,'status':'integrity_held',
                'reason':'health_summary_does_not_match_checks','total_check_count':total,
                'summary_integrity_verified':False,'refresh_required':True}
    return {'run':checked_run,'checks':checks,'status':'validated',
            'total_check_count':total,'summary_integrity_verified':True}


def sync_work():
    """Materialize detected operational gaps into the existing issue/task/proposal queues.
    Idempotent: repeated syncs never create duplicate open work for the same source.
    """
    # Capability gaps -> issues. Keep existing manually-created issues intact.
    caps=latest_capabilities()
    for c in caps:
        if c.get('integrity_status') != 'validated': continue
        impl=c.get('implementation_status','unknown')
        contract=c.get('contract_status','')
        if impl in {'implemented','healthy'} and contract not in {'placeholder_contract','planned_structure_only','deferred_roadmap_drift'}:
            continue
        route=c.get('route','')
        if not route: continue
        code='capability_gap'
        existing=one("SELECT id FROM issues WHERE code=? AND target=? AND status='open'",(code,route))
        if not existing:
            sev='high' if impl in {'placeholder','shell'} else 'warning'
            create_issue(sev,'capability',code,f'Capability gap: {route}',route,
                         f'Capability is classified as {impl}; contract status is {contract or "missing"}.',c)
    # Health warnings/failures -> issues. Use latest check rows only.
    lh=latest_health()
    if lh:
        for h in lh['checks']:
            if h.get('integrity_status') != 'validated': continue
            if h.get('status') in {'warn','fail'}:
                code='health_'+h.get('name','unknown').replace(':','_').replace('/','_')
                create_issue('critical' if h.get('status')=='fail' and h.get('severity')=='critical' else 'warning',
                             'health',code,h.get('name','Health check'),h.get('target',''),h.get('message',''),h.get('evidence',{}))
    # Open issues -> tasks.
    for i in q("SELECT * FROM issues WHERE status='open' ORDER BY updated_at DESC"):
        source=f"issue:{i['id']}"
        if not one("SELECT id FROM tasks WHERE source=? AND status!='done'",(source,)):
            write('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',(str(uuid.uuid4()),now(),i['title'],'issue', 'todo', i['severity'], source))
    # Tasks generated from issues -> draft proposals. Manual tasks remain untouched.
    for t in q("SELECT * FROM tasks WHERE status NOT IN ('done','cancelled') AND source LIKE 'issue:%'"):
        target=f"task:{t['id']}"
        if not one("SELECT id FROM proposals WHERE target=? AND status NOT IN ('rejected','completed')",(target,)):
            write('INSERT INTO proposals VALUES (?,?,?,?,?,?,?)',(str(uuid.uuid4()),now(),
                  f"Resolve: {t['title']}",
                  f"Resolve the linked operational issue through a controlled, testable change. Source task: {t['id']}",
                  'draft',t.get('priority','unknown'),target))
    return work_summary()

def work_summary():
    return {
        'open_issues':one("SELECT COUNT(*) n FROM issues WHERE status='open'")['n'],
        'open_tasks':one("SELECT COUNT(*) n FROM tasks WHERE status NOT IN ('done','cancelled')")['n'],
        'draft_proposals':one("SELECT COUNT(*) n FROM proposals WHERE status='draft'")['n'],
        'approved_proposals':one("SELECT COUNT(*) n FROM proposals WHERE status='approved'")['n'],
        'generated_tasks':one("SELECT COUNT(*) n FROM tasks WHERE source LIKE 'issue:%'")['n'],
        'generated_proposals':one("SELECT COUNT(*) n FROM proposals WHERE target LIKE 'task:%'")['n']
    }

if latest_scan() is None:
    scan_project()
if not one('SELECT route FROM capabilities LIMIT 1'):
    scan_capabilities()

def snapshot():
    dnt=load_json(DEV_DATA/'do-not-touch-yet.json',{}) or {}
    ai=load_json(DEV_DATA/'ai-handoff-boundary.json',{}) or {}
    scan=latest_scan()
    file_count=scan['file_count'] if scan else 0
    return {'system':'Master System','platform':'MSC Owner Platform',
            'classification':'MY_EYES_ONLY','visibility':'private_owner_developer_only',
            'runtime':'docker/local','safe_mode':True,
            'current_slice':roadmap_snapshot()['current_slice'],'current_version':roadmap_snapshot()['current_version'],
            'next_version':'v0.2.x','route_count':len(route_registry()),'contract_count':len(all_contracts()),
            'project_file_count':file_count,'docs_count':one("SELECT COUNT(*) n FROM project_items WHERE category='documentation'")['n'] if scan else 0,
            'do_not_touch_count':len(dnt.get('initial_entries',[])),'ai_mode':'proposal_only',
            'ai_flow':ai.get('ai_flow'),'decisions':one('SELECT COUNT(*) n FROM decisions')['n'],
            'proposals':one('SELECT COUNT(*) n FROM proposals')['n'],
            'tasks':one("SELECT COUNT(*) n FROM tasks WHERE status!='done'")['n'],
            'last_scan':scan,'health':(latest_health() or {}).get('run')}


def safe_path(rel):
    p=(ROOT/rel).resolve()
    return p if p==ROOT or ROOT in p.parents else None

def api(method,path,body,query=""):
    if path == ARCHITECTURE_PATH:
        if method != 'GET': return 405, {'ok':False,'error':'architecture_acceptance_read_only'}
        if query: return 400, {'ok':False,'error':'invalid_architecture_query'}
        return 200, acceptance_report('server',ROOT)
    if path == PR36_MAP_PATH:
        if method != 'GET': return 405, {'ok':False,'error':'integration_map_read_only'}
        if query: return 400, {'ok':False,'error':'invalid_integration_map_query'}
        return 200, integration_report(ROOT,'server')
    if path == COVERAGE_PATH:
        if method != 'GET': return 405, {'ok':False,'error':'coverage_read_only'}
        try: return 200, coverage_report('server', ROOT, query)
        except ValueError: return 400, {'ok':False,'error':'invalid_coverage_query'}
    if path == LAB_RESULT_PATH:
        return (403 if method == 'POST' else 405), {'ok':False,'error':'lab_result_review_http_only'}
    if path == LAB_REQUEST_PATH:
        return (403 if method == 'POST' else 405), {'ok':False,'error':'lab_request_preview_http_only'}
    if path == LAB_REGISTRY_PATH:
        if method != 'GET': return 405, {'ok':False,'error':'lab_registry_read_only'}
        if query: return 400, {'ok':False,'error':'invalid_lab_registry_query'}
        return 200, registry_report()
    if path == INTEGRITY_PATH and method != 'GET':
        return 405, {'ok':False,'error':'integrity_preview_read_only'}
    if path == RECONSTRUCTION_PATH:
        return (403 if method == 'GET' else 405), {'ok':False,'error':'reconstruction_preview_only'}
    if path == EXPORT_PATH:
        return 403 if method == 'GET' else 405, {'ok':False,'error':'export_http_authorization_required' if method == 'GET' else 'export_read_only'}
    if method != 'GET':
        if path == INSPECTION_PATH:
            return 405, {'ok':False,'error':'inspection_read_only'}
        return _api(method,path,body)
    token = _INSPECTION_READ.set(True)
    try:
        if path == INTEGRITY_PATH:
            return 200, repair_preview(DB, query)
        if path == INSPECTION_PATH:
            return 200, inspect_status(DB, query)
        return _api(method,path,body)
    except UnsupportedInspectionVersion:
        return 400, {'ok':False,'error':'unsupported_inspection_version'}
    except InvalidVersionedInspectionPage:
        return 400, {'ok':False,'error':'invalid_inspection_page'}
    except ValueError:
        return 400, {'ok':False,'error':'invalid_inspection_query'}
    except (sqlite3.Error, OSError, OwnershipError):
        return 503, {'ok':False,'error':'inspection_unavailable'}
    finally:
        _INSPECTION_READ.reset(token)

def _api(method,path,body):
    if method not in {'GET','POST'}:
        return 405,{'error':'GET or POST required'}
    if path=='/api/health': return 200, {'ok':True,'service':'master-system','time':now(),'safe_mode':True,'storage':'sqlite'}
    if path=='/api/master/status': return 200,snapshot()
    if path=='/api/master/routes': return 200,{'items':route_registry(),'count':len(route_registry())}
    if path=='/api/master/apps': return 200,{'items':route_registry(),'count':len(route_registry())}
    if path=='/api/master/contracts': return 200,{'items':all_contracts(),'count':len(all_contracts())}
    if path=='/api/master/roadmap': return 200,roadmap_snapshot() | {'files':['full-roadmap.md','full-roadmap.json']}
    if path=='/api/master/docs':
        items=[f for f in project_files() if f['path'].startswith('docs/')]
        return 200,{'items':items,'count':len(items)}
    if path=='/api/master/health':
        if method=='GET': return 200, latest_health(limit=200) or {'run':None,'checks':[],'status':'not_observed','refresh_required':True}
        if method=='POST': return 201, run_health()
        return 405,{'error':'GET or POST required'}
    if path=='/api/master/issues':
        if method=='GET': return 200,{'items':q('SELECT * FROM issues ORDER BY CASE severity WHEN \'critical\' THEN 0 WHEN \'error\' THEN 1 ELSE 2 END, updated_at DESC,id LIMIT 200')}
        if method=='POST':
            sev=str(body.get('severity','warning')); title=str(body.get('title','')).strip(); msg=str(body.get('message','')).strip()
            if not title or not msg:return 400,{'error':'title and message are required'}
            i=create_issue(sev,str(body.get('source','manual')),str(body.get('code','manual'))[:80],title,str(body.get('target',''))[:240],msg,body.get('evidence',{})); return 201,{'ok':True,'item':one('SELECT * FROM issues WHERE id=?',(i,))}
        return 405,{'error':'GET or POST required'}
    if path=='/api/master/operations':
        h=latest_health(limit=200) or {'run':None,'checks':[],'status':'not_observed','refresh_required':True}; issues=q("SELECT * FROM issues WHERE status='open' ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'error' THEN 1 ELSE 2 END, updated_at DESC,id LIMIT 200"); tasks=q("SELECT * FROM tasks WHERE status!='done' ORDER BY created_at DESC LIMIT 20"); proposals=q('SELECT * FROM proposals ORDER BY created_at DESC LIMIT 10'); decisions=q('SELECT * FROM decisions ORDER BY created_at DESC LIMIT 10');
        return 200,{'issue_limit':200,'health':h,'issues':issues,'tasks':tasks,'proposals':proposals,'decisions':decisions,'status':snapshot()}
    if path=='/api/master/state/scan':
        if method=='GET': return 200,{'scan':latest_scan(),'issues':q('SELECT * FROM scan_issues ORDER BY severity, path,id LIMIT 200')}
        if method=='POST': return 201,{'scan':scan_project()}
        return 405,{'error':'GET or POST required'}
    if path=='/api/master/state/files':
        rows=q('SELECT * FROM project_items ORDER BY path')
        return 200,{'items':rows,'count':len(rows)}
    if path=='/api/master/state/summary':
        scan=latest_scan()
        cats=q("SELECT category, COUNT(*) count, COALESCE(SUM(size),0) bytes FROM project_items GROUP BY category ORDER BY category")
        exts=q("SELECT extension, COUNT(*) count, COALESCE(SUM(size),0) bytes FROM project_items GROUP BY extension ORDER BY count DESC")
        issues=q("SELECT severity, COUNT(*) count FROM scan_issues GROUP BY severity ORDER BY severity")
        return 200,{'scan':scan,'categories':cats,'extensions':exts,'issues':issues}
    if path=='/api/master/capabilities':
        if method=='GET':
            rows=latest_capabilities(limit=200); total=one('SELECT COUNT(*) n FROM capabilities')['n']; return 200,{'items':rows,'count':len(rows),'total_count':total,'truncated':total>len(rows),'refresh_requires_post':True,'summary_integrity_verified':False,'summary':{r['implementation_status']:r['count'] for r in q('SELECT implementation_status,COUNT(*) count FROM capabilities GROUP BY implementation_status')}}
        if method=='POST':
            rows=scan_capabilities(); return 201,{'items':rows,'count':len(rows)}
        return 405,{'error':'GET or POST required'}
    if path=='/api/master/capabilities/summary':
        return 200,{'summary_integrity_verified':False,'count':one('SELECT COUNT(*) n FROM capabilities')['n'],'implementation':q('SELECT implementation_status,COUNT(*) count FROM capabilities GROUP BY implementation_status ORDER BY implementation_status'),'contracts':q('SELECT contract_status,COUNT(*) count FROM capabilities GROUP BY contract_status ORDER BY contract_status'),'health':q('SELECT health_status,COUNT(*) count FROM capabilities GROUP BY health_status ORDER BY health_status')}
    if path=='/api/master/work':
        if method=='POST':
            return 201,{'ok':True,'summary':sync_work()}
        return 200,{'refresh_requires_post':True,'list_limit':200,'summary':work_summary(),'issues':q("SELECT * FROM issues WHERE status='open' ORDER BY updated_at DESC,id LIMIT 200"),
                     'tasks':q("SELECT * FROM tasks WHERE status NOT IN ('done','cancelled') AND source LIKE 'issue:%' ORDER BY created_at DESC,id LIMIT 200"),
                     'proposals':q("SELECT * FROM proposals WHERE target LIKE 'task:%' ORDER BY created_at DESC,id LIMIT 200")}
    if path=='/api/master/work/issues':
        if method!='GET': return 405,{'error':'GET required; POST /api/master/work to synchronize'}
        return 200,{'limit':200,'items':q("SELECT * FROM issues WHERE status='open' ORDER BY updated_at DESC,id LIMIT 200")}
    if path=='/api/master/work/tasks':
        if method!='GET': return 405,{'error':'GET required; POST /api/master/work to synchronize'}
        return 200,{'limit':200,'items':q("SELECT * FROM tasks WHERE status NOT IN ('done','cancelled') AND source LIKE 'issue:%' ORDER BY created_at DESC,id LIMIT 200")}
    if path=='/api/master/work/proposals':
        if method!='GET': return 405,{'error':'GET required; POST /api/master/work to synchronize'}
        return 200,{'limit':200,'items':q("SELECT * FROM proposals WHERE target LIKE 'task:%' ORDER BY created_at DESC,id LIMIT 200")}
    if path=='/api/master/work/summary':
        if method!='GET': return 405,{'error':'GET required; POST /api/master/work to synchronize'}
        return 200,work_summary()
    if path=='/api/master/dnt': return 200,load_json(DEV_DATA/'do-not-touch-yet.json',{})
    if path=='/api/master/ai':
        return 200,{'mode':'proposal_only','execution_enabled':False,'flow':load_json(DEV_DATA/'ai-handoff-boundary.json',{}).get('ai_flow'),'handoffs':load_json(DEV_DATA/'ai-handoff-boundary.json',{}).get('handoff_steps',[]),'queue':load_json(DEV_DATA/'ai-review-queue.json',{}),'proposals':q('SELECT * FROM proposals ORDER BY created_at DESC,id LIMIT 200')}
    if path=='/api/master/decisions':
        if method=='GET': return 200,{'items':q('SELECT * FROM decisions ORDER BY created_at DESC LIMIT 200')}
        if method=='POST':
            if body.get('action') not in {'approve','reject','defer'}: return 400,{'error':'action must be approve, reject, or defer'}
            i=str(uuid.uuid4()); write('INSERT INTO decisions VALUES (?,?,?,?,?)',(i,now(),body['action'],str(body.get('target',''))[:240],str(body.get('note',''))[:2000])); return 201,{'ok':True,'item':one('SELECT * FROM decisions WHERE id=?',(i,))}
    proposal_decision=re.match(r'^/api/master/proposals/([^/]+)/decision$',path)
    if proposal_decision:
        if method!='POST': return 405,{'error':'POST required'}
        proposal_id=proposal_decision.group(1)
        proposal=one('SELECT * FROM proposals WHERE id=?',(proposal_id,))
        if not proposal:return 404,{'error':'proposal not found'}
        action=str(body.get('action','')).strip().lower()
        if action not in {'approve','reject','defer'}:
            return 400,{'error':'action must be approve, reject, or defer'}
        if proposal.get('status') in {'rejected','completed'}:
            return 409,{'error':f"proposal is terminal: {proposal.get('status')}"}
        status={'approve':'approved','reject':'rejected','defer':'deferred'}[action]
        write('UPDATE proposals SET status=? WHERE id=?',(status,proposal_id))
        decision_id=str(uuid.uuid4())
        note=str(body.get('note',''))[:2000]
        write(
            'INSERT INTO decisions VALUES (?,?,?,?,?)',
            (decision_id,now(),action,f"proposal:{proposal_id}",note)
        )
        return 200,{
            'ok':True,
            'item':one('SELECT * FROM proposals WHERE id=?',(proposal_id,)),
            'decision':one('SELECT * FROM decisions WHERE id=?',(decision_id,)),
            'execution_performed':False
        }
    if path=='/api/master/proposals':
        if method=='GET': return 200,{'items':q('SELECT * FROM proposals ORDER BY created_at DESC,id LIMIT 200')}
        if method=='POST':
            title=str(body.get('title','')).strip(); summary=str(body.get('summary','')).strip()
            if not title or not summary:return 400,{'error':'title and summary are required'}
            i=str(uuid.uuid4()); write('INSERT INTO proposals VALUES (?,?,?,?,?,?,?)',(i,now(),title[:200],summary[:5000],'draft',str(body.get('risk','unknown'))[:40],str(body.get('target',''))[:240])); return 201,{'ok':True,'item':one('SELECT * FROM proposals WHERE id=?',(i,))}
    if path=='/api/master/tasks':
        if method=='GET': return 200,{'items':q('SELECT * FROM tasks ORDER BY created_at DESC,id LIMIT 200')}
        title=str(body.get('title','')).strip()
        if not title:return 400,{'error':'title required'}
        i=str(uuid.uuid4()); write('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',(i,now(),title[:240],str(body.get('area','general'))[:80],str(body.get('status','todo'))[:40],str(body.get('priority','normal'))[:30],str(body.get('source','manual'))[:80])); return 201,{'ok':True,'item':one('SELECT * FROM tasks WHERE id=?',(i,))}
    if path=='/api/master/notes':
        if method=='GET': return 200,{'items':q('SELECT * FROM notes ORDER BY created_at DESC,id')}
        if not body.get('title') or not body.get('body'):return 400,{'error':'title and body required'}
        i=str(uuid.uuid4()); write('INSERT INTO notes VALUES (?,?,?,?,?)',(i,now(),str(body.get('area','general'))[:80],str(body['title'])[:200],str(body['body'])[:10000])); return 201,{'ok':True,'item':one('SELECT * FROM notes WHERE id=?',(i,))}
    if path=='/api/master/runs':
        if method=='GET': return 200,{'items':q('SELECT * FROM runs ORDER BY created_at DESC,id')}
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
    runtime_entrypoint = "server"
    def log_message(self,fmt,*args): print('[master]',fmt%args)
    def json(self,status,obj):
        raw=json.dumps(obj,indent=2,default=str).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def page(self):
        raw=HTML.encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def handle_one_request(self):
        lifecycle = getattr(self.server, 'master_lifecycle', None)
        if lifecycle is None:
            return super().handle_one_request()
        if not lifecycle.admit():
            self.close_connection = True
            return
        try:
            return super().handle_one_request()
        finally:
            lifecycle.release()
    def _boot_snapshot(self):
        readiness = getattr(self.server, 'master_readiness', None)
        return readiness.snapshot() if readiness is not None else unmanaged_snapshot(self.runtime_entrypoint)
    def _boot_write_held(self):
        readiness = getattr(self.server, 'master_readiness', None)
        if readiness is not None and not readiness.allows_local_mutation():
            self.close_connection = True
            self.json(503, {'ok': False, 'error': 'boot_write_unavailable', 'readiness': readiness.snapshot()})
            return True
        return False
    def _boot_read_held(self):
        readiness = getattr(self.server, 'master_readiness', None)
        if readiness is None or readiness.allows_local_mutation():
            return False
        # Only explicitly approved read-only diagnostics remain available in degraded boot.
        safe = {'/api/health', CONTRACT_PATH, INVENTORY_PATH, TOPOLOGY_PATH,
                CATALOG_PATH, COMPATIBILITY_PATH, READINESS_PATH, LIFECYCLE_PATH, HEALTH_MATRIX_PATH, POLICY_PATH, PROVENANCE_PATH, ROLLOUT_PATH, FEATURE_PATH, COMPONENT_CONTRACT_PATH, INSPECTION_PATH, INTEGRITY_PATH, LAB_REGISTRY_PATH, COVERAGE_PATH, PR36_MAP_PATH, ARCHITECTURE_PATH}
        route = urlparse(self.path).path
        if route in safe:
            return False
        if route == WORLD_READ and independent_world_read(self.runtime_entrypoint, STATE_DIR, readiness.snapshot()):
            return False
        self.json(503, {'ok': False, 'error': 'boot_diagnostic_only', 'readiness': readiness.snapshot()})
        return True
    def do_GET(self):
        if self._boot_read_held(): return
        u=urlparse(self.path)
        if u.path == ARCHITECTURE_PATH:
            if u.query: return self.json(400, {'ok':False,'error':'invalid_architecture_query'})
            return self.json(200, acceptance_report(self.runtime_entrypoint,ROOT))
        if u.path == PR36_MAP_PATH:
            if u.query: return self.json(400, {'ok':False,'error':'invalid_integration_map_query'})
            return self.json(200, integration_report(ROOT,self.runtime_entrypoint))
        if u.path == COVERAGE_PATH:
            try: return self.json(200, coverage_report(self.runtime_entrypoint, ROOT, u.query))
            except ValueError: return self.json(400, {'ok':False,'error':'invalid_coverage_query'})
        if u.path == RECONSTRUCTION_PATH:
            return reconstruction_http(self, DB, u.query)
        if u.path == EXPORT_PATH:
            return export_http(self, DB, u.query)
        if u.path == COMPONENT_CONTRACT_PATH:
            return self.json(200, contract_report(self.runtime_entrypoint))
        if u.path == FEATURE_PATH:
            config, _ = startup_snapshot()
            if config is None or config.entrypoint != self.runtime_entrypoint:
                return self.json(200, {'status': 'unmanaged', 'grants_authority': False})
            return self.json(200, MATRIX.report(enabled_features(config.values), self._boot_snapshot(),
                               component_inventory(self.runtime_entrypoint, STATE_DIR)))
        if u.path == ROLLOUT_PATH:
            rollout = getattr(self.server, 'master_config_rollout', None)
            if rollout is None:
                return self.json(503 if getattr(self.server, 'master_config_rollout_required', False) else 200,
                                 {'ok': False, 'status': 'unavailable_or_unmanaged', 'grants_authority': False})
            try:
                return self.json(200, rollout.snapshot())
            except (OSError, ValueError, RuntimeError, sqlite3.Error):
                return self.json(503, {'ok': False, 'error': 'rollout_envelope_unavailable'})
        if u.path == PROVENANCE_PATH:
            return self.json(200, configuration_provenance(self.runtime_entrypoint, ROOT))
        if u.path == POLICY_PATH:
            return self.json(200, degraded_policy(self.runtime_entrypoint, STATE_DIR, self._boot_snapshot()))
        if u.path == HEALTH_MATRIX_PATH:
            return self.json(200, capability_health(self.runtime_entrypoint, STATE_DIR, self._boot_snapshot()))
        if u.path == LIFECYCLE_PATH:
            lifecycle = getattr(self.server, 'master_lifecycle', None)
            return self.json(200, lifecycle.snapshot() if lifecycle else unmanaged_lifecycle(self.runtime_entrypoint))
        if u.path == READINESS_PATH:
            readiness = getattr(self.server, 'master_readiness', None)
            result = readiness.report() if readiness is not None else unmanaged_snapshot(self.runtime_entrypoint)
            return self.json(200, result)
        if u.path == COMPATIBILITY_PATH:
            return self.json(200, compatibility_report(self.runtime_entrypoint))
        if u.path == CATALOG_PATH:
            return self.json(200, REGISTRY.report(self.runtime_entrypoint))
        if u.path == TOPOLOGY_PATH:
            return self.json(200, topology_report(self.runtime_entrypoint, STATE_DIR))
        if u.path == INVENTORY_PATH:
            return self.json(200, component_inventory(self.runtime_entrypoint, STATE_DIR))
        if u.path == CONTRACT_PATH:
            return self.json(200, runtime_contract(self.runtime_entrypoint))
        if u.path == '/api/health':
            status, payload = api('GET', u.path, {})
            boot = self._boot_snapshot()
            return self.json(status, {**payload, 'runtime_contract': runtime_contract(self.runtime_entrypoint),
                                      'boot_readiness': boot, 'health_is_liveness': True,
                                      'probe_contract': liveness_probe_contract(boot, status == 200 and payload.get('ok') is True)})
        if u.path.startswith('/api/'):
            status,p=api('GET',u.path,{},query=u.query); return self.json(status,p)
        if u.path.startswith('/assets/'):
            # Serve only the known Master web asset directory. Do not resolve the
            # request against a relative string because Docker/runtime cwd changes
            # can make an otherwise valid asset appear to be missing.
            rel = u.path[len('/assets/'):].lstrip('/')
            p = (ASSETS / rel).resolve()
            if ASSETS.resolve() in p.parents and p.is_file():
                raw=p.read_bytes()
                types={'.css':'text/css; charset=utf-8','.js':'application/javascript; charset=utf-8','.json':'application/json; charset=utf-8','.ico':'image/x-icon','.svg':'image/svg+xml'}
                ct=types.get(p.suffix.lower(),'application/octet-stream')
                self.send_response(200); self.send_header('Content-Type',ct); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            self.send_error(404)
            return
        if u.path=='/' or u.path.startswith('/master'): return self.page()
        self.send_error(404)
    def do_POST(self):
        if self._boot_write_held(): return
        u=urlparse(self.path)
        if u.path == LAB_RESULT_PATH:
            return result_http(self, u.query)
        if u.path == LAB_REQUEST_PATH:
            return request_http(self, u.query)
        n=int(self.headers.get('Content-Length','0'))
        if n>MAX_BODY:return self.json(413,{'error':'payload too large'})
        try: body=json.loads(self.rfile.read(n) or b'{}')
        except Exception:return self.json(400,{'error':'invalid JSON'})
        status,p=api('POST',u.path,body); self.json(status,p)

if __name__=='__main__':
    host=startup_value('MASTER_HOST', lambda: os.environ.get('MASTER_HOST','0.0.0.0')); port=startup_value('MASTER_PORT', lambda: int(os.environ.get('MASTER_PORT','8000'))); print(f'Master System: http://{host}:{port}/master'); serve_master(host, port, H, server_factory=ThreadingHTTPServer, state_dir=STATE_DIR)
