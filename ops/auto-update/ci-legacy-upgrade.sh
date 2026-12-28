#!/usr/bin/env bash
# Disposable CI-only old-schema upgrade test. Never use production state here.
set -euo pipefail
candidate="${1:?candidate image required}"
baseline=1d5db6ae2878581fd979dabe2152e6d8f5df353c
scratch="$(mktemp -d)"
legacy="msc-legacy-upgrade-baseline:ci"
name="msc-legacy-upgrade-ci-$$"
cleanup(){
  rc=$?
  if [[ "$rc" -ne 0 ]]; then docker logs "$name" 2>&1 || true; fi
  docker rm -f "$name" >/dev/null 2>&1 || true
  rm -rf "$scratch"
}
trap cleanup EXIT
mkdir -p "$scratch/source" "$scratch/state"
git archive "$baseline" | tar -x -C "$scratch/source"
docker build -t "$legacy" "$scratch/source"
run_python(){
  docker run --rm -i --network none -v "$scratch/state:/data" \
    -e MASTER_DATA_DIR=/data -e MASTER_INGEST_URL=http://127.0.0.1:9 "$1" python -
}
run_python "$legacy" <<'PY'
import json, sqlite3
from pathlib import Path
from server_runtime import RELATIONAL_STORE as store
relation = store.create_relation(person_a_id="ci-equipment-a", person_b_id="ci-equipment-b", label="Synthetic upgrade fixture")
event = store.record_event(relation_id=relation["relation_id"], source_kind="ci_fixture", source_ref="equipment-test",
    source_revision_id="ci-v1", evidence_unit_id="sample-1", event_time="2026-01-01T00:00:00+00:00",
    available_to_engine_at="2026-01-01T00:00:01+00:00", source_tier="tier1", modality="message", summary="Synthetic test record")
with sqlite3.connect(store.db_path) as conn:
    columns = {r[1] for r in conn.execute("PRAGMA table_info(action_observations)")}
    assert "source_action_key" not in columns, "fixture must actually have the old schema"
    conn.execute("""INSERT INTO action_observations(action_id,relation_id,event_id,domain,observed_or_received,confidence,metadata_json,created_at)
        VALUES(?,?,?,?,?,?,?,?)""", ("ci-action",relation["relation_id"],event["event_id"],"equipment","observed",1.0,"{}","2026-01-01T00:00:01+00:00"))
Path("/data/ci-identity.json").write_text(json.dumps([relation["relation_id"], event["event_id"]]))
print("Legacy runtime initialized with real old table layout and a synthetic persisted row")
PY
# Verify an actual running server, not just a successful import. Keep the
# exact same synthetic persistent directory for every transition.
boot(){
  docker run -d --name "$name" --network none -v "$scratch/state:/data" \
    -e MASTER_DATA_DIR=/data -e MASTER_INGEST_URL=http://127.0.0.1:9 "$1" >/dev/null
  for _ in $(seq 1 60); do
    if docker exec "$name" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2).read()" >/dev/null 2>&1; then
      docker stop "$name" >/dev/null
      docker rm "$name" >/dev/null
      return 0
    fi
    sleep 1
  done
  return 1
}
boot "$legacy"
boot "$candidate"
run_python "$candidate" <<'PY'
import json, sqlite3
from pathlib import Path
from server_runtime import RELATIONAL_STORE as store
relation_id,event_id = json.loads(Path("/data/ci-identity.json").read_text())
with sqlite3.connect(store.db_path) as conn:
    assert conn.execute("SELECT relation_id,event_id,source_action_key FROM action_observations WHERE action_id='ci-action'").fetchone() == (relation_id,event_id,None)
    assert conn.execute("SELECT count(*) FROM relations WHERE relation_id=?", (relation_id,)).fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM evidence_events WHERE event_id=?", (event_id,)).fetchone()[0] == 1
    index = conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_rel_action_source_key'").fetchone()
    assert index and "WHERE source_action_key IS NOT NULL" in index[0]
    assert conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
print("Candidate migrated legacy column and retained original record identities")
PY
boot "$legacy"
boot "$candidate"
echo "Legacy -> candidate -> legacy startup -> candidate startup passed (synthetic persistent state; no rollback-write or live-host certification)."
