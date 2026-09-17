from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from services.notifications.msc_notification_router import NotificationRouter


class NotificationRouterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def router(self, status=201):
        def sender(payload):
            self.calls.append(payload)
            return status, {"ok": 200 <= status < 300, "notification_id": "n1"}
        return NotificationRouter(Path(self.tmp.name) / "notification-state.json", sender)

    def test_successful_delivery_is_deduplicated(self):
        router = self.router()
        first = router.emit(
            event_type="ingest.review_required", severity="attention", title="Review required",
            dedupe_key="job:1", dedupe_value="REVIEW_REQUIRED",
        )
        second = router.emit(
            event_type="ingest.review_required", severity="attention", title="Review required",
            dedupe_key="job:1", dedupe_value="REVIEW_REQUIRED",
        )
        self.assertTrue(first["ok"])
        self.assertTrue(second["suppressed"])
        self.assertEqual(len(self.calls), 1)

    def test_failed_delivery_is_retried(self):
        router = self.router(status=503)
        first = router.emit(
            event_type="update.error", severity="critical", title="Update failed",
            dedupe_key="update", dedupe_value="ERROR:a",
        )
        second = router.emit(
            event_type="update.error", severity="critical", title="Update failed",
            dedupe_key="update", dedupe_value="ERROR:a",
        )
        self.assertFalse(first["ok"])
        self.assertFalse(second["ok"])
        self.assertEqual(len(self.calls), 2)

    def test_recovery_marker_allows_same_fault_to_alert_again(self):
        router = self.router()
        router.emit(
            event_type="deployment.rolled_back", severity="warning", title="Rolled back",
            dedupe_key="deploy", dedupe_value="ROLLED_BACK:a",
        )
        router.remember("deploy", "CURRENT:a")
        again = router.emit(
            event_type="deployment.rolled_back", severity="warning", title="Rolled back",
            dedupe_key="deploy", dedupe_value="ROLLED_BACK:a",
        )
        self.assertFalse(again["suppressed"])
        self.assertEqual(len(self.calls), 2)

    def test_unknown_severity_is_rejected(self):
        router = self.router()
        with self.assertRaises(ValueError):
            router.emit(event_type="bad", severity="panic", title="Nope")


if __name__ == "__main__":
    unittest.main()
