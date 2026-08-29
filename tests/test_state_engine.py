import importlib.util
from pathlib import Path

def load_server(monkeypatch, tmp_path):
    monkeypatch.setenv('MASTER_DATA_DIR', str(tmp_path / 'state'))
    spec=importlib.util.spec_from_file_location('master_test_server', Path(__file__).parents[1] / 'server.py')
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def test_scan_records_files(monkeypatch, tmp_path):
    mod=load_server(monkeypatch,tmp_path)
    scan=mod.scan_project()
    assert scan['status']=='complete'
    assert scan['file_count'] > 0
    assert mod.one('SELECT COUNT(*) n FROM project_items')['n'] == scan['file_count']

def test_state_summary(monkeypatch, tmp_path):
    mod=load_server(monkeypatch,tmp_path)
    status, payload=mod.api('GET','/api/master/state/summary',{})
    assert status==200
    assert payload['scan']['status']=='complete'
