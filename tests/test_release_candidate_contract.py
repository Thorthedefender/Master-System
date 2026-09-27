import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReleaseCandidateContractTests(unittest.TestCase):
    def test_v141_patch_versions_are_aligned(self):
        desktop = (ROOT / "desktop" / "msc_control_center.py").read_text(encoding="utf-8")
        android = (ROOT / "android" / "app" / "build.gradle").read_text(encoding="utf-8")
        windows_workflow = (ROOT / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
        android_workflow = (ROOT / ".github" / "workflows" / "android-apk.yml").read_text(encoding="utf-8")
        package_workflow = (ROOT / ".github" / "workflows" / "package-unraid.yml").read_text(encoding="utf-8")
        manifest = json.loads((ROOT / "config" / "msc-update-manifest.json").read_text(encoding="utf-8"))

        self.assertRegex(desktop, r'APP_VERSION\s*=\s*"1\.4\.1"')
        self.assertRegex(android, r"versionCode\s+14\b")
        self.assertRegex(android, r"versionName\s+'1\.4\.1'")
        self.assertIn("MSC-Control-Center-Windows-v1.4.1", windows_workflow)
        self.assertIn("MSC-Control-Center-v1.4.1", android_workflow)
        self.assertIn("MSC-Unraid-v1.4.1", package_workflow)
        self.assertEqual(manifest["desktop"]["version"], "1.4.1")
        self.assertEqual(manifest["android"]["version"], "1.4.1")
        self.assertEqual(manifest["android"]["version_code"], 14)
        self.assertEqual(manifest["runtime"]["version"], "1.4.1")
        self.assertEqual(manifest["release"]["version"], "1.4.1")

    def test_native_clients_require_connector_and_support_https(self):
        desktop = (ROOT / "desktop" / "msc_control_center.py").read_text(encoding="utf-8")
        android = (ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "msc" / "mastersystem" / "MainActivity.java").read_text(encoding="utf-8")

        self.assertIn("https://msc.example.invalid/msc", desktop)
        self.assertNotIn('"mode": "direct"', desktop)
        self.assertIn("target did not identify as the MSC Secure Connector", desktop)
        self.assertIn("MSC-SECURE-CONNECTOR-1.0", android)
        self.assertIn("MSC-DEVICE-AUTH-1.0", android)
        self.assertIn("/api/connector/meta", android)
        self.assertIn("target is not an MSC Secure Connector", android)
        self.assertIn("https://", android)

    def test_v141_navigation_recovery_contract(self):
        nav = (ROOT / "apps" / "master-system" / "web" / "assets" / "msc-nav.js").read_text(encoding="utf-8")
        runtime = (ROOT / "server_runtime.py").read_text(encoding="utf-8")
        manifest = json.loads((ROOT / "config" / "msc-update-manifest.json").read_text(encoding="utf-8"))

        self.assertIn("msc-safe-nav-history-v1", nav)
        self.assertIn('data-msc-back="1"', nav)
        self.assertNotIn("['/master/control','Control']", nav)
        self.assertNotIn("['/master/handoff-lab','Handoff']", nav)
        self.assertIn("_master_route_not_available", runtime)
        self.assertIn("That route is no longer available.", runtime)
        self.assertTrue(manifest["runtime"]["primary_navigation_v2"])
        self.assertTrue(manifest["runtime"]["route_recovery_page"])
        self.assertEqual(manifest["desktop"]["navigation_recovery"], "primary-nav-safe-back-invalid-route-recovery")

    def test_windows_update_handoff_is_verified_and_restart_safe(self):
        desktop = (ROOT / "desktop" / "msc_control_center.py").read_text(encoding="utf-8")
        manifest = json.loads((ROOT / "config" / "msc-update-manifest.json").read_text(encoding="utf-8"))

        self.assertIn("download_verified_windows_update", desktop)
        self.assertIn("stage_windows_self_update", desktop)
        self.assertIn('"Authorization": f"Bearer {bearer}"', desktop)
        self.assertIn("Downloaded Windows update failed SHA-256 verification", desktop)
        self.assertIn("Get-FileHash -LiteralPath $Staged -Algorithm SHA256", desktop)
        self.assertIn("Get-FileHash -LiteralPath $Target -Algorithm SHA256", desktop)
        self.assertIn("previous executable restored", desktop)
        self.assertIn("Start-Process -FilePath $Target", desktop)
        self.assertIn("MessageBoxW", desktop)
        self.assertIn("bridge.install_update", desktop)
        self.assertTrue(manifest["runtime"]["windows_verified_self_update"])
        self.assertTrue(manifest["desktop"]["verified_download"])
        self.assertTrue(manifest["desktop"]["local_sha256_verification"])
        self.assertTrue(manifest["desktop"]["confirmed_restart_replacement"])
        self.assertTrue(manifest["desktop"]["previous_exe_backup"])
        self.assertEqual(manifest["desktop"]["update_mode"], "verified-download-confirmed-self-replacement")

    def test_android_update_handoff_is_verified_and_unraid_stageable(self):
        main_activity = (ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "msc" / "mastersystem" / "MainActivity.java").read_text(encoding="utf-8")
        android_manifest = (ROOT / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        android_workflow = (ROOT / ".github" / "workflows" / "android-apk.yml").read_text(encoding="utf-8")
        windows_workflow = (ROOT / ".github" / "workflows" / "windows-exe.yml").read_text(encoding="utf-8")
        staging = (ROOT / "ops" / "auto-update" / "stage-client-artifact.sh").read_text(encoding="utf-8")

        self.assertIn("android.permission.REQUEST_INSTALL_PACKAGES", android_manifest)
        self.assertIn("PackageInstaller.SessionParams", main_activity)
        self.assertIn("USER_ACTION_REQUIRED", main_activity)
        self.assertIn("canRequestPackageInstalls", main_activity)
        self.assertIn("MessageDigest.getInstance(\"SHA-256\")", main_activity)
        self.assertIn("SHA-256 mismatch", main_activity)
        self.assertIn('Authorization", "Bearer " + nativeSessionToken', main_activity)
        self.assertIn("MSC_UNRAID_STAGE_CLIENT_UPDATES", android_workflow)
        self.assertIn("stage-client-artifact.sh", android_workflow)
        self.assertIn("MSC_UNRAID_STAGE_CLIENT_UPDATES", windows_workflow)
        self.assertIn("stage-client-artifact.sh", windows_workflow)
        self.assertIn('[[ "$actual" == "$expected" ]]', staging)
        self.assertIn('"schema": "MSC-CLIENT-UPDATE-1.0"', staging)
        self.assertIn('"download_path": "/api/update/download/$platform"', staging)

    def test_remote_release_defaults_are_direct_https_and_fail_closed(self):
        env = (ROOT / "deploy" / "unraid" / ".env.example").read_text(encoding="utf-8")
        compose = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        caddy = (ROOT / "deploy" / "unraid" / "caddy" / "Caddyfile").read_text(encoding="utf-8")
        remote_contract = json.loads(
            (ROOT / "apps" / "master-system" / "route-contracts" / "remote-route.json").read_text(encoding="utf-8")
        )

        self.assertIn("MSC_REMOTE_ACCESS_MODE=direct-https", env)
        self.assertIn("MSC_REMOTE_PUBLIC=false", env)
        self.assertIn("MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT=false", env)
        self.assertRegex(env, r"(?m)^MSC_CONNECTOR_EDGE_TOKEN=$")
        self.assertIn('MSC_REQUIRE_PERSON_AUTH: "true"', compose)
        self.assertIn("/api/ingest/scan,/api/ingest/decryption/", compose)
        self.assertNotIn("/api/ingest/upload,/api/ingest/", compose)
        self.assertIn('MSC_CONNECTOR_EDGE_TOKEN: "${MSC_CONNECTOR_EDGE_TOKEN:-}"', compose)
        self.assertIn("reverse_proxy msc-secure-connector:8443", caddy)
        self.assertNotIn("reverse_proxy master-system:8000", caddy)
        self.assertIn("X-MSC-Edge-Token {$MSC_CONNECTOR_EDGE_TOKEN}", caddy)
        self.assertTrue(remote_contract["remote_contract"]["forwarded_headers_trusted_only_from_authenticated_edge"])
        self.assertFalse(remote_contract["remote_contract"]["vpn_required"])
        self.assertFalse(remote_contract["remote_contract"]["enrollment_remote_allowed_by_default"])
        rate = remote_contract["remote_contract"]["public_edge_auth_rate_limit"]
        self.assertEqual(rate["window_seconds"], 60)
        self.assertEqual(rate["attempts_per_client"], 60)
        self.assertIn("MSC_CONNECTOR_REMOTE_AUTH_WINDOW=60", env)
        self.assertIn("MSC_CONNECTOR_REMOTE_AUTH_LIMIT=60", env)

    def test_mass_ingest_release_limits_and_safety_contract_are_aligned(self):
        node = (ROOT / "services" / "ingest" / "msc_ingest_node.py").read_text(encoding="utf-8")
        env = (ROOT / "deploy" / "unraid" / ".env.example").read_text(encoding="utf-8")
        compose = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        ingest_fragment = (ROOT / "docker" / "compose" / "msc.ingest.fragment.yml").read_text(encoding="utf-8")
        contract = json.loads(
            (ROOT / "apps" / "master-system" / "route-contracts" / "ingest-route.json").read_text(encoding="utf-8")
        )

        expected = {
            "max_file_bytes": 8589934592,
            "max_archive_members": 50000,
            "max_unpacked_bytes": 137438953472,
        }
        for key, value in expected.items():
            self.assertEqual(contract["runtime"]["default_limits"][key], value)
        self.assertIn("MSC_INGEST_MAX_FILE_BYTES=8589934592", env)
        self.assertIn("MSC_INGEST_MAX_ARCHIVE_MEMBERS=50000", env)
        self.assertIn("MSC_INGEST_MAX_UNPACKED_BYTES=137438953472", env)
        self.assertIn("${MSC_INGEST_MAX_FILE_BYTES:-8589934592}", compose)
        self.assertIn("${MSC_INGEST_MAX_ARCHIVE_MEMBERS:-50000}", compose)
        self.assertIn("${MSC_INGEST_MAX_UNPACKED_BYTES:-137438953472}", compose)
        self.assertIn("${MASTER_INGEST_UPLOAD_MAX_BODY:-8589934592}", compose)
        self.assertIn("${MSC_INGEST_MAX_UPLOAD_BYTES:-8589934592}", compose)
        self.assertIn("${MSC_INGEST_MAX_FILE_BYTES:-8589934592}", ingest_fragment)
        self.assertIn("${MSC_INGEST_MAX_UPLOAD_BYTES:-8589934592}", ingest_fragment)
        self.assertIn("${MSC_INGEST_MAX_ARCHIVE_MEMBERS:-50000}", ingest_fragment)
        self.assertIn("${MSC_INGEST_MAX_UNPACKED_BYTES:-137438953472}", ingest_fragment)
        self.assertEqual(contract["runtime"]["default_browser_upload_limit_bytes"], 8589934592)
        self.assertTrue(contract["runtime"]["bulk_ingest"]["browser_upload_streamed_end_to_end"])
        self.assertTrue(contract["runtime"]["bulk_ingest"]["folder_batch_package_context_preserved"])
        self.assertTrue(contract["runtime"]["bulk_ingest"]["trusted_package_preflight_recognition"])
        self.assertIn("IngestSecretVault", node)
        self.assertIn("DECRYPTION_SECRETS.clear", node)
        self.assertTrue(contract["runtime"]["bulk_ingest"]["interrupted_job_resume"])
        self.assertTrue(contract["runtime"]["bulk_ingest"]["source_sha256_deduplication"])
        self.assertTrue(contract["runtime"]["bulk_ingest"]["encrypted_zip_decryption"])
        self.assertTrue(contract["runtime"]["bulk_ingest"]["source_stability_gate"])
        self.assertIn("_assert_source_unchanged", node)
        self.assertIn("_copy_source_archive_verified", node)

    def test_learning_bootstrap_reconciliation_is_explicit_in_release_config(self):
        runtime = (ROOT / "server_runtime.py").read_text(encoding="utf-8")
        env = (ROOT / "deploy" / "unraid" / ".env.example").read_text(encoding="utf-8")
        unraid = (ROOT / "deploy" / "unraid" / "compose.yml").read_text(encoding="utf-8")
        dev = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        contract = json.loads(
            (ROOT / "apps" / "master-system" / "route-contracts" / "learning-route.json").read_text(encoding="utf-8")
        )

        self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC=true", env)
        self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_ATTEMPTS=12", env)
        self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_DELAY_SECONDS=2", env)
        self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_JOB_LIMIT=5000", env)
        for compose in (unraid, dev):
            self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC", compose)
            self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_ATTEMPTS", compose)
            self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_DELAY_SECONDS", compose)
            self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_JOB_LIMIT", compose)
        startup = contract["runtime"]["startup_ingest_reconciliation"]
        self.assertTrue(startup["enabled_by_default"])
        self.assertEqual(startup["default_attempts"], 12)
        self.assertEqual(startup["default_delay_seconds"], 2)
        self.assertEqual(startup["default_job_limit"], 5000)
        self.assertEqual(startup["maximum_job_limit"], 50000)
        self.assertFalse(startup["automatic_authoritative_promotion"])
        self.assertIn("_learning_bootstrap_sync", runtime)
        self.assertIn("MSC_LEARNING_BOOTSTRAP_SYNC_JOB_LIMIT", runtime)
        self.assertIn("/api/ingest/jobs?limit={requested}&offset={offset}", runtime)

    def test_updater_preserves_profile_binding_and_state(self):
        updater = (ROOT / "ops" / "auto-update" / "deploy-main.sh").read_text(encoding="utf-8")
        manifest = json.loads((ROOT / "config" / "msc-update-manifest.json").read_text(encoding="utf-8"))

        self.assertIn('"person_id": d.get("person_id")', updater)
        self.assertIn("person_bindings_checked", updater)
        self.assertIn("device_person_bindings", updater)
        self.assertIn("--exercise-rollback", updater)
        self.assertIn("ROLLBACK_TEST_PASSED", updater)
        self.assertIn("deploy/unraid/backup.sh", updater)
        self.assertIn("deploy/unraid/readiness.sh", updater)
        self.assertTrue(manifest["runtime"]["pre_update_backup"])
        self.assertTrue(manifest["runtime"]["connector_continuity_gate"])
        self.assertTrue(manifest["runtime"]["post_deploy_readiness_gate"])

    def test_release_files_do_not_reintroduce_personal_lan_defaults(self):
        paths = [
            ROOT / "desktop" / "msc_control_center.py",
            ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "msc" / "mastersystem" / "MainActivity.java",
            ROOT / "deploy" / "unraid" / ".env.example",
        ]
        combined = "\n".join(path.read_text(encoding="utf-8") for path in paths if path.exists())
        self.assertNotRegex(combined, r"192\.168\.1\.(?:72|195)\b")


if __name__ == "__main__":
    unittest.main()
