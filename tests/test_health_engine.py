import importlib.util
from pathlib import Path

def load_server(monkeypatch, tmp_path):
    monkeypatch.setenv('MASTER_DATA_DIR', str(tmp_path / 'state'))
    spec=importlib.util.spec_from_file_location('health_test_server', Path(__file__).parents[1] / 'server.py')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def test_health_run_persists_checks(monkeypatch, tmp_path):
    mod=load_server(monkeypatch,tmp_path)
    result=mod.run_health()
    assert result['overall'] in {'healthy','degraded','failed'}
    assert result['checks']
    assert mod.one('SELECT COUNT(*) n FROM health_runs')['n'] >= 1
    assert mod.one('SELECT COUNT(*) n FROM health_checks')['n'] >= len(result['checks'])

def test_operations_aggregates_live_state(monkeypatch, tmp_path):
    mod=load_server(monkeypatch,tmp_path)
    status,payload=mod.api('GET','/api/master/operations',{})
    assert status == 200
    assert 'health' in payload and 'issues' in payload and 'tasks' in payload
