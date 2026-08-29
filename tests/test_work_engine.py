import server

def test_work_sync_idempotent():
    a=server.sync_work(); b=server.sync_work()
    assert a.keys() == b.keys()
    assert b["generated_tasks"] == server.one("SELECT COUNT(*) n FROM tasks WHERE source LIKE 'issue:%'")["n"]

def test_work_endpoints():
    status,p=server.api("GET","/api/master/work/summary",{})
    assert status==200
    assert "open_issues" in p and "draft_proposals" in p
