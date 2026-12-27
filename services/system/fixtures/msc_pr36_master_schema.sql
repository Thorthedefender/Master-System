    CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY, created_at TEXT, action TEXT, target TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY, created_at TEXT, title TEXT, summary TEXT, status TEXT, risk TEXT, target TEXT);
    CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, created_at TEXT, area TEXT, title TEXT, body TEXT);
    CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, created_at TEXT, title TEXT, area TEXT, status TEXT, priority TEXT, source TEXT);
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created_at TEXT, kind TEXT, target TEXT, status TEXT, result TEXT);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS scans(
        id TEXT PRIMARY KEY, created_at TEXT, root TEXT, file_count INTEGER,
        dir_count INTEGER, total_bytes INTEGER, manifest_hash TEXT, status TEXT
    );
    CREATE TABLE IF NOT EXISTS project_items(
        path TEXT PRIMARY KEY, kind TEXT, size INTEGER, mtime REAL, sha256 TEXT,
        extension TEXT, category TEXT, scanned_at TEXT
    );
    CREATE TABLE IF NOT EXISTS scan_issues(
        id TEXT PRIMARY KEY, scan_id TEXT, severity TEXT, code TEXT, path TEXT, message TEXT
    );
    CREATE TABLE IF NOT EXISTS health_runs(
        id TEXT PRIMARY KEY, created_at TEXT, status TEXT, summary TEXT, duration_ms INTEGER
    );
    CREATE TABLE IF NOT EXISTS health_checks(
        id TEXT PRIMARY KEY, run_id TEXT, created_at TEXT, name TEXT, status TEXT, severity TEXT, target TEXT, message TEXT, evidence TEXT
    );
    CREATE TABLE IF NOT EXISTS issues(
        id TEXT PRIMARY KEY, created_at TEXT, updated_at TEXT, severity TEXT, status TEXT, source TEXT, code TEXT, title TEXT, target TEXT, message TEXT, evidence TEXT
    );
    CREATE TABLE IF NOT EXISTS capabilities(
        route TEXT PRIMARY KEY, title TEXT, contract_status TEXT, contract_file TEXT, page_file TEXT,
        page_role TEXT, implementation_status TEXT, health_status TEXT, classification TEXT, scope TEXT,
        evidence TEXT, scanned_at TEXT
    );
    
