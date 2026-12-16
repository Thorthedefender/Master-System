import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import server_runtime


ROOT = Path(__file__).resolve().parents[1]


class PortableDeploymentTests(unittest.TestCase):
    def test_tailscale_mode_remains_private_optional_overlay(self):
        with patch.dict(os.environ, {
            "MSC_DEPLOYMENT_HOST": "unraid",
            "MSC_REMOTE_ACCESS_MODE": "tailscale",
            "MSC_REMOTE_HOSTNAME": "msc-control",
            "MSC_REMOTE_ACCESS_URL": "https://msc-control.example.ts.net/msc",
            "MSC_REMOTE_PUBLIC": "true",
        }, clear=False):
            state = server_runtime.remote_status()
        self.assertEqual(state["stable_entrypoint"], "/msc")
        self.assertTrue(state["remote"]["configured"])
        self.assertTrue(state["remote"]["private_overlay_required"])
        self.assertFalse(state["remote"]["public_exposure"])
        self.assertFalse(state["safety"]["router_port_forward_required"])
        self.assertFalse(state["safety"]["docker_socket_exposed_to_master"])

    def test_secure_connector_mode_reports_only_edge_as_public(self):
        with patch.dict(os.environ, {
            "MSC_DEPLOYMENT_HOST": "unraid",
            "MSC_REMOTE_ACCESS_MODE": "secure-connector",
            "MSC_REMOTE_HOSTNAME": "msc.example.com",
            "MSC_REMOTE_ACCESS_URL": "https://msc.example.com/msc",
            "MSC_REMOTE_PUBLIC": "true",
            "MSC_CONNECTOR_INTERNAL_URL": "http://msc-secure-connector:8443",
        }, clear=False):
            state = server_runtime.remote_status()
        self.assertTrue(state["remote"]["public_exposure"])
        self.assertEqual(state["remote"]["public_component"], "https-edge-to-secure-connector")
        self.assertTrue(state["remote"]["device_bound_authentication"])
        self.assertFalse(state["remote"]["vpn_required"])
        self.assertFalse(state["remote"]["new_device_enrollment_remote"])
        self.assertTrue(state["safety"]["router_port_forward_required"])
        self.assertFalse(state["safety"]["master_publicly_exposed"])
        self.assertFalse(state["safety"]["device_private_keys_stored_by_master"])
        self.assertFalse(state["safety"]["connector_database_opened_by_master"])

    def test_direct_https_edge_marks_requests_and_blocks_internal_api(self):
        caddy = (ROOT / "deploy" / "unraid" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
        compose = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        env_example = (ROOT / "deploy" / "unraid" / ".env.example").read_text(encoding="utf-8")
        self.assertIn("X-MSC-Remote-Edge public-https", caddy)
        self.assertIn("X-Forwarded-For {http.request.remote.host}", caddy)
        self.assertIn("@internal path /internal /internal/*", caddy)
        self.assertIn("respond @internal 404", caddy)
        self.assertIn("reverse_proxy msc-secure-connector:8443", caddy)
        self.assertNotIn("reverse_proxy master-system:8000", caddy)
        self.assertIn('MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT: "${MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT:-false}"', compose)
        self.assertIn("MSC_REMOTE_ACCESS_MODE=direct-https", env_example)
        self.assertIn("MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT=false", env_example)

    def test_optional_tailscale_serve_still_routes_through_connector(self):
        config = json.loads((ROOT / "deploy" / "unraid" / "tailscale" / "serve.json").read_text(encoding="utf-8"))
        self.assertIn("443", config["TCP"])
        self.assertTrue(config["TCP"]["443"]["HTTPS"])
        key = "${TS_CERT_DOMAIN}:443"
        self.assertEqual(config["Web"][key]["Handlers"]["/"]["Proxy"], "http://127.0.0.1:8080")
        self.assertFalse(config["AllowFunnel"][key])
        compose = (ROOT / "deploy/unraid/compose.yml").read_text()
        gateway = compose.split("  msc-private-edge:",1)[1].split("  msc-remote-access:",1)[0]
        self.assertIn('network_mode: "service:msc-remote-access"',gateway)
        self.assertNotIn("ports:",gateway)
        private = (ROOT / "deploy/unraid/caddy/PrivateCaddyfile").read_text()
        self.assertIn("http://127.0.0.1:8080",private)
        self.assertIn("X-MSC-Remote-Edge private-overlay",private)
        self.assertIn("header_up -X-MSC-Internal-Token",private)
        self.assertIn("reverse_proxy msc-secure-connector:8443",private)
        self.assertNotIn("reverse_proxy master-system",private)

    def test_unraid_compose_keeps_core_private_and_connector_at_edge(self):
        text = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        self.assertNotIn("/var/run/docker.sock", text)
        self.assertIn("msc-secure-connector:", text)
        self.assertIn("docker/msc-connector/Dockerfile", text)
        self.assertIn('profiles: ["public-edge"]', text)
        self.assertIn('profiles: ["remote"]', text)
        self.assertIn('MSC_CONNECTOR_MASTER_URL: "http://master-system:8000"', text)
        self.assertIn('published: "${MSC_LAN_PORT:-8010}"', text)
        self.assertIn('MSC_CONNECTOR_INTERNAL_TOKEN: "${MSC_CONNECTOR_INTERNAL_TOKEN}"', text)

    def test_unraid_mounts_migration_sources_read_only(self):
        compose = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        env_example = (ROOT / "deploy" / "unraid" / ".env.example").read_text(encoding="utf-8")
        bootstrap = (ROOT / "deploy" / "unraid" / "bootstrap.sh").read_text(encoding="utf-8")
        readiness = (ROOT / "deploy" / "unraid" / "readiness.sh").read_text(encoding="utf-8")
        self.assertIn('MSC_MIGRATION_SOURCE_ROOTS: "/migration-sources"', compose)
        self.assertIn('${MSC_MIGRATION_SOURCE_ROOT:-/mnt/user/appdata/msc/migration-sources}:/migration-sources:ro', compose)
        self.assertIn("MSC_MIGRATION_SOURCE_ROOT=/mnt/user/appdata/msc/migration-sources", env_example)
        self.assertIn('"$MSC_MIGRATION_SOURCE_ROOT"', bootstrap)
        self.assertIn("migration source directory exists for read-only Master discovery", readiness)

    def test_linux_updater_preserves_connector_enrollment_and_backs_up_state(self):
        deploy = (ROOT / "ops" / "auto-update" / "deploy-main.sh").read_text(encoding="utf-8")
        backup = (ROOT / "deploy" / "unraid" / "backup.sh").read_text(encoding="utf-8")
        self.assertIn("pre-update-connector.json", deploy)
        self.assertIn("post-update-connector.json", deploy)
        self.assertIn("connector-continuity.json", deploy)
        self.assertIn("MSC_UPDATE_BACKUP_BEFORE_DEPLOY", deploy)
        self.assertIn("deploy/unraid/backup.sh", deploy)
        self.assertIn("deploy/unraid/readiness.sh", deploy)
        self.assertIn("fingerprint_sha256", deploy)
        self.assertIn("device_id", deploy)
        self.assertIn("person_id", deploy)
        self.assertIn("person_bindings_checked", deploy)
        self.assertIn('"${compose[@]}" up -d', backup)
        self.assertIn("--profile remote --profile public-edge stop", backup)

    def test_linux_updater_fallback_lock_and_failure_phase_are_published(self):
        deploy = (ROOT / "ops" / "auto-update" / "deploy-main.sh").read_text(
            encoding="utf-8"
        )
        checker = (ROOT / "ops" / "auto-update" / "check-main.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn("printf '%s\\n' \"$$\" >\"$UPDATE_LOCK_DIR/pid\"", deploy)
        self.assertIn("printf '%s\\n' \"$$\" >\"$UPDATE_LOCK_DIR/pid\"", checker)
        self.assertIn('"failure_phase": "$failure_phase"', deploy)
        self.assertIn('"detail": "$detail"', deploy)
        self.assertIn('DEPLOY_FAILURE_PHASE="compose_up"', deploy)
        self.assertIn('DEPLOY_FAILURE_PHASE="health"', deploy)
        self.assertIn('DEPLOY_FAILURE_PHASE="readiness"', deploy)
        self.assertIn('DEPLOY_FAILURE_PHASE="connector_continuity"', deploy)
        self.assertIn("failed-target.sha", deploy)
        self.assertIn("FAILED_TARGET_QUARANTINED", deploy)
        self.assertIn("--retry-failed-target", deploy)
        self.assertIn("deploy-failure-diagnostics.log", deploy)
        self.assertIn("docker inspect --format '{{json .State}}'", deploy)
        self.assertIn("master_runtime_import", deploy)
        self.assertIn("ingest_runtime_import", deploy)
        self.assertIn("MSC_MASTER_IMPORT_SMOKE_OK", deploy)
        self.assertIn("MSC_INGEST_IMPORT_SMOKE_OK", deploy)
        self.assertIn("FAILED_TARGET_QUARANTINED", checker)
        self.assertIn("--retry-failed-target", checker)

    def test_ingest_binds_listener_before_legacy_bootstrap(self):
        api = (ROOT / "services" / "ingest" / "msc_ingest_api.py").read_text(
            encoding="utf-8"
        )
        bind = api.index("server = runtime.ThreadingHTTPServer")
        bootstrap_create = api.index(
            "legacy_bootstrap = runtime.LegacyWorkflowBootstrapThread()"
        )
        bootstrap_start = api.index("legacy_bootstrap.start()")
        self.assertLess(bind, bootstrap_create)
        self.assertLess(bootstrap_create, bootstrap_start)

        store = (ROOT / "services" / "ingest" / "msc_ingest_store.py").read_text(
            encoding="utf-8"
        )
        init_start = store.index("def initialize(self)")
        bootstrap_start = store.index("def bootstrap_legacy_workflow_batch(")
        init_body = store[init_start:bootstrap_start]
        self.assertNotIn(
            "INSERT OR IGNORE INTO artifact_workflow",
            init_body,
            "historical data backfill must not run during constructor startup",
        )
        # The bounded backfill must remain available after startup, not inside initialize.
        self.assertIn("INSERT OR IGNORE INTO artifact_workflow", store[bootstrap_start:])

        ingest_api = (
            ROOT / "services" / "ingest" / "msc_ingest_api.py"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "REVIEW = IngestReview(runtime.STORE, reconcile_existing=False)",
            ingest_api,
        )
        self.assertNotIn(
            "REVIEW = IngestReview(runtime.STORE)\n",
            ingest_api,
            "API import must not reconcile the full historical job corpus",
        )

        ingest_node = (
            ROOT / "services" / "ingest" / "msc_ingest_node.py"
        ).read_text(encoding="utf-8")
        self.assertIn("STORE.reconcile_jobs_checkpointed(", ingest_node)
        self.assertIn("STORE.start_review_reconciliation_pass()", ingest_node)
        self.assertIn("LEGACY_RECONCILE_JOB_BATCH_SIZE", ingest_node)

    def test_ingest_container_liveness_does_not_depend_on_queue_analytics(self):
        api = (ROOT / "services" / "ingest" / "msc_ingest_api.py").read_text(
            encoding="utf-8"
        )
        liveness_start = api.index('if path == "/health":')
        operational_start = api.index('if path == "/api/health":')
        liveness = api[liveness_start:operational_start]
        operational = api[operational_start:operational_start + 2200]
        self.assertNotIn("queue_counts()", liveness)
        self.assertNotIn("adapter_status()", liveness)
        self.assertIn('"liveness": True', liveness)
        self.assertIn("queue_counts()", operational)
        self.assertIn("adapter_status()", operational)

    def test_caddy_public_edge_proxies_only_connector(self):
        text = (ROOT / "deploy" / "unraid" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("reverse_proxy msc-secure-connector:8443", text)
        self.assertIn("X-MSC-Remote-Edge public-https", text)
        self.assertIn("X-MSC-Edge-Token {$MSC_CONNECTOR_EDGE_TOKEN}", text)
        self.assertNotIn("master-system:8000", text)

    def test_dockerfile_runs_portable_runtime(self):
        text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn('CMD ["python","server_runtime.py"]', text)

    def test_unraid_bootstrap_prepares_non_root_bind_mount_ownership(self):
        text = (ROOT / "deploy" / "unraid" / "bootstrap.sh").read_text(encoding="utf-8")
        self.assertIn('chown -R 10001:10001 "$MSC_DATA_ROOT/ingest/data"', text)
        self.assertNotIn('MSC_DATA_ROOT/ingest/staging', text)
        self.assertIn('chown -R 10002:10002 "$MSC_DATA_ROOT/receipt-sandbox"', text)
        self.assertIn('chown -R 11001:11001 "$MSC_DATA_ROOT/connector"', text)

    def test_android_does_not_ship_a_personal_lan_ip_default(self):
        text = (ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "msc" / "mastersystem" / "MainActivity.java").read_text(encoding="utf-8")
        self.assertIn('private static final String DEFAULT_URL = "";', text)
        self.assertNotIn('192.168.1.195:8010/msc', text)

    def test_windows_shell_uses_connector_metadata_before_direct_mode(self):
        text = (ROOT / "desktop" / "msc_control_center.py").read_text(encoding="utf-8")
        self.assertIn('"/api/connector/meta"', text)
        self.assertIn('is_connector, _ = connector_meta(url)', text)
        self.assertIn('Never auto-open an arbitrary reachable legacy/direct endpoint', text)


if __name__ == "__main__":
    unittest.main()
