"""Loopback native health fixture for legacy proxy regression tests.

Do not fabricate a positive health row or patch out the mutation gate.
Explicitly configure the native inventory to probe the disposable test peer.
"""
import time
from contextlib import contextmanager
from unittest.mock import patch
from services.system.msc_master_inventory import ProbeCache,component_inventory
from services.system.msc_master_degraded_policy import peer_health_hold

@contextmanager
def fresh_ingest_health(module,base):
    cache=ProbeCache()
    environ={"MASTER_INGEST_URL":base,"MASTER_SANDBOX_URL":"","MSC_CONNECTOR_INTERNAL_URL":""}
    def inventory(entrypoint,root):
        return component_inventory(entrypoint,root,environ=environ,cache=cache)
    deadline=time.monotonic()+5
    while True:
        evidence=inventory("server_integrated",module.master.STATE_DIR)
        if peer_health_hold("msc-ingest-node",evidence) is None:
            break
        if time.monotonic()>=deadline:
            raise AssertionError("loopback ingest health did not become current")
        time.sleep(0.02)
    with patch.object(module,"component_inventory",side_effect=inventory):
        yield

def health_response(handler):
    if handler.path!="/health":
        handler.send_error(404)
        return
    raw=b'{"ok":true}'
    handler.send_response(200)
    handler.send_header("Content-Type","application/json")
    handler.send_header("Content-Length",str(len(raw)))
    handler.end_headers()
    handler.wfile.write(raw)
