import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    ARCHITECTURE,
    RelationalCalibrationStore,
)


class RelationalCalibrationStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational-calibration.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Thor ↔ Els",
            model_epoch="epoch-test",
        )
        self.relation_id = self.relation["relation_id"]

    def tearDown(self):
        self.temp.cleanup()

    def event(self, suffix="1", *, available="2026-09-12T16:01:00+00:00"):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"artifact-{suffix}",
            source_revision_id=f"sha-{suffix}",
            evidence_unit_id=f"message-{suffix}",
            episode_id="episode-morning",
            event_origin="native",
            source_tier="tier1",
            modality="telegram_screenshot",
            channel="direct_dm",
            actor_person_id="person-els",
            target_person_id="person-thor",
            event_time="2026-09-12T16:01:00+00:00",
            available_to_engine_at=available,
            summary="Observed direct reply with exact timestamp.",
            coverage={"message_visible": True, "read_state_visible": True},
            source_cursor={"artifact_id": f"artifact-{suffix}"},
        )

    def test_legacy_action_schema_upgrades_before_creating_source_key_index(self):
        # Emulate the pre-source_action_key schema with a persisted relation.
        path = self.store.db_path
        with sqlite3.connect(path) as conn:
            conn.execute("DROP INDEX idx_rel_action_source_key")
            conn.execute("ALTER TABLE action_observations DROP COLUMN source_action_key")
            before = conn.execute("SELECT * FROM relations").fetchall()
        for _ in range(2):
            RelationalCalibrationStore(path)
            with sqlite3.connect(path) as conn:
                columns = {row[1] for row in conn.execute("PRAGMA table_info(action_observations)")}
                self.assertIn("source_action_key", columns)
                index = conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_rel_action_source_key'").fetchone()
                self.assertIsNotNone(index)
                self.assertIn("WHERE source_action_key IS NOT NULL", index[0])
                self.assertEqual(before, conn.execute("SELECT * FROM relations").fetchall())
                self.assertEqual(conn.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_event_is_bitemporal_immutable_and_idempotent(self):
        first = self.event()
        second = self.event()
        self.assertEqual(first["event_id"], second["event_id"])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["event_time"], "2026-09-12T16:01:00+00:00")
        self.assertEqual(first["available_to_engine_at"], "2026-09-12T16:01:00+00:00")
        self.assertEqual(first["source_tier"], "tier1")


    def test_bitemporal_clock_normalizes_local_event_time_and_preserves_axes(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="artifact-local-time",
            source_revision_id="sha-local-time",
            evidence_unit_id="message-local-time",
            event_time="2026-09-15T07:40:00",
            available_to_engine_at="2026-09-16T12:00:00-05:00",
            event_timezone="America/Chicago (CDT)",
            source_tier="tier1",
            modality="telegram_screenshot",
            summary="Late recovered local-time screenshot.",
            metadata={"source_timezone": "America/Chicago (CDT)"},
        )
        self.assertEqual(event["event_time"], "2026-09-15T07:40:00-05:00")
        clock = event["bitemporal_clock"]
        self.assertEqual(clock["schema"], "MSC-EVIDENCE-BITEMPORAL-CLOCK-1.0")
        self.assertEqual(clock["status"], "valid")
        self.assertEqual(clock["event_timezone"], "America/Chicago")
        self.assertTrue(clock["late_recovered"])
        self.assertEqual(
            clock["event_time_utc"],
            "2026-09-15T12:40:00+00:00",
        )
        self.assertEqual(
            clock["available_to_engine_at_utc"],
            "2026-09-16T17:00:00+00:00",
        )
        self.assertFalse(clock["late_recovery_rewrites_prior_knowledge"])

    def test_bitemporal_clock_rejects_availability_before_event(self):
        with self.assertRaisesRegex(
            ValueError,
            "available_to_engine_at cannot precede event_time",
        ):
            self.store.record_event(
                relation_id=self.relation_id,
                source_kind="ingest_artifact",
                source_ref="artifact-invalid-clock",
                source_revision_id="sha-invalid-clock",
                evidence_unit_id="message-invalid-clock",
                event_time="2026-09-15T12:00:00-05:00",
                available_to_engine_at="2026-09-15T11:59:00-05:00",
                source_tier="tier1",
                modality="message",
                summary="Invalid time ordering.",
            )

    def test_knowledge_cutoff_excludes_late_recovered_evidence(self):
        current = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="artifact-current",
            source_revision_id="sha-current",
            evidence_unit_id="message-current",
            event_time="2026-09-10T12:00:00-05:00",
            available_to_engine_at="2026-09-10T12:01:00-05:00",
            source_tier="tier1",
            modality="message",
            summary="Known contemporaneously.",
        )
        recovered = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="artifact-recovered",
            source_revision_id="sha-recovered",
            evidence_unit_id="message-recovered",
            event_time="2026-09-09T09:00:00-05:00",
            available_to_engine_at="2026-09-12T08:00:00-05:00",
            source_tier="tier1",
            modality="message",
            summary="Older event recovered later.",
        )

        prior = self.store.events_as_known_at(
            self.relation_id,
            "2026-09-11T23:59:59-05:00",
        )
        self.assertEqual(
            [item["event_id"] for item in prior["events"]],
            [current["event_id"]],
        )
        self.assertEqual(
            prior["summary"]["excluded_available_after_cutoff"],
            1,
        )
        self.assertTrue(
            prior["policy"][
                "event_time_order_does_not_override_knowledge_cutoff"
            ]
        )

        later = self.store.events_as_known_at(
            self.relation_id,
            "2026-09-13T00:00:00-05:00",
        )
        self.assertEqual(
            [item["event_id"] for item in later["events"]],
            [recovered["event_id"], current["event_id"]],
        )

    def test_distinct_evidence_units_in_same_source_revision_remain_distinct(self):
        first = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="artifact-shared",
            source_revision_id="sha-shared",
            evidence_unit_id="message-1",
            episode_id="episode-shared",
            event_origin="native",
            source_tier="tier1",
            modality="conversation_export",
            event_time="2026-09-12T16:01:00+00:00",
            available_to_engine_at="2026-09-12T16:01:00+00:00",
            summary="First message in one source revision.",
        )
        second = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="artifact-shared",
            source_revision_id="sha-shared",
            evidence_unit_id="message-2",
            episode_id="episode-shared",
            event_origin="native",
            source_tier="tier1",
            modality="conversation_export",
            event_time="2026-09-12T16:02:00+00:00",
            available_to_engine_at="2026-09-12T16:02:00+00:00",
            summary="Second message in the same source revision.",
        )
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(first["source_ref"], second["source_ref"])
        self.assertEqual(first["source_revision_id"], second["source_revision_id"])

    def test_transaction_uses_prepare_validate_commit_and_idempotency(self):
        event = self.event()
        tx = self.store.start_transaction(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            runtime_snapshot_id="runtime-snapshot-1",
            idempotency_key="event-1-application",
            mode="live",
            model_epoch="epoch-test",
        )
        self.assertEqual(tx["mode"], "live")
        self.assertEqual(tx["state"], "prepare")

        same = self.store.start_transaction(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            runtime_snapshot_id="runtime-snapshot-1",
            idempotency_key="event-1-application",
            mode="live",
            model_epoch="epoch-test",
        )
        self.assertEqual(same["transaction_id"], tx["transaction_id"])

        validated = self.store.set_transaction_state(tx["transaction_id"], "validated")
        self.assertEqual(validated["state"], "validated")
        committed = self.store.set_transaction_state(
            tx["transaction_id"], "committed", post_snapshot_id="future-snapshot-ref"
        )
        self.assertEqual(committed["state"], "committed")
        self.assertTrue(committed["commit_id"].startswith("rel-commit-"))

        with self.assertRaises(ValueError):
            self.store.set_transaction_state(tx["transaction_id"], "aborted")

    def test_reanalysis_versions_decisions_without_mutating_source(self):
        event = self.event()
        d1 = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="response_latency",
            decision={"class": "unresolved"},
            confidence=0.5,
            source_tier="tier3",
            model_epoch="epoch-test",
            decision_schema="MSC-TEMPORAL-RESPONSE-LATENCY-1.0",
            prestate={
                "status": "unresolved",
                "basis_event_id": event["event_id"],
            },
        )
        self.assertTrue(d1["record_complete"])
        self.assertEqual(
            d1["record_schema"],
            "MSC-DERIVED-DECISION-RECORD-1.0",
        )
        self.assertEqual(d1["source"]["event_id"], event["event_id"])
        self.assertEqual(
            d1["source"]["source_ref"],
            event["source_ref"],
        )
        self.assertEqual(
            d1["prestate"]["basis"],
            "explicit_prestate",
        )

        with self.assertRaisesRegex(
            ValueError,
            "must explicitly supersede",
        ):
            self.store.record_decision(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                engine="temporal",
                decision_kind="response_latency",
                decision={"class": "immediate_post_view"},
                confidence=1.0,
                source_tier="tier1",
                model_epoch="epoch-test",
                decision_schema="MSC-TEMPORAL-RESPONSE-LATENCY-1.0",
                prestate={"prior_decision_id": d1["decision_id"]},
            )

        d2 = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="response_latency",
            decision={"class": "immediate_post_view"},
            confidence=1.0,
            source_tier="tier1",
            model_epoch="epoch-test-2",
            decision_schema="MSC-TEMPORAL-RESPONSE-LATENCY-1.1",
            prestate={"prior_decision_id": d1["decision_id"]},
            supersedes_decision_id=d1["decision_id"],
        )
        self.assertEqual(d1["version"], 1)
        self.assertEqual(d2["version"], 2)
        self.assertTrue(d2["accepted"])
        self.assertTrue(d2["active"])

        records = self.store.decision_records(self.relation_id)
        old = next(
            item for item in records
            if item["decision_id"] == d1["decision_id"]
        )
        current = next(
            item for item in records
            if item["decision_id"] == d2["decision_id"]
        )
        self.assertTrue(old["accepted"])
        self.assertFalse(old["active"])
        self.assertEqual(
            old["superseded_by_decision_id"],
            d2["decision_id"],
        )
        self.assertTrue(current["active"])
        self.assertEqual(
            current["supersedes_decision_id"],
            d1["decision_id"],
        )

        other_event = self.event("decision-lineage-other")
        with self.assertRaisesRegex(ValueError, "same event/engine/decision-kind"):
            self.store.record_decision(
                relation_id=self.relation_id,
                event_id=other_event["event_id"],
                engine="temporal",
                decision_kind="response_latency",
                decision={"class": "wrong_lineage"},
                confidence=0.5,
                source_tier="tier3",
                model_epoch="epoch-test-3",
                decision_schema="MSC-TEMPORAL-RESPONSE-LATENCY-1.1",
                prestate={"prior_decision_id": d2["decision_id"]},
                supersedes_decision_id=d2["decision_id"],
            )

        replay = self.store.replay(self.relation_id)
        accepted = [
            item for item in replay["decisions"]
            if item["decision_kind"] == "response_latency"
        ]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(
            accepted[0]["decision"]["class"],
            "immediate_post_view",
        )
        self.assertFalse(replay["reinference"])
        self.assertFalse(replay["recalibration"])
        self.assertEqual(len(replay["events"]), 2)

    def test_learning_thor_decision_record_freezes_source_and_prestate(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="lt-raw-screenshot-group:decision-fixture",
            source_revision_id="f" * 64,
            evidence_unit_id="lt-message-decision-1",
            event_time="2026-09-15T07:40:00-05:00",
            available_to_engine_at="2026-09-15T07:45:00-05:00",
            source_tier="tier1",
            modality="text",
            channel="direct_dm",
            summary="Learning Thor derived-decision fixture.",
            metadata={"source_project": "Learning Thor"},
        )
        decision = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="reply_target_interpretation",
            decision={
                "reply_target_status": "explicit_formal_reply",
                "target": "person-thor",
            },
            confidence=1.0,
            source_tier="tier1",
            model_epoch="lt-rc7-migration",
            decision_schema="LT-TELEGRAM-DECODER-1.1",
            prestate={
                "reply_target_status": "unknown",
                "source_horizon_event_id": event["event_id"],
            },
        )
        self.assertTrue(decision["record_complete"])
        self.assertEqual(
            decision["source"]["source_kind"],
            "learning_thor_interaction",
        )
        self.assertEqual(
            decision["source"]["source_revision_id"],
            "f" * 64,
        )
        self.assertEqual(
            decision["decision_schema"],
            "LT-TELEGRAM-DECODER-1.1",
        )
        self.assertEqual(
            decision["model_epoch"],
            "lt-rc7-migration",
        )
        self.assertEqual(
            len(decision["record_fingerprint"]),
            64,
        )
        self.assertFalse(
            decision["authority"][
                "downstream_presentation_may_redefine"
            ]
        )

    def test_replay_uses_decision_version_that_existed_at_cutoff(self):
        event = self.event("replay-cutoff")
        d1 = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="replay_fixture",
            decision={"class": "original"},
            confidence=0.6,
            source_tier="tier2",
            model_epoch="epoch-original",
            decision_schema="MSC-REPLAY-FIXTURE-1.0",
            prestate={"state": "before-original"},
        )
        d2 = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="replay_fixture",
            decision={"class": "reanalyzed"},
            confidence=0.9,
            source_tier="tier1",
            model_epoch="epoch-new",
            decision_schema="MSC-REPLAY-FIXTURE-2.0",
            prestate={"prior_decision_id": d1["decision_id"]},
            supersedes_decision_id=d1["decision_id"],
        )
        with self.store.connect() as c:
            c.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                ("2026-09-12T16:10:00+00:00", d1["decision_id"]),
            )
            c.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                ("2026-09-14T16:10:00+00:00", d2["decision_id"]),
            )

        historical = self.store.replay(
            self.relation_id,
            knowledge_cutoff="2026-09-13T00:00:00+00:00",
        )
        self.assertEqual(historical["schema"], "MSC-HISTORIAN-REPLAY-1.0")
        self.assertTrue(historical["read_only"])
        self.assertTrue(historical["historical_lane_only"])
        self.assertFalse(historical["reinference"])
        self.assertFalse(historical["recalibration"])
        selected = [
            item for item in historical["decisions"]
            if item["decision_kind"] == "replay_fixture"
        ]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["decision_id"], d1["decision_id"])
        self.assertEqual(
            selected[0]["decision_schema"],
            "MSC-REPLAY-FIXTURE-1.0",
        )
        self.assertEqual(
            historical["exclusions"]["decisions_created_after_cutoff"],
            1,
        )

        sequence_only = self.store.replay(
            self.relation_id,
            through_sequence=event["ingest_sequence"],
        )
        self.assertFalse(
            sequence_only["horizon"]["historical_version_exact"]
        )
        self.assertEqual(
            sequence_only["horizon"]["decision_version_horizon"],
            "current_accepted_versions_for_event_subset",
        )

        current = self.store.replay(self.relation_id)
        selected_current = [
            item for item in current["decisions"]
            if item["decision_kind"] == "replay_fixture"
        ]
        self.assertEqual(len(selected_current), 1)
        self.assertEqual(
            selected_current[0]["decision_id"],
            d2["decision_id"],
        )

    def test_replay_knowledge_cutoff_excludes_late_event_and_calibration(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="lt-replay-late-source",
            source_revision_id="a" * 64,
            evidence_unit_id="lt-replay-late-message",
            event_time="2026-09-10T12:00:00-05:00",
            available_to_engine_at="2026-09-14T09:00:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Late recovered Learning Thor replay fixture.",
        )
        pre = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="pre_event",
            as_of_time="2026-09-10T12:00:00-05:00",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 1,
                    "confidence": 0.8,
                    "observability": "observed",
                }
            ],
            model_epoch="epoch-replay",
            event_id=event["event_id"],
        )
        post = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="post_event",
            as_of_time="2026-09-10T12:01:00-05:00",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 2,
                    "confidence": 0.8,
                    "observability": "observed",
                }
            ],
            model_epoch="epoch-replay",
            event_id=event["event_id"],
        )
        cal = self.store.record_calibration(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            pre_snapshot_id=pre["snapshot_id"],
            post_snapshot_id=post["snapshot_id"],
            node_key="C",
            coordinate_key="value",
            before=1,
            delta=1,
            after=2,
            confidence=0.8,
            rationale="Replay calibration fixture.",
            model_epoch="epoch-replay",
        )
        with self.store.connect() as c:
            c.execute(
                "UPDATE calibration_decisions SET created_at=? "
                "WHERE calibration_id=?",
                ("2026-09-14T14:05:00+00:00", cal["calibration_id"]),
            )

        before = self.store.state(self.relation_id)["summary"]
        with self.store.connect() as c:
            audit_before = c.execute(
                "SELECT COUNT(*) FROM audit_log WHERE relation_id=?",
                (self.relation_id,),
            ).fetchone()[0]

        replay = self.store.replay(
            self.relation_id,
            knowledge_cutoff="2026-09-13T23:59:59-05:00",
        )
        self.assertNotIn(
            event["event_id"],
            [item["event_id"] for item in replay["events"]],
        )
        self.assertEqual(
            replay["exclusions"]["events_available_after_cutoff"],
            1,
        )
        self.assertEqual(len(replay["calibrations"]), 0)

        after = self.store.state(self.relation_id)["summary"]
        with self.store.connect() as c:
            audit_after = c.execute(
                "SELECT COUNT(*) FROM audit_log WHERE relation_id=?",
                (self.relation_id,),
            ).fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(audit_before, audit_after)
        self.assertFalse(replay["live_state_mutated"])

    def test_replay_manifest_fingerprints_frozen_versions(self):
        event = self.event("replay-manifest")
        decision = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="historical_reproduction",
            decision={"status": "frozen"},
            confidence=1.0,
            source_tier="tier1",
            model_epoch="lt-rc7",
            decision_schema="LT-HISTORIAN-REPLAY-1.0",
            prestate={"source_horizon": event["ingest_sequence"]},
        )
        first = self.store.replay(self.relation_id)
        second = self.store.replay(self.relation_id)
        self.assertEqual(
            first["replay_fingerprint"],
            second["replay_fingerprint"],
        )
        manifest = first["version_manifest"]
        item = next(
            row for row in manifest["decisions"]
            if row["decision_id"] == decision["decision_id"]
        )
        self.assertEqual(item["model_epoch"], "lt-rc7")
        self.assertEqual(
            item["decision_schema"],
            "LT-HISTORIAN-REPLAY-1.0",
        )
        self.assertEqual(
            item["record_fingerprint"],
            decision["record_fingerprint"],
        )
        self.assertTrue(
            first["policy"]["new_interpretation_requires_reanalysis"]
        )

    def test_reanalysis_requires_owner_validation_and_versions_interpretation(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="lt-reanalysis-source",
            source_revision_id="b" * 64,
            evidence_unit_id="lt-reanalysis-message",
            event_time="2026-09-12T08:00:00-05:00",
            available_to_engine_at="2026-09-12T08:05:00-05:00",
            source_tier="tier1",
            modality="text",
            channel="direct_dm",
            summary="Learning Thor reanalysis fixture.",
        )
        original = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="temporal",
            decision_kind="reply_latency_interpretation",
            decision={"class": "unresolved"},
            confidence=0.55,
            source_tier="tier1",
            model_epoch="lt-temporal-1",
            decision_schema="LT-TEMPORAL-1.0",
            prestate={"basis": "original_interpretation"},
        )
        with self.store.connect() as c:
            c.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                (
                    "2026-09-12T14:00:00+00:00",
                    original["decision_id"],
                ),
            )

        with self.assertRaisesRegex(
            ValueError,
            "owning engine",
        ):
            self.store.reanalyze_decision(
                relation_id=self.relation_id,
                prior_decision_id=original["decision_id"],
                decision={"class": "post_view"},
                confidence=0.9,
                model_epoch="lt-temporal-2",
                decision_schema="LT-TEMPORAL-2.0",
                rationale="Recovered decoder evidence.",
                validation={
                    "validation_id": "val-wrong-owner",
                    "status": "approved",
                    "owner_engine": "historian",
                    "validated_by": "owner-admin",
                },
            )

        before = self.store.state(self.relation_id)["summary"]
        result = self.store.reanalyze_decision(
            relation_id=self.relation_id,
            prior_decision_id=original["decision_id"],
            decision={"class": "post_view"},
            confidence=0.9,
            model_epoch="lt-temporal-2",
            decision_schema="LT-TEMPORAL-2.0",
            rationale=(
                "Recovered source makes the prior unresolved timing "
                "interpretation obsolete."
            ),
            validation={
                "validation_id": "val-lt-reanalysis-1",
                "status": "approved",
                "owner_engine": "temporal",
                "validated_by": "owner-admin",
                "basis": {
                    "replay_checked": True,
                    "source_rechecked": True,
                },
            },
        )
        self.assertEqual(
            result["schema"],
            "MSC-HISTORIAN-REANALYSIS-1.0",
        )
        self.assertEqual(result["mode"], "reanalysis")
        self.assertEqual(result["status"], "accepted")
        self.assertEqual(
            result["prior_decision"]["decision_id"],
            original["decision_id"],
        )
        new = result["new_decision"]
        self.assertEqual(new["version"], original["version"] + 1)
        self.assertEqual(
            new["supersedes_decision_id"],
            original["decision_id"],
        )
        self.assertEqual(new["model_epoch"], "lt-temporal-2")
        self.assertEqual(
            new["decision_schema"],
            "LT-TEMPORAL-2.0",
        )
        self.assertEqual(
            new["prestate"]["state"]["mode"],
            "historical_reanalysis",
        )
        self.assertEqual(
            new["prestate"]["state"]["prior_decision"][
                "record_fingerprint"
            ],
            original["record_fingerprint"],
        )
        self.assertFalse(
            result["effects"]["raw_source_mutated"]
        )
        self.assertFalse(
            result["effects"]["calibration_auto_changed"]
        )
        self.assertFalse(
            result["effects"]["snapshot_auto_changed"]
        )
        self.assertFalse(
            result["effects"]["live_state_auto_mutated"]
        )

        records = self.store.decision_records(self.relation_id)
        old = next(
            item for item in records
            if item["decision_id"] == original["decision_id"]
        )
        self.assertTrue(old["accepted"])
        self.assertFalse(old["active"])
        self.assertTrue(new["active"])

        with self.store.connect() as c:
            source_row = c.execute(
                """
                SELECT source_ref,source_revision_id,summary
                FROM evidence_events WHERE event_id=?
                """,
                (event["event_id"],),
            ).fetchone()
        self.assertEqual(
            source_row["source_ref"],
            "lt-reanalysis-source",
        )
        self.assertEqual(
            source_row["source_revision_id"],
            "b" * 64,
        )

        after = self.store.state(self.relation_id)["summary"]
        self.assertEqual(before["events"], after["events"])
        self.assertEqual(
            before["calibrations"] if "calibrations" in before else None,
            after["calibrations"] if "calibrations" in after else None,
        )

        historical = self.store.replay(
            self.relation_id,
            knowledge_cutoff="2026-09-13T00:00:00+00:00",
        )
        selected = [
            item for item in historical["decisions"]
            if item["decision_kind"] == "reply_latency_interpretation"
        ]
        self.assertEqual(len(selected), 1)
        self.assertEqual(
            selected[0]["decision_id"],
            original["decision_id"],
        )

    def test_reanalysis_requires_changed_version_descriptor(self):
        event = self.event("reanalysis-same-version")
        original = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="historian",
            decision_kind="pattern_read",
            decision={"class": "original"},
            confidence=0.5,
            source_tier="tier2",
            model_epoch="historian-1",
            decision_schema="MSC-HISTORIAN-PATTERN-1.0",
            prestate={"basis": "original"},
        )
        with self.assertRaisesRegex(
            ValueError,
            "requires a changed model",
        ):
            self.store.reanalyze_decision(
                relation_id=self.relation_id,
                prior_decision_id=original["decision_id"],
                decision={"class": "same-version"},
                confidence=0.6,
                model_epoch=original["model_epoch"],
                decision_schema=original["decision_schema"],
                architecture_version=original["architecture_version"],
                rationale="No version change fixture.",
                validation={
                    "validation_id": "val-same-version",
                    "status": "approved",
                    "owner_engine": "historian",
                    "validated_by": "owner-admin",
                },
            )

    def test_user_correction_preserves_raw_source_and_versions_decision(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="learning_thor_interaction",
            source_ref="lt-correction-original",
            source_revision_id="d" * 64,
            evidence_unit_id="lt-correction-message",
            event_time="2026-09-15T08:00:00-05:00",
            available_to_engine_at="2026-09-15T08:02:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Original raw source stays immutable.",
        )
        original = self.store.record_decision(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            engine="evidence",
            decision_kind="speaker_attribution",
            decision={"speaker": "unknown"},
            confidence=0.5,
            source_tier="tier1",
            model_epoch="evidence-1",
            decision_schema="MSC-EVIDENCE-ATTRIBUTION-1.0",
            prestate={"speaker": "unknown"},
        )
        with self.store.connect() as c:
            c.execute(
                "UPDATE derived_decisions SET created_at=? WHERE decision_id=?",
                (
                    "2026-09-15T14:00:00+00:00",
                    original["decision_id"],
                ),
            )

        correction = self.store.ingest_user_correction(
            relation_id=self.relation_id,
            claim={
                "summary": "User corrected the speaker attribution.",
                "field": "speaker",
                "corrected_value": "Els",
            },
            source_ref="user-correction:lt-speaker-1",
            source_revision_id="correction-v1",
            correction_time="2026-09-28T10:00:00-05:00",
            source_recheck={
                "status": "verified",
                "checked_by": "owner-admin",
                "basis": "source screenshot rechecked",
            },
            idempotency_key="lt-correction-speaker-1",
            target_event_id=event["event_id"],
            target_decision_id=original["decision_id"],
            replacement_decision={"speaker": "Els"},
            replacement_confidence=1.0,
            owner_validation={
                "status": "approved",
                "owner_engine": "evidence",
                "validation_id": "lt-correction-validation-1",
                "validated_by": "owner-admin",
            },
        )
        self.assertEqual(
            correction["schema"],
            "MSC-EVIDENCE-USER-CORRECTION-1.0",
        )
        self.assertEqual(
            correction["correction"]["status"],
            "derived_version_created",
        )
        self.assertEqual(
            correction["correction_event"]["source_kind"],
            "user_correction",
        )
        self.assertIsNone(
            correction["correction_event"]["supersedes_event_id"]
        )
        self.assertFalse(
            correction["effects"]["raw_source_mutated"]
        )
        new = correction["new_decision"]
        self.assertEqual(
            new["supersedes_decision_id"],
            original["decision_id"],
        )
        self.assertEqual(new["version"], original["version"] + 1)
        self.assertEqual(
            new["prestate"]["state"]["correction_event_id"],
            correction["correction_event"]["event_id"],
        )

        with self.store.connect() as c:
            raw = c.execute(
                """
                SELECT source_ref,source_revision_id,summary,
                       supersedes_event_id
                FROM evidence_events WHERE event_id=?
                """,
                (event["event_id"],),
            ).fetchone()
        self.assertEqual(raw["source_ref"], "lt-correction-original")
        self.assertEqual(raw["source_revision_id"], "d" * 64)
        self.assertEqual(
            raw["summary"],
            "Original raw source stays immutable.",
        )
        self.assertIsNone(raw["supersedes_event_id"])

        records = self.store.decision_records(self.relation_id)
        prior = next(
            item for item in records
            if item["decision_id"] == original["decision_id"]
        )
        self.assertTrue(prior["accepted"])
        self.assertFalse(prior["active"])
        self.assertTrue(new["active"])

        historical = self.store.replay(
            self.relation_id,
            knowledge_cutoff="2026-09-20T00:00:00-05:00",
        )
        selected = [
            item for item in historical["decisions"]
            if item["decision_kind"] == "speaker_attribution"
        ]
        self.assertEqual(len(selected), 1)
        self.assertEqual(
            selected[0]["decision_id"],
            original["decision_id"],
        )

        duplicate = self.store.ingest_user_correction(
            relation_id=self.relation_id,
            claim={
                "summary": "User corrected the speaker attribution.",
                "field": "speaker",
                "corrected_value": "Els",
            },
            source_ref="user-correction:lt-speaker-1",
            source_revision_id="correction-v1",
            correction_time="2026-09-28T10:00:00-05:00",
            source_recheck={
                "status": "verified",
                "checked_by": "owner-admin",
                "basis": "source screenshot rechecked",
            },
            idempotency_key="lt-correction-speaker-1",
            target_decision_id=original["decision_id"],
            replacement_decision={"speaker": "Els"},
            replacement_confidence=1.0,
            owner_validation={
                "status": "approved",
                "owner_engine": "evidence",
                "validation_id": "lt-correction-validation-1",
                "validated_by": "owner-admin",
            },
        )
        self.assertTrue(duplicate["deduplicated"])
        self.assertEqual(
            duplicate["correction"]["correction_id"],
            correction["correction"]["correction_id"],
        )

    def test_user_correction_can_remain_pending_without_rewriting_state(self):
        event = self.event("correction-pending")
        before = self.store.state(self.relation_id)["summary"]
        result = self.store.ingest_user_correction(
            relation_id=self.relation_id,
            claim={
                "summary": "Context correction pending owner recompute.",
                "field": "context",
                "corrected_value": "training",
            },
            source_ref="user-correction:pending-1",
            source_revision_id="correction-v1",
            correction_time="2026-09-28T11:00:00-05:00",
            source_recheck={
                "status": "conflict_preserved",
                "checked_by": "owner-admin",
            },
            idempotency_key="lt-correction-pending-1",
            target_event_id=event["event_id"],
        )
        self.assertEqual(
            result["correction"]["status"],
            "recorded_pending_owner_recompute",
        )
        self.assertIsNone(result["new_decision"])
        self.assertFalse(
            result["effects"]["downstream_recomputed_automatically"]
        )
        after = self.store.state(self.relation_id)["summary"]
        self.assertEqual(
            after["events"],
            before["events"] + 1,
        )
        self.assertEqual(
            after["decisions"],
            before["decisions"],
        )
        self.assertEqual(
            after["user_corrections"],
            before["user_corrections"] + 1,
        )

        with self.assertRaisesRegex(
            ValueError,
            "idempotency_key is already bound",
        ):
            self.store.ingest_user_correction(
                relation_id=self.relation_id,
                claim={
                    "summary": "Different correction payload.",
                    "field": "context",
                    "corrected_value": "travel",
                },
                source_ref="user-correction:pending-1",
                source_revision_id="correction-v1",
                correction_time="2026-09-28T11:00:00-05:00",
                source_recheck={
                    "status": "conflict_preserved",
                    "checked_by": "owner-admin",
                },
                idempotency_key="lt-correction-pending-1",
                target_event_id=event["event_id"],
            )

    def test_r_action_ladder_maps_all_r0_r10_semantics(self):
        cases = [
            (0, {"romantic_coding_present": False}),
            (1, {"romantic_adjacent_play": True}),
            (2, {"clear_light_flirting": True}),
            (3, {"direct_romantic_affection_or_attraction": True}),
            (4, {"direct_romantic_affection_premise_or_bid": True}),
            (5, {"enacted_romantic_physical_affection": True}),
            (6, {"sustained_romantic_intimacy": True}),
            (7, {"explicit_romantic_feelings_or_desire": True}),
            (8, {"explicit_romantic_pursuit": True}),
            (9, {"explicit_partner_selection_bid": True}),
            (10, {"mutual_relationship_selection_action": True}),
        ]
        for rung, features in cases:
            event = self.event(f"r-ladder-{rung}")
            item = self.store.classify_r_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                romantic_action_features=features,
            )
            self.assertEqual(
                item["selected_rung_code"],
                f"R{rung}",
            )
            self.assertEqual(item["status"], "CLASSIFIED")
            self.assertEqual(
                item["semantic_schema"],
                "LT-RS-ACTION-SEM-0.1",
            )
            self.assertTrue(item["verification"]["ok"])

    def test_r_action_ladder_preserves_actor_target_and_source_tier(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="r-ladder-tier2",
            source_revision_id="r-ladder-tier2-v1",
            evidence_unit_id="r-ladder-tier2-unit",
            event_time="2026-09-12T18:00:00+00:00",
            available_to_engine_at="2026-09-12T18:00:00+00:00",
            source_tier="tier2",
            modality="telegram_screenshot",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Explicit romantic feelings fixture.",
        )
        item = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features={
                "explicit_romantic_feelings_or_desire": True,
            },
        )
        self.assertEqual(item["selected_rung_code"], "R7")
        self.assertEqual(item["actor_person_id"], "person-thor")
        self.assertEqual(item["target_person_id"], "person-els")
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            item["source_manifest"]["source_tier"],
            "tier2",
        )

    def test_r_action_ladder_multiple_features_use_current_semantic_order_with_review_flag(self):
        event = self.event("r-ladder-r5-r6")
        item = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features={
                "enacted_romantic_physical_affection": True,
                "sustained_romantic_intimacy": True,
            },
        )
        self.assertEqual(item["selected_rung_code"], "R6")
        self.assertEqual(item["matched_rungs"], ["R5", "R6"])
        self.assertIn(
            "R5_R6_ORDER_REVIEW_PRESSURE",
            item["review_flags"],
        )
        self.assertFalse(
            item["metadata"]["rung_meanings_auto_rewritten"]
        )
        self.assertFalse(
            item["metadata"]["threshold_calibration_performed"]
        )

    def test_r_action_ladder_unknown_no_data_does_not_invent_rung(self):
        event = self.event("r-ladder-unknown")
        item = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features={},
        )
        self.assertIsNone(item["selected_rung"])
        self.assertIsNone(item["selected_rung_code"])
        self.assertEqual(item["matched_rungs"], [])
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(item["semantic_class"])

    def test_r_action_ladder_r10_does_not_mutate_selection_consent_or_wall(self):
        event = self.event("r-ladder-r10")
        before = self.store.state(self.relation_id)
        item = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features={
                "mutual_relationship_selection_action": True,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["selected_rung_code"], "R10")
        self.assertTrue(
            item["metadata"]["r10_feeds_dc_rel_evaluation_only"]
        )
        self.assertFalse(
            item["metadata"]["r10_replaces_formal_selection"]
        )
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )

    def test_r_action_ladder_rejects_unknown_or_contradictory_features(self):
        event = self.event("r-ladder-invalid")
        with self.assertRaisesRegex(
            ValueError,
            "unsupported romantic action feature",
        ):
            self.store.classify_r_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                romantic_action_features={"invented_rung": True},
            )
        with self.assertRaisesRegex(
            ValueError,
            "romantic feature flags conflict",
        ):
            self.store.classify_r_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                romantic_action_features={
                    "romantic_coding_present": False,
                    "clear_light_flirting": True,
                },
            )

    def test_r_action_ladder_verified_dedupe_and_tamper_block(self):
        event = self.event("r-ladder-dedupe")
        features = {
            "direct_romantic_affection_premise_or_bid": True,
        }
        first = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features=features,
        )
        second = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features=features,
        )
        self.assertEqual(
            first["assessment_id"],
            second["assessment_id"],
        )
        self.assertTrue(second["deduplicated"])
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE r_action_ladder_assessments
                SET selected_rung=10
                WHERE assessment_id=?
                """,
                (first["assessment_id"],),
            )
        verification = (
            self.store.verify_r_action_ladder_assessment(
                first["assessment_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "r_action_selected_rung_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing ladder readback verification failed",
        ):
            self.store.classify_r_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                romantic_action_features=features,
            )

    def test_s_action_ladder_maps_all_s0_s10_semantics(self):
        cases = [
            (0, {"s_domain_loading_present": False}),
            (1, {"low_s_implication_or_intimate_physical_cue": True}),
            (
                2,
                {
                    "clear_suggestive_or_sexualized_teasing": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                3,
                {
                    "explicit_dyadic_sexual_language_or_teasing": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                4,
                {
                    "explicit_sexual_proposition_or_intent": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                5,
                {
                    "sexualized_physical_contact": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                6,
                {
                    "nudity_or_intentional_erotic_exposure": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                7,
                {
                    "non_penetrative_sexual_activity": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                8,
                {
                    "penetrative_sexual_activity": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                9,
                {
                    "sustained_multi_act_high_s_enactment": True,
                    "dyadic_directedness_established": True,
                },
            ),
            (
                10,
                {
                    "highest_mutual_sexual_action_band": True,
                    "dyadic_directedness_established": True,
                },
            ),
        ]
        for rung, features in cases:
            event = self.event(f"s-ladder-{rung}")
            item = self.store.classify_s_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                sexual_action_features=features,
            )
            self.assertEqual(
                item["selected_rung_code"],
                f"S{rung}",
            )
            self.assertEqual(item["status"], "CLASSIFIED")
            self.assertEqual(
                item["semantic_schema"],
                "LT-RS-ACTION-SEM-0.1",
            )
            self.assertTrue(item["verification"]["ok"])

    def test_s_action_ladder_preserves_actor_target_and_source_tier(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="s-ladder-tier2",
            source_revision_id="s-ladder-tier2-v1",
            evidence_unit_id="s-ladder-tier2-unit",
            event_time="2026-09-12T18:00:00+00:00",
            available_to_engine_at="2026-09-12T18:00:00+00:00",
            source_tier="tier2",
            modality="telegram_screenshot",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Explicit S-domain semantic fixture.",
        )
        item = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features={
                "explicit_sexual_proposition_or_intent": True,
                "dyadic_directedness_established": True,
            },
        )
        self.assertEqual(item["selected_rung_code"], "S4")
        self.assertEqual(item["actor_person_id"], "person-thor")
        self.assertEqual(item["target_person_id"], "person-els")
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            item["source_manifest"]["source_tier"],
            "tier2",
        )

    def test_s_action_ladder_high_content_without_dyadic_direction_stays_content_only(self):
        event = self.event("s-ladder-content-only")
        item = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features={
                "explicit_dyadic_sexual_language_or_teasing": True,
                "dyadic_directedness_established": False,
            },
        )
        self.assertIsNone(item["selected_rung"])
        self.assertIsNone(item["selected_rung_code"])
        self.assertEqual(item["matched_rungs"], ["S3"])
        self.assertEqual(
            item["status"],
            "CONTENT_ONLY_NO_DYADIC_RUNG",
        )
        self.assertIn(
            "HIGH_S_CONTENT_WITHOUT_DYADIC_DIRECTEDNESS",
            item["review_flags"],
        )
        self.assertFalse(
            item["metadata"][
                "high_s_content_without_directedness_promoted"
            ]
        )

    def test_s_action_ladder_s9_s10_review_pressure_and_semantic_stability(self):
        event = self.event("s-ladder-s9-s10")
        item = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features={
                "sustained_multi_act_high_s_enactment": True,
                "highest_mutual_sexual_action_band": True,
                "dyadic_directedness_established": True,
            },
        )
        self.assertEqual(item["selected_rung_code"], "S10")
        self.assertEqual(item["matched_rungs"], ["S9", "S10"])
        self.assertIn(
            "S9_S10_DIFFERENTIATION_REVIEW_PRESSURE",
            item["review_flags"],
        )
        self.assertFalse(
            item["metadata"]["rung_meanings_auto_rewritten"]
        )
        self.assertFalse(
            item["metadata"]["threshold_calibration_performed"]
        )

    def test_s_action_ladder_unknown_no_data_does_not_invent_s0(self):
        event = self.event("s-ladder-unknown")
        item = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features={},
        )
        self.assertIsNone(item["selected_rung"])
        self.assertIsNone(item["selected_rung_code"])
        self.assertEqual(item["matched_rungs"], [])
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(item["semantic_class"])

    def test_s_action_ladder_never_grants_consent_or_mutates_gate_wall(self):
        event = self.event("s-ladder-consent")
        before = self.store.state(self.relation_id)
        item = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features={
                "highest_mutual_sexual_action_band": True,
                "dyadic_directedness_established": True,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["selected_rung_code"], "S10")
        self.assertFalse(
            item["metadata"]["consent_inferred_from_rung"]
        )
        self.assertFalse(
            item["metadata"][
                "conversational_s1_s4_grants_physical_permission"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "prior_physical_action_grants_current_consent"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "severe_intoxication_boundary_can_be_overridden_by_rung"
            ]
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )

    def test_s_action_ladder_validation_dedupe_and_tamper_guard(self):
        event = self.event("s-ladder-guard")
        with self.assertRaisesRegex(
            ValueError,
            "unsupported sexual action feature",
        ):
            self.store.classify_s_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                sexual_action_features={"invented_s_rung": True},
            )
        with self.assertRaisesRegex(
            ValueError,
            "sexual feature flags conflict",
        ):
            self.store.classify_s_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                sexual_action_features={
                    "s_domain_loading_present": False,
                    "clear_suggestive_or_sexualized_teasing": True,
                },
            )

        features = {
            "clear_suggestive_or_sexualized_teasing": True,
            "dyadic_directedness_established": True,
        }
        first = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features=features,
        )
        second = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features=features,
        )
        self.assertEqual(
            first["assessment_id"],
            second["assessment_id"],
        )
        self.assertTrue(second["deduplicated"])
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE s_action_ladder_assessments
                SET selected_rung=10
                WHERE assessment_id=?
                """,
                (first["assessment_id"],),
            )
        verification = (
            self.store.verify_s_action_ladder_assessment(
                first["assessment_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "s_action_selected_rung_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing ladder readback verification failed",
        ):
            self.store.classify_s_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                sexual_action_features=features,
            )

    def test_initiator_classification_uses_first_actor_in_sequence(self):
        first = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-first",
            source_revision_id="init-first-v1",
            evidence_unit_id="init-first-unit",
            event_time="2026-09-12T18:00:00+00:00",
            available_to_engine_at="2026-09-12T18:00:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Thor opens the branch.",
        )
        second = self.event("init-second")
        item = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[
                first["event_id"],
                second["event_id"],
            ],
        )
        self.assertEqual(item["classification"], "PERSON_INITIATED")
        self.assertEqual(item["status"], "CLASSIFIED_FROM_SEQUENCE")
        self.assertEqual(item["initiator_person_id"], "person-thor")
        self.assertEqual(item["first_actor_person_id"], "person-thor")
        self.assertEqual(item["initiation_mode"], "PERSON")
        self.assertTrue(item["verification"]["ok"])

    def test_initiator_classification_later_actor_does_not_rewrite_opener(self):
        first = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-open",
            source_revision_id="init-open-v1",
            evidence_unit_id="init-open-unit",
            event_time="2026-09-12T18:10:00+00:00",
            available_to_engine_at="2026-09-12T18:10:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Thor opens.",
        )
        later = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-later",
            source_revision_id="init-later-v1",
            evidence_unit_id="init-later-unit",
            event_time="2026-09-12T18:11:00+00:00",
            available_to_engine_at="2026-09-12T18:11:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Els later drives the branch.",
        )
        item = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[
                first["event_id"],
                later["event_id"],
            ],
        )
        self.assertEqual(item["initiator_person_id"], "person-thor")
        self.assertFalse(
            item["metadata"][
                "later_autonomous_contribution_rewrites_initiator"
            ]
        )
        self.assertFalse(
            item["metadata"]["driver_used_to_infer_initiator"]
        )
        self.assertFalse(
            item["metadata"]["highest_rung_used_to_infer_initiator"]
        )

    def test_initiator_classification_supports_explicit_mutual_only(self):
        first = self.event("init-mutual-a")
        second = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-mutual-b",
            source_revision_id="init-mutual-b-v1",
            evidence_unit_id="init-mutual-b-unit",
            event_time="2026-09-12T18:20:00+00:00",
            available_to_engine_at="2026-09-12T18:20:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Co-emergent source packet.",
        )
        ordinary = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[
                first["event_id"],
                second["event_id"],
            ],
        )
        self.assertNotEqual(
            ordinary["initiation_mode"],
            "MUTUAL_CO_EMERGENT",
        )

        mutual = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[
                first["event_id"],
                second["event_id"],
            ],
            source_controlled={
                "mode": "MUTUAL_CO_EMERGENT",
                "basis": "Source packet explicitly marks co-emergent opening.",
            },
        )
        self.assertEqual(
            mutual["classification"],
            "MUTUAL_CO_EMERGENT_INITIATION",
        )
        self.assertEqual(
            mutual["status"],
            "CLASSIFIED_SOURCE_CONTROLLED",
        )
        self.assertIsNone(mutual["initiator_person_id"])
        self.assertFalse(
            mutual["metadata"][
                "mutual_initiation_inferred_from_participation"
            ]
        )

    def test_initiator_classification_preserves_conflicting_explicit_source(self):
        first = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-conflict",
            source_revision_id="init-conflict-v1",
            evidence_unit_id="init-conflict-unit",
            event_time="2026-09-12T18:30:00+00:00",
            available_to_engine_at="2026-09-12T18:30:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Sequence says Thor first.",
        )
        item = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[first["event_id"]],
            source_controlled={
                "mode": "PERSON",
                "person_id": "person-els",
                "basis": "Conflicting source-controlled initiator fixture.",
            },
        )
        self.assertEqual(
            item["classification"],
            "CONFLICTING_INITIATOR_EVIDENCE",
        )
        self.assertEqual(item["status"], "UNKNOWN_CONFLICT")
        self.assertIsNone(item["initiator_person_id"])
        self.assertEqual(item["first_actor_person_id"], "person-thor")

    def test_initiator_classification_missing_first_actor_stays_unknown(self):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-unknown",
            source_revision_id="init-unknown-v1",
            evidence_unit_id="init-unknown-unit",
            event_time="2026-09-12T18:40:00+00:00",
            available_to_engine_at="2026-09-12T18:40:00+00:00",
            source_tier="tier1",
            modality="message",
            summary="Actor unavailable in source.",
        )
        item = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[event["event_id"]],
        )
        self.assertEqual(item["classification"], "UNKNOWN_INITIATOR")
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(item["initiator_person_id"])

    def test_initiator_classification_preserves_weakest_tier_and_read_only_state(self):
        first = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-tier1",
            source_revision_id="init-tier1-v1",
            evidence_unit_id="init-tier1-unit",
            event_time="2026-09-12T18:50:00+00:00",
            available_to_engine_at="2026-09-12T18:50:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Tier1 opening.",
        )
        second = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="init-tier2",
            source_revision_id="init-tier2-v1",
            evidence_unit_id="init-tier2-unit",
            event_time="2026-09-12T18:51:00+00:00",
            available_to_engine_at="2026-09-12T18:51:00+00:00",
            source_tier="tier2",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Tier2 continuation.",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[
                first["event_id"],
                second["event_id"],
            ],
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])
        self.assertFalse(item["metadata"]["wall_state_mutated"])
        self.assertFalse(item["metadata"]["relationship_state_mutated"])
        self.assertFalse(item["metadata"]["source_evidence_mutated"])

    def test_initiator_classification_validates_inputs_dedupes_and_detects_tamper(self):
        event = self.event("init-guard")
        with self.assertRaisesRegex(
            ValueError,
            "actor_sequence must be a list",
        ):
            self.store.classify_initiator(
                relation_id=self.relation_id,
                actor_sequence=event["event_id"],
            )
        with self.assertRaisesRegex(
            ValueError,
            "source-controlled directionality requires basis",
        ):
            self.store.classify_initiator(
                relation_id=self.relation_id,
                actor_sequence=[event["event_id"]],
                source_controlled={
                    "mode": "PERSON",
                    "person_id": "person-els",
                },
            )

        first = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[event["event_id"]],
        )
        second = self.store.classify_initiator(
            relation_id=self.relation_id,
            actor_sequence=[event["event_id"]],
        )
        self.assertEqual(
            first["classification_id"],
            second["classification_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_initiator_classifications
                SET initiator_person_id='person-thor'
                WHERE classification_id=?
                """,
                (first["classification_id"],),
            )
        verification = self.store.verify_initiator_classification(
            first["classification_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "initiator_person_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing initiator readback verification failed",
        ):
            self.store.classify_initiator(
                relation_id=self.relation_id,
                actor_sequence=[event["event_id"]],
            )

    def test_reciprocity_classification_maps_rc0_rc5(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-probe",
            source_revision_id="reciprocity-probe-v1",
            evidence_unit_id="reciprocity-probe-unit",
            event_time="2026-09-12T19:00:00+00:00",
            available_to_engine_at="2026-09-12T19:00:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe event.",
        )
        rc0 = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_semantics={"response_occurred": False},
        )
        self.assertEqual(rc0["reciprocity_code"], "RC0")
        self.assertEqual(rc0["status"], "CLASSIFIED")

        cases = [
            (
                1,
                {"receipt_or_acknowledgement": True},
            ),
            (
                2,
                {"direct_reply_or_continuation": True},
            ),
            (
                3,
                {
                    "comfortable_or_playful_same_domain_response":
                        True
                },
            ),
            (
                4,
                {
                    "same_code_reciprocity_or_voluntary_sustain":
                        True
                },
            ),
            (
                5,
                {
                    "autonomous_other_person_directional_return":
                        True
                },
            ),
        ]
        for level, semantics in cases:
            response = self.store.record_event(
                relation_id=self.relation_id,
                source_kind="ingest_artifact",
                source_ref=f"reciprocity-response-{level}",
                source_revision_id=f"reciprocity-response-{level}-v1",
                evidence_unit_id=f"reciprocity-response-{level}-unit",
                event_time=f"2026-09-12T19:0{level}:00+00:00",
                available_to_engine_at=f"2026-09-12T19:0{level}:00+00:00",
                source_tier="tier1",
                modality="message",
                actor_person_id="person-els",
                target_person_id="person-thor",
                summary=f"Reciprocity level {level} fixture.",
            )
            item = self.store.classify_reciprocity(
                relation_id=self.relation_id,
                probe_event_id=probe["event_id"],
                response_event_id=response["event_id"],
                response_semantics=semantics,
            )
            self.assertEqual(
                item["reciprocity_code"],
                f"RC{level}",
            )
            self.assertEqual(item["status"], "CLASSIFIED")
            self.assertTrue(item["verification"]["ok"])

    def test_reciprocity_observed_response_without_semantic_support_stays_unresolved(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-unresolved-probe",
            source_revision_id="reciprocity-unresolved-probe-v1",
            evidence_unit_id="reciprocity-unresolved-probe-unit",
            event_time="2026-09-12T19:10:00+00:00",
            available_to_engine_at="2026-09-12T19:10:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-unresolved-response",
            source_revision_id="reciprocity-unresolved-response-v1",
            evidence_unit_id="reciprocity-unresolved-response-unit",
            event_time="2026-09-12T19:11:00+00:00",
            available_to_engine_at="2026-09-12T19:11:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Observed response without decoded reciprocity depth.",
        )
        item = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={"response_occurred": True},
        )
        self.assertIsNone(item["reciprocity_level"])
        self.assertIsNone(item["reciprocity_code"])
        self.assertEqual(
            item["status"],
            "RESPONSE_OBSERVED_RECIPROCITY_UNRESOLVED",
        )
        self.assertFalse(
            item["metadata"][
                "response_occurrence_is_same_code_reciprocity"
            ]
        )

    def test_reciprocity_same_domain_response_does_not_auto_promote_same_code(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-rc3-probe",
            source_revision_id="reciprocity-rc3-probe-v1",
            evidence_unit_id="reciprocity-rc3-probe-unit",
            event_time="2026-09-12T19:20:00+00:00",
            available_to_engine_at="2026-09-12T19:20:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-rc3-response",
            source_revision_id="reciprocity-rc3-response-v1",
            evidence_unit_id="reciprocity-rc3-response-unit",
            event_time="2026-09-12T19:21:00+00:00",
            available_to_engine_at="2026-09-12T19:21:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Comfortable same-domain response.",
        )
        item = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "response_occurred": True,
                "comfortable_or_playful_same_domain_response":
                    True,
            },
        )
        self.assertEqual(item["reciprocity_code"], "RC3")
        self.assertNotIn("RC4", item["matched_levels"])
        self.assertFalse(
            item["metadata"][
                "comfortable_same_domain_response_is_same_code"
            ]
        )
        self.assertTrue(
            item["metadata"][
                "same_code_reciprocity_requires_explicit_support"
            ]
        )

    def test_reciprocity_rc4_does_not_install_sustain_or_selection_state(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-rc4-probe",
            source_revision_id="reciprocity-rc4-probe-v1",
            evidence_unit_id="reciprocity-rc4-probe-unit",
            event_time="2026-09-12T19:30:00+00:00",
            available_to_engine_at="2026-09-12T19:30:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-rc4-response",
            source_revision_id="reciprocity-rc4-response-v1",
            evidence_unit_id="reciprocity-rc4-response-unit",
            event_time="2026-09-12T19:31:00+00:00",
            available_to_engine_at="2026-09-12T19:31:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Same-code return.",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "same_code_reciprocity_or_voluntary_sustain":
                    True,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["reciprocity_code"], "RC4")
        self.assertFalse(
            item["metadata"]["reciprocity_implies_sustain"]
        )
        self.assertFalse(
            item["metadata"]["reciprocity_implies_formal_selection"]
        )
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )

    def test_reciprocity_rc5_consumes_explicit_directionality_without_writing_it(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-rc5-probe",
            source_revision_id="reciprocity-rc5-probe-v1",
            evidence_unit_id="reciprocity-rc5-probe-unit",
            event_time="2026-09-12T19:40:00+00:00",
            available_to_engine_at="2026-09-12T19:40:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-rc5-response",
            source_revision_id="reciprocity-rc5-response-v1",
            evidence_unit_id="reciprocity-rc5-response-unit",
            event_time="2026-09-12T19:41:00+00:00",
            available_to_engine_at="2026-09-12T19:41:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Explicit autonomous directional return.",
        )
        before_initiators = (
            self.store.list_initiator_classifications(
                self.relation_id
            )
        )
        item = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "autonomous_other_person_directional_return":
                    True,
            },
        )
        after_initiators = (
            self.store.list_initiator_classifications(
                self.relation_id
            )
        )
        self.assertEqual(item["reciprocity_code"], "RC5")
        self.assertEqual(before_initiators, after_initiators)
        self.assertFalse(
            item["metadata"]["level5_writes_initiator_state"]
        )
        self.assertFalse(
            item["metadata"]["level5_writes_reinitiation_state"]
        )
        self.assertFalse(
            item["metadata"]["level5_writes_escalation_state"]
        )

    def test_reciprocity_conflict_and_weakest_source_tier_are_preserved(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-tier-probe",
            source_revision_id="reciprocity-tier-probe-v1",
            evidence_unit_id="reciprocity-tier-probe-unit",
            event_time="2026-09-12T19:50:00+00:00",
            available_to_engine_at="2026-09-12T19:50:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Tier1 probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-tier-response",
            source_revision_id="reciprocity-tier-response-v1",
            evidence_unit_id="reciprocity-tier-response-unit",
            event_time="2026-09-12T19:51:00+00:00",
            available_to_engine_at="2026-09-12T19:51:00+00:00",
            source_tier="tier2",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Tier2 response.",
        )
        conflict = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={"response_occurred": False},
        )
        self.assertEqual(conflict["status"], "UNKNOWN_CONFLICT")
        self.assertIsNone(conflict["reciprocity_level"])
        self.assertEqual(conflict["source_tier"], "tier2")

        unknown = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_semantics={},
        )
        self.assertEqual(unknown["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(unknown["reciprocity_level"])

    def test_reciprocity_validation_dedupe_and_tamper_guard(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-guard-probe",
            source_revision_id="reciprocity-guard-probe-v1",
            evidence_unit_id="reciprocity-guard-probe-unit",
            event_time="2026-09-12T20:00:00+00:00",
            available_to_engine_at="2026-09-12T20:00:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reciprocity-guard-response",
            source_revision_id="reciprocity-guard-response-v1",
            evidence_unit_id="reciprocity-guard-response-unit",
            event_time="2026-09-12T20:01:00+00:00",
            available_to_engine_at="2026-09-12T20:01:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Response.",
        )
        with self.assertRaisesRegex(
            ValueError,
            "unsupported response semantic",
        ):
            self.store.classify_reciprocity(
                relation_id=self.relation_id,
                probe_event_id=probe["event_id"],
                response_event_id=response["event_id"],
                response_semantics={"invented_reciprocity": True},
            )
        with self.assertRaisesRegex(
            ValueError,
            "positive reciprocity semantics require response_event_id",
        ):
            self.store.classify_reciprocity(
                relation_id=self.relation_id,
                probe_event_id=probe["event_id"],
                response_semantics={
                    "same_code_reciprocity_or_voluntary_sustain":
                        True,
                },
            )

        semantics = {"direct_reply_or_continuation": True}
        first = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics=semantics,
        )
        second = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics=semantics,
        )
        self.assertEqual(
            first["classification_id"],
            second["classification_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_reciprocity_classifications
                SET reciprocity_level=5
                WHERE classification_id=?
                """,
                (first["classification_id"],),
            )
        verification = (
            self.store.verify_reciprocity_classification(
                first["classification_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "reciprocity_level_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing reciprocity readback verification failed",
        ):
            self.store.classify_reciprocity(
                relation_id=self.relation_id,
                probe_event_id=probe["event_id"],
                response_event_id=response["event_id"],
                response_semantics=semantics,
            )

    def test_sustain_classification_requires_voluntary_continuation_across_fresh_turns(self):
        events = [
            self.event("sustain-positive-a"),
            self.event("sustain-positive-b"),
            self.event("sustain-positive-c"),
        ]
        item = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[
                event["event_id"] for event in events
            ],
            continuity_semantics={
                "voluntary_continuation_across_fresh_turns": True,
                "fresh_turn_count": 3,
            },
        )
        self.assertEqual(item["sustain_state"], "SUSTAINED")
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertEqual(item["fresh_turn_count"], 3)
        self.assertTrue(
            item["metadata"][
                "sustain_means_voluntary_continuation_across_fresh_turns"
            ]
        )
        self.assertTrue(item["verification"]["ok"])

    def test_sustain_classification_explicit_branch_end_can_be_not_sustained(self):
        event = self.event("sustain-ended")
        item = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[event["event_id"]],
            continuity_semantics={
                "explicit_branch_end_without_voluntary_continuation":
                    True,
                "fresh_turn_count": 0,
            },
        )
        self.assertEqual(
            item["sustain_state"],
            "NOT_SUSTAINED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertFalse(
            item["metadata"][
                "branch_end_without_observation_is_failure"
            ]
        )

    def test_sustain_classification_unread_or_short_resolution_window_stays_unresolved(self):
        event = self.event("sustain-unresolved")
        unread = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[event["event_id"]],
            continuity_semantics={
                "unread_or_unseen": True,
            },
        )
        self.assertEqual(unread["sustain_state"], "UNKNOWN")
        self.assertEqual(
            unread["status"],
            "UNKNOWN_UNRESOLVED",
        )
        self.assertFalse(
            unread["metadata"]["unread_time_is_negative_sustain"]
        )

        short_window = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[event["event_id"]],
            continuity_semantics={
                "insufficient_resolution_window": True,
            },
        )
        self.assertEqual(
            short_window["status"],
            "UNKNOWN_UNRESOLVED",
        )
        self.assertFalse(
            short_window["metadata"][
                "insufficient_resolution_window_is_failure"
            ]
        )

    def test_sustain_classification_does_not_promote_reciprocity_into_sustain(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="sustain-reciprocity-probe",
            source_revision_id="sustain-reciprocity-probe-v1",
            evidence_unit_id="sustain-reciprocity-probe-unit",
            event_time="2026-09-12T20:10:00+00:00",
            available_to_engine_at="2026-09-12T20:10:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="sustain-reciprocity-response",
            source_revision_id="sustain-reciprocity-response-v1",
            evidence_unit_id="sustain-reciprocity-response-unit",
            event_time="2026-09-12T20:11:00+00:00",
            available_to_engine_at="2026-09-12T20:11:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Same-code reciprocity.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "same_code_reciprocity_or_voluntary_sustain":
                    True,
            },
        )
        self.assertEqual(
            reciprocity["reciprocity_code"],
            "RC4",
        )

        sustain = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[
                probe["event_id"],
                response["event_id"],
            ],
            continuity_semantics={},
        )
        self.assertEqual(sustain["sustain_state"], "UNKNOWN")
        self.assertEqual(sustain["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(
            sustain["metadata"][
                "reciprocity_automatically_installs_sustain"
            ]
        )

    def test_sustain_classification_preserves_conflicting_continuity_evidence(self):
        events = [
            self.event("sustain-conflict-a"),
            self.event("sustain-conflict-b"),
        ]
        item = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[
                event["event_id"] for event in events
            ],
            continuity_semantics={
                "voluntary_continuation_across_fresh_turns": True,
                "explicit_branch_end_without_voluntary_continuation":
                    True,
                "fresh_turn_count": 2,
            },
        )
        self.assertEqual(item["sustain_state"], "UNKNOWN")
        self.assertEqual(item["status"], "UNKNOWN_CONFLICT")

    def test_sustain_classification_preserves_weakest_tier_and_read_only_state(self):
        first = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="sustain-tier1",
            source_revision_id="sustain-tier1-v1",
            evidence_unit_id="sustain-tier1-unit",
            event_time="2026-09-12T20:20:00+00:00",
            available_to_engine_at="2026-09-12T20:20:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Tier1 turn.",
        )
        second = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="sustain-tier2",
            source_revision_id="sustain-tier2-v1",
            evidence_unit_id="sustain-tier2-unit",
            event_time="2026-09-12T20:21:00+00:00",
            available_to_engine_at="2026-09-12T20:21:00+00:00",
            source_tier="tier2",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Tier2 fresh continuation.",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[
                first["event_id"],
                second["event_id"],
            ],
            continuity_semantics={
                "voluntary_continuation_across_fresh_turns": True,
                "fresh_turn_count": 2,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["source_evidence_mutated"]
        )
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )

    def test_sustain_classification_validates_dedupes_and_detects_tamper(self):
        events = [
            self.event("sustain-guard-a"),
            self.event("sustain-guard-b"),
        ]
        with self.assertRaisesRegex(
            ValueError,
            "episode_event_ids must be a list",
        ):
            self.store.classify_sustain(
                relation_id=self.relation_id,
                episode_event_ids=events[0]["event_id"],
                continuity_semantics={},
            )
        with self.assertRaisesRegex(
            ValueError,
            "sustained continuation requires at least two fresh turns",
        ):
            self.store.classify_sustain(
                relation_id=self.relation_id,
                episode_event_ids=[events[0]["event_id"]],
                continuity_semantics={
                    "voluntary_continuation_across_fresh_turns": True,
                    "fresh_turn_count": 1,
                },
            )

        semantics = {
            "voluntary_continuation_across_fresh_turns": True,
            "fresh_turn_count": 2,
        }
        ids = [event["event_id"] for event in events]
        first = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=ids,
            continuity_semantics=semantics,
        )
        second = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=ids,
            continuity_semantics=semantics,
        )
        self.assertEqual(
            first["classification_id"],
            second["classification_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_sustain_classifications
                SET sustain_state='NOT_SUSTAINED'
                WHERE classification_id=?
                """,
                (first["classification_id"],),
            )
        verification = (
            self.store.verify_sustain_classification(
                first["classification_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "sustain_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing sustain readback verification failed",
        ):
            self.store.classify_sustain(
                relation_id=self.relation_id,
                episode_event_ids=ids,
                continuity_semantics=semantics,
            )

    def test_reinitiation_classification_requires_separate_independent_return(self):
        prior = self.event("reinit-positive-prior")
        returned = self.event("reinit-positive-return")
        item = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[returned["event_id"]],
            separation_semantics={
                "separate_later_episode": True,
                "independent_return": True,
                "same_burst_continuation": False,
                "source_basis":
                    "Explicit later-episode return fixture.",
            },
        )
        self.assertEqual(
            item["reinitiation_state"],
            "REINITIATED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertEqual(
            item["reinitiator_person_id"],
            "person-els",
        )
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"]["time_gap_alone_is_reinitiation"]
        )

    def test_reinitiation_classification_same_burst_is_not_reinitiation(self):
        prior = self.event("reinit-burst-prior")
        continued = self.event("reinit-burst-return")
        item = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[continued["event_id"]],
            separation_semantics={
                "separate_later_episode": False,
                "independent_return": False,
                "same_burst_continuation": True,
            },
        )
        self.assertEqual(
            item["reinitiation_state"],
            "NOT_REINITIATED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertIsNone(item["reinitiator_person_id"])
        self.assertFalse(
            item["metadata"][
                "same_burst_continuation_is_reinitiation"
            ]
        )

    def test_reinitiation_classification_missing_or_unresolved_boundary_stays_unknown(self):
        prior = self.event("reinit-unknown-prior")
        returned = self.event("reinit-unknown-return")
        unknown = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[returned["event_id"]],
            separation_semantics={},
        )
        self.assertEqual(
            unknown["reinitiation_state"],
            "UNKNOWN",
        )
        self.assertEqual(
            unknown["status"],
            "UNKNOWN_NO_DATA",
        )

        unresolved = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[returned["event_id"]],
            separation_semantics={
                "insufficient_episode_boundary_evidence": True,
            },
        )
        self.assertEqual(
            unresolved["reinitiation_state"],
            "UNKNOWN",
        )
        self.assertEqual(
            unresolved["status"],
            "UNKNOWN_UNRESOLVED",
        )

    def test_reinitiation_classification_preserves_conflict_and_does_not_promote_sustain(self):
        events = [
            self.event("reinit-conflict-prior"),
            self.event("reinit-conflict-return"),
        ]
        conflict = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[events[0]["event_id"]],
            return_episode_event_ids=[events[1]["event_id"]],
            separation_semantics={
                "separate_later_episode": True,
                "independent_return": True,
                "same_burst_continuation": True,
            },
        )
        self.assertEqual(
            conflict["reinitiation_state"],
            "UNKNOWN",
        )
        self.assertEqual(
            conflict["status"],
            "UNKNOWN_CONFLICT",
        )

        sustain = self.store.classify_sustain(
            relation_id=self.relation_id,
            episode_event_ids=[
                events[0]["event_id"],
                events[1]["event_id"],
            ],
            continuity_semantics={
                "voluntary_continuation_across_fresh_turns": True,
                "fresh_turn_count": 2,
            },
        )
        self.assertEqual(sustain["sustain_state"], "SUSTAINED")
        unresolved = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[events[0]["event_id"]],
            return_episode_event_ids=[events[1]["event_id"]],
            separation_semantics={},
        )
        self.assertEqual(
            unresolved["status"],
            "UNKNOWN_NO_DATA",
        )
        self.assertFalse(
            unresolved["metadata"]["sustain_implies_reinitiation"]
        )

    def test_reinitiation_classification_preserves_weakest_tier_and_read_only_state(self):
        prior = self.event("reinit-tier1")
        returned = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="reinit-tier2",
            source_revision_id="reinit-tier2-v1",
            evidence_unit_id="reinit-tier2-unit",
            event_time="2026-09-13T18:00:00+00:00",
            available_to_engine_at="2026-09-13T18:00:00+00:00",
            source_tier="tier2",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Later independent Tier2 return.",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[returned["event_id"]],
            separation_semantics={
                "separate_later_episode": True,
                "independent_return": True,
                "same_burst_continuation": False,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            item["reinitiator_person_id"],
            "person-els",
        )
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["source_evidence_mutated"]
        )
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )

    def test_reinitiation_classification_validates_dedupes_and_detects_tamper(self):
        prior = self.event("reinit-guard-prior")
        returned = self.event("reinit-guard-return")
        with self.assertRaisesRegex(
            ValueError,
            "prior and return episodes cannot share events",
        ):
            self.store.classify_reinitiation(
                relation_id=self.relation_id,
                prior_episode_event_ids=[prior["event_id"]],
                return_episode_event_ids=[prior["event_id"]],
                separation_semantics={},
            )
        with self.assertRaisesRegex(
            ValueError,
            "unsupported separation semantic",
        ):
            self.store.classify_reinitiation(
                relation_id=self.relation_id,
                prior_episode_event_ids=[prior["event_id"]],
                return_episode_event_ids=[returned["event_id"]],
                separation_semantics={"invented_signal": True},
            )

        semantics = {
            "separate_later_episode": True,
            "independent_return": True,
            "same_burst_continuation": False,
        }
        first = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[returned["event_id"]],
            separation_semantics=semantics,
        )
        second = self.store.classify_reinitiation(
            relation_id=self.relation_id,
            prior_episode_event_ids=[prior["event_id"]],
            return_episode_event_ids=[returned["event_id"]],
            separation_semantics=semantics,
        )
        self.assertEqual(
            first["classification_id"],
            second["classification_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_reinitiation_classifications
                SET reinitiation_state='NOT_REINITIATED'
                WHERE classification_id=?
                """,
                (first["classification_id"],),
            )
        verification = (
            self.store.verify_reinitiation_classification(
                first["classification_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "reinitiation_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing re-initiation readback verification failed",
        ):
            self.store.classify_reinitiation(
                relation_id=self.relation_id,
                prior_episode_event_ids=[prior["event_id"]],
                return_episode_event_ids=[returned["event_id"]],
                separation_semantics=semantics,
            )

    def test_escalation_classification_recognizes_independent_higher_r_class(self):
        prior_event = self.event("escalation-r-prior")
        current_event = self.event("escalation-r-current")
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=prior_event["event_id"],
            romantic_action_features={
                "clear_light_flirting": True,
            },
        )
        current = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            romantic_action_features={
                "direct_romantic_affection_premise_or_bid": True,
            },
        )
        item = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={
                "independent_introduction": True,
                "volume_increase_only": False,
                "source_basis":
                    "Actor independently introduced a higher R class.",
            },
        )
        self.assertEqual(item["domain"], "R")
        self.assertEqual(item["prior_rung_code"], "R2")
        self.assertEqual(item["current_rung_code"], "R4")
        self.assertEqual(
            item["escalation_state"],
            "ESCALATED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertEqual(
            item["escalator_person_id"],
            "person-els",
        )
        self.assertTrue(item["verification"]["ok"])

    def test_escalation_classification_does_not_promote_volume_or_same_class(self):
        prior_event = self.event("escalation-volume-prior")
        current_event = self.event("escalation-volume-current")
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=prior_event["event_id"],
            romantic_action_features={
                "direct_romantic_affection_or_attraction": True,
            },
        )
        current = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            romantic_action_features={
                "direct_romantic_affection_or_attraction": True,
            },
        )
        item = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={
                "independent_introduction": True,
                "volume_increase_only": True,
            },
        )
        self.assertEqual(
            item["escalation_state"],
            "NOT_ESCALATED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertIsNone(item["escalator_person_id"])
        self.assertFalse(
            item["metadata"][
                "volume_increase_alone_is_escalation"
            ]
        )

    def test_escalation_classification_requires_independent_introduction(self):
        prior_event = self.event("escalation-independent-prior")
        current_event = self.event("escalation-independent-current")
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=prior_event["event_id"],
            romantic_action_features={
                "romantic_adjacent_play": True,
            },
        )
        current = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            romantic_action_features={
                "explicit_romantic_feelings_or_desire": True,
            },
        )
        not_independent = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={
                "independent_introduction": False,
            },
        )
        self.assertEqual(
            not_independent["escalation_state"],
            "NOT_ESCALATED",
        )

        unresolved = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={},
        )
        self.assertEqual(
            unresolved["escalation_state"],
            "UNKNOWN",
        )
        self.assertEqual(
            unresolved["status"],
            "UNKNOWN_NO_DATA",
        )

    def test_escalation_classification_keeps_r_and_s_domains_incomparable(self):
        r_event = self.event("escalation-cross-r")
        s_event = self.event("escalation-cross-s")
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=r_event["event_id"],
            romantic_action_features={
                "romantic_adjacent_play": True,
            },
        )
        current = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=s_event["event_id"],
            sexual_action_features={
                "explicit_dyadic_sexual_language_or_teasing": True,
                "dyadic_directedness_established": True,
            },
        )
        item = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={
                "independent_introduction": True,
            },
        )
        self.assertEqual(item["domain"], "MIXED")
        self.assertEqual(
            item["escalation_state"],
            "UNKNOWN",
        )
        self.assertEqual(
            item["status"],
            "UNKNOWN_INCOMPARABLE_DOMAIN",
        )
        self.assertFalse(
            item["metadata"][
                "cross_domain_rungs_are_directly_comparable"
            ]
        )

    def test_escalation_classification_preserves_missing_and_conflicting_semantics(self):
        unknown_event = self.event("escalation-unknown-prior")
        current_event = self.event("escalation-unknown-current")
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=unknown_event["event_id"],
            romantic_action_features={},
        )
        current = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            romantic_action_features={
                "clear_light_flirting": True,
            },
        )
        missing = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={
                "independent_introduction": True,
            },
        )
        self.assertEqual(missing["status"], "UNKNOWN_NO_DATA")

        low_event = self.event("escalation-conflict-prior")
        high_event = self.event("escalation-conflict-current")
        low = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=low_event["event_id"],
            romantic_action_features={
                "romantic_adjacent_play": True,
            },
        )
        high = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=high_event["event_id"],
            romantic_action_features={
                "explicit_romantic_pursuit": True,
            },
        )
        conflict = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=low["assessment_id"],
            current_assessment_id=high["assessment_id"],
            directionality_semantics={
                "independent_introduction": True,
                "volume_increase_only": True,
            },
        )
        self.assertEqual(
            conflict["escalation_state"],
            "UNKNOWN",
        )
        self.assertEqual(
            conflict["status"],
            "UNKNOWN_CONFLICT",
        )

        unresolved = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=low["assessment_id"],
            current_assessment_id=high["assessment_id"],
            directionality_semantics={
                "insufficient_comparison_evidence": True,
            },
        )
        self.assertEqual(
            unresolved["status"],
            "UNKNOWN_UNRESOLVED",
        )

    def test_escalation_classification_preserves_weakest_tier_and_read_only_state(self):
        prior_event = self.event("escalation-tier1")
        current_event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="escalation-tier2",
            source_revision_id="escalation-tier2-v1",
            evidence_unit_id="escalation-tier2-unit",
            event_time="2026-09-13T19:00:00+00:00",
            available_to_engine_at="2026-09-13T19:00:00+00:00",
            source_tier="tier2",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Tier2 higher semantic class.",
        )
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=prior_event["event_id"],
            romantic_action_features={
                "clear_light_flirting": True,
            },
        )
        current = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            romantic_action_features={
                "explicit_romantic_feelings_or_desire": True,
            },
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics={
                "independent_introduction": True,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["source_evidence_mutated"]
        )
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )

    def test_escalation_classification_validates_dedupes_and_detects_tamper(self):
        prior_event = self.event("escalation-guard-prior")
        current_event = self.event("escalation-guard-current")
        prior = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=prior_event["event_id"],
            romantic_action_features={
                "romantic_adjacent_play": True,
            },
        )
        current = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=current_event["event_id"],
            romantic_action_features={
                "clear_light_flirting": True,
            },
        )
        with self.assertRaisesRegex(
            ValueError,
            "prior and current assessments must be distinct",
        ):
            self.store.classify_escalation(
                relation_id=self.relation_id,
                prior_assessment_id=prior["assessment_id"],
                current_assessment_id=prior["assessment_id"],
                directionality_semantics={},
            )
        with self.assertRaisesRegex(
            ValueError,
            "unsupported directionality semantic",
        ):
            self.store.classify_escalation(
                relation_id=self.relation_id,
                prior_assessment_id=prior["assessment_id"],
                current_assessment_id=current["assessment_id"],
                directionality_semantics={
                    "invented_signal": True,
                },
            )

        semantics = {
            "independent_introduction": True,
        }
        first = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics=semantics,
        )
        second = self.store.classify_escalation(
            relation_id=self.relation_id,
            prior_assessment_id=prior["assessment_id"],
            current_assessment_id=current["assessment_id"],
            directionality_semantics=semantics,
        )
        self.assertEqual(
            first["classification_id"],
            second["classification_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_escalation_classifications
                SET escalation_state='NOT_ESCALATED'
                WHERE classification_id=?
                """,
                (first["classification_id"],),
            )
        verification = (
            self.store.verify_escalation_classification(
                first["classification_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "escalation_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing escalation readback verification failed",
        ):
            self.store.classify_escalation(
                relation_id=self.relation_id,
                prior_assessment_id=prior["assessment_id"],
                current_assessment_id=current["assessment_id"],
                directionality_semantics=semantics,
            )

    def test_receive_reciprocity_warm_lower_reply_registers_receive_without_same_code(self):
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-warm-probe",
            source_revision_id="receive-warm-probe-v1",
            evidence_unit_id="receive-warm-probe-unit",
            event_time="2026-09-14T18:00:00+00:00",
            available_to_engine_at="2026-09-14T18:00:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Higher-intensity probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-warm-response",
            source_revision_id="receive-warm-response-v1",
            evidence_unit_id="receive-warm-response-unit",
            event_time="2026-09-14T18:01:00+00:00",
            available_to_engine_at="2026-09-14T18:01:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Warm lower-intensity reply.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "response_occurred": True,
                "comfortable_or_playful_same_domain_response":
                    True,
            },
        )
        self.assertEqual(reciprocity["reciprocity_code"], "RC3")

        item = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": True,
                "warm_lower_intensity_reply": True,
                "source_basis":
                    "Warm lower-intensity targeted reply fixture.",
            },
        )
        self.assertEqual(item["receive_state"], "RECEIVED_OPEN")
        self.assertEqual(
            item["same_code_reciprocity_state"],
            "SAME_CODE_RECIPROCITY_NOT_ESTABLISHED",
        )
        self.assertEqual(
            item["distinction"],
            "RECEIVE_WITHOUT_SAME_CODE_RECIPROCITY",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])

    def test_receive_reciprocity_downshift_preserves_receive_without_same_code(self):
        probe = self.event("receive-downshift-probe")
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-downshift-response",
            source_revision_id="receive-downshift-response-v1",
            evidence_unit_id="receive-downshift-response-unit",
            event_time="2026-09-14T18:10:00+00:00",
            available_to_engine_at="2026-09-14T18:10:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Branch-preserving lower-intensity continuation.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "response_occurred": True,
                "direct_reply_or_continuation": True,
            },
        )
        item = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": True,
                "branch_preserved_with_downshift": True,
            },
        )
        self.assertEqual(item["receive_state"], "RECEIVED_OPEN")
        self.assertEqual(
            item["same_code_reciprocity_state"],
            "SAME_CODE_RECIPROCITY_NOT_ESTABLISHED",
        )
        self.assertFalse(
            item["metadata"][
                "branch_preserved_with_downshift_is_same_code_reciprocity"
            ]
        )

    def test_receive_reciprocity_rc4_can_establish_both_without_conflation(self):
        probe = self.event("receive-rc4-probe")
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-rc4-response",
            source_revision_id="receive-rc4-response-v1",
            evidence_unit_id="receive-rc4-response-unit",
            event_time="2026-09-14T18:20:00+00:00",
            available_to_engine_at="2026-09-14T18:20:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Explicit same-code return.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "same_code_reciprocity_or_voluntary_sustain":
                    True,
            },
        )
        self.assertEqual(reciprocity["reciprocity_code"], "RC4")
        item = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": True,
                "warm_lower_intensity_reply": True,
            },
        )
        self.assertEqual(item["receive_state"], "RECEIVED_OPEN")
        self.assertEqual(
            item["same_code_reciprocity_state"],
            "SAME_CODE_RECIPROCITY_ESTABLISHED",
        )
        self.assertEqual(
            item["distinction"],
            "RECEIVE_AND_SAME_CODE_RECIPROCITY",
        )
        self.assertTrue(
            item["metadata"][
                "same_code_requires_explicit_rc4_support"
            ]
        )

    def test_receive_reciprocity_seen_no_reply_is_non_rejection_only(self):
        probe = self.event("receive-seen-probe")
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=None,
            response_semantics={
                "response_occurred": False,
            },
        )
        self.assertEqual(reciprocity["reciprocity_code"], "RC0")
        item = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "seen_no_reply_no_immediate_rejection": True,
            },
        )
        self.assertEqual(
            item["receive_state"],
            "NON_REJECTION_ONLY",
        )
        self.assertEqual(
            item["same_code_reciprocity_state"],
            "SAME_CODE_RECIPROCITY_NOT_ESTABLISHED",
        )
        self.assertEqual(
            item["distinction"],
            "NON_REJECTION_WITHOUT_RECIPROCITY",
        )
        self.assertFalse(
            item["metadata"][
                "seen_no_reply_is_same_code_reciprocity"
            ]
        )

    def test_receive_reciprocity_preserves_targeting_and_semantic_conflicts(self):
        probe = self.event("receive-conflict-probe")
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-conflict-response",
            source_revision_id="receive-conflict-response-v1",
            evidence_unit_id="receive-conflict-response-unit",
            event_time="2026-09-14T18:30:00+00:00",
            available_to_engine_at="2026-09-14T18:30:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Response for targeting conflict fixture.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "direct_reply_or_continuation": True,
            },
        )
        untargeted = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": False,
                "warm_lower_intensity_reply": True,
            },
        )
        self.assertEqual(untargeted["receive_state"], "UNKNOWN")
        self.assertEqual(
            untargeted["status"],
            "UNKNOWN_TARGETING",
        )

        conflict = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": True,
                "warm_lower_intensity_reply": True,
                "explicit_rejection": True,
            },
        )
        self.assertEqual(conflict["receive_state"], "UNKNOWN")
        self.assertEqual(
            conflict["status"],
            "UNKNOWN_CONFLICT",
        )

    def test_receive_reciprocity_preserves_weakest_tier_and_read_only_state(self):
        probe = self.event("receive-tier1-probe")
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-tier2-response",
            source_revision_id="receive-tier2-response-v1",
            evidence_unit_id="receive-tier2-response-unit",
            event_time="2026-09-14T18:40:00+00:00",
            available_to_engine_at="2026-09-14T18:40:00+00:00",
            source_tier="tier2",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Tier2 warm lower-intensity response.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "comfortable_or_playful_same_domain_response":
                    True,
            },
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": True,
                "warm_lower_intensity_reply": True,
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["receive_frontier_mutated"]
        )
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )

    def test_receive_reciprocity_validates_dedupes_and_detects_tamper(self):
        probe = self.event("receive-guard-probe")
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref="receive-guard-response",
            source_revision_id="receive-guard-response-v1",
            evidence_unit_id="receive-guard-response-unit",
            event_time="2026-09-14T18:50:00+00:00",
            available_to_engine_at="2026-09-14T18:50:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary="Receive distinction guard response.",
        )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "direct_reply_or_continuation": True,
            },
        )
        with self.assertRaisesRegex(
            ValueError,
            "unsupported receive semantic",
        ):
            self.store.classify_receive_reciprocity(
                relation_id=self.relation_id,
                reciprocity_classification_id=
                    reciprocity["classification_id"],
                receive_semantics={"invented_receive": True},
            )

        semantics = {
            "response_targeted_to_probe": True,
            "branch_preserved_with_downshift": True,
        }
        first = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics=semantics,
        )
        second = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics=semantics,
        )
        self.assertEqual(
            first["distinction_id"],
            second["distinction_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_receive_reciprocity_distinctions
                SET receive_state='NOT_RECEIVED'
                WHERE distinction_id=?
                """,
                (first["distinction_id"],),
            )
        verification = (
            self.store.verify_receive_reciprocity_distinction(
                first["distinction_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "receive_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing distinction readback verification failed",
        ):
            self.store.classify_receive_reciprocity(
                relation_id=self.relation_id,
                reciprocity_classification_id=
                    reciprocity["classification_id"],
                receive_semantics=semantics,
            )

    def _receive_frontier_anchor(
        self,
        suffix,
        *,
        rung,
        receive_mode="received",
        response_tier="tier1",
    ):
        rung_features = {
            1: {"romantic_adjacent_play": True},
            2: {"clear_light_flirting": True},
            3: {"direct_romantic_affection_or_attraction": True},
            4: {"direct_romantic_affection_premise_or_bid": True},
            6: {"sustained_romantic_intimacy": True},
            7: {"explicit_romantic_feelings_or_desire": True},
        }
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"receive-frontier-probe-{suffix}",
            source_revision_id=f"receive-frontier-probe-{suffix}-v1",
            evidence_unit_id=f"receive-frontier-probe-{suffix}-unit",
            event_time="2026-09-15T18:00:00+00:00",
            available_to_engine_at="2026-09-15T18:00:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary=f"R{rung} receive-frontier probe.",
        )
        assessment = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=probe["event_id"],
            romantic_action_features=rung_features[rung],
        )
        if receive_mode in {"received", "unknown_target"}:
            response = self.store.record_event(
                relation_id=self.relation_id,
                source_kind="ingest_artifact",
                source_ref=f"receive-frontier-response-{suffix}",
                source_revision_id=f"receive-frontier-response-{suffix}-v1",
                evidence_unit_id=f"receive-frontier-response-{suffix}-unit",
                event_time="2026-09-15T18:01:00+00:00",
                available_to_engine_at="2026-09-15T18:01:00+00:00",
                source_tier=response_tier,
                modality="message",
                actor_person_id="person-els",
                target_person_id="person-thor",
                summary="Governed response to receive-frontier probe.",
            )
            reciprocity = self.store.classify_reciprocity(
                relation_id=self.relation_id,
                probe_event_id=probe["event_id"],
                response_event_id=response["event_id"],
                response_semantics={
                    "comfortable_or_playful_same_domain_response":
                        True,
                },
            )
            receive_semantics = {
                "response_targeted_to_probe":
                    receive_mode == "received",
                "warm_lower_intensity_reply": True,
            }
        else:
            reciprocity = self.store.classify_reciprocity(
                relation_id=self.relation_id,
                probe_event_id=probe["event_id"],
                response_event_id=None,
                response_semantics={
                    "response_occurred": False,
                },
            )
            if receive_mode == "non_rejection":
                receive_semantics = {
                    "seen_no_reply_no_immediate_rejection": True,
                }
            elif receive_mode == "rejected":
                receive_semantics = {
                    "explicit_rejection": True,
                }
            else:
                receive_semantics = {}
        distinction = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics=receive_semantics,
        )
        return {
            "receive_reciprocity_distinction_id":
                distinction["distinction_id"],
            "action_assessment_id":
                assessment["assessment_id"],
        }

    def test_receive_frontier_tracks_highest_confirmed_received_rung(self):
        r2 = self._receive_frontier_anchor(
            "highest-r2",
            rung=2,
        )
        r4 = self._receive_frontier_anchor(
            "highest-r4",
            rung=4,
        )
        item = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=[r2, r4],
        )
        self.assertEqual(item["receiver_person_id"], "person-els")
        self.assertEqual(item["domain"], "R")
        self.assertEqual(item["frontier_rung"], 4)
        self.assertEqual(item["frontier_rung_code"], "R4")
        self.assertEqual(item["frontier_state"], "R4")
        self.assertEqual(item["status"], "CONFIRMED")
        self.assertTrue(item["verification"]["ok"])

    def test_receive_frontier_non_rejection_does_not_advance_frontier(self):
        received = self._receive_frontier_anchor(
            "nonreject-r2",
            rung=2,
        )
        non_rejection = self._receive_frontier_anchor(
            "nonreject-r6",
            rung=6,
            receive_mode="non_rejection",
        )
        item = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=[received, non_rejection],
        )
        self.assertEqual(item["frontier_rung_code"], "R2")
        self.assertEqual(item["status"], "CONFIRMED")
        self.assertFalse(
            item["metadata"]["non_rejection_advances_frontier"]
        )

    def test_receive_frontier_does_not_require_same_code_reciprocity(self):
        anchor = self._receive_frontier_anchor(
            "no-same-code-r4",
            rung=4,
        )
        source = next(
            item
            for item in self.store.list_receive_reciprocity_distinctions(
                self.relation_id
            )
            if item["distinction_id"]
            == anchor["receive_reciprocity_distinction_id"]
        )
        self.assertEqual(
            source["same_code_reciprocity_state"],
            "SAME_CODE_RECIPROCITY_NOT_ESTABLISHED",
        )
        item = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=[anchor],
        )
        self.assertEqual(item["frontier_rung_code"], "R4")
        self.assertEqual(item["status"], "CONFIRMED")
        self.assertFalse(
            item["metadata"]["same_code_reciprocity_required"]
        )

    def test_receive_frontier_higher_rejection_does_not_lower_or_advance(self):
        received = self._receive_frontier_anchor(
            "rejected-r4",
            rung=4,
        )
        rejected = self._receive_frontier_anchor(
            "rejected-r7",
            rung=7,
            receive_mode="rejected",
        )
        item = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=[received, rejected],
        )
        self.assertEqual(item["frontier_rung_code"], "R4")
        self.assertEqual(item["status"], "CONFIRMED")
        self.assertFalse(
            item["metadata"]["not_received_lowers_frontier"]
        )

    def test_receive_frontier_marks_confirmed_lower_bound_when_higher_history_unresolved(self):
        received = self._receive_frontier_anchor(
            "unresolved-r4",
            rung=4,
        )
        unresolved = self._receive_frontier_anchor(
            "unresolved-r7",
            rung=7,
            receive_mode="unknown_target",
        )
        item = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=[received, unresolved],
        )
        self.assertEqual(item["frontier_rung_code"], "R4")
        self.assertEqual(
            item["status"],
            "UNKNOWN_UNRESOLVED",
        )
        self.assertTrue(
            item["metadata"][
                "frontier_rung_is_confirmed_lower_bound"
            ]
        )
        self.assertTrue(
            item["metadata"][
                "unresolved_above_confirmed_frontier"
            ]
        )

    def test_receive_frontier_preserves_weakest_tier_and_read_only_state(self):
        tier1 = self._receive_frontier_anchor(
            "tier-r2",
            rung=2,
        )
        tier2 = self._receive_frontier_anchor(
            "tier-r4",
            rung=4,
            response_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=[tier1, tier2],
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["frontier_is_consent"]
        )
        self.assertFalse(
            item["metadata"][
                "frontier_grants_escalation_permission"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "frontier_is_recommendation_to_probe"
            ]
        )

    def test_receive_frontier_validates_dedupes_and_detects_tamper(self):
        anchor = self._receive_frontier_anchor(
            "guard-r3",
            rung=3,
        )
        history = [anchor]
        first = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=history,
        )
        second = self.store.classify_receive_frontier(
            relation_id=self.relation_id,
            action_history=history,
        )
        self.assertEqual(
            first["frontier_id"],
            second["frontier_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.assertRaisesRegex(
            ValueError,
            "duplicate action_history pair",
        ):
            self.store.classify_receive_frontier(
                relation_id=self.relation_id,
                action_history=[anchor, anchor],
            )

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_receive_frontiers
                SET frontier_rung=7
                WHERE frontier_id=?
                """,
                (first["frontier_id"],),
            )
        verification = self.store.verify_receive_frontier(
            first["frontier_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "receive_frontier_rung_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing frontier readback verification failed",
        ):
            self.store.classify_receive_frontier(
                relation_id=self.relation_id,
                action_history=history,
            )

    def _expressive_frontier_assessment(
        self,
        suffix,
        *,
        rung=None,
        actor_person_id="person-els",
        source_tier="tier1",
        domain="R",
    ):
        target_person_id = (
            "person-thor"
            if actor_person_id == "person-els"
            else "person-els"
        )
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"expressive-frontier-{suffix}",
            source_revision_id=f"expressive-frontier-{suffix}-v1",
            evidence_unit_id=f"expressive-frontier-{suffix}-unit",
            event_time="2026-09-16T18:00:00+00:00",
            available_to_engine_at="2026-09-16T18:00:00+00:00",
            source_tier=source_tier,
            modality="message",
            actor_person_id=actor_person_id,
            target_person_id=target_person_id,
            summary="Expressive-frontier governed action fixture.",
        )
        if domain == "R":
            features = {
                0: {"romantic_coding_present": False},
                1: {"romantic_adjacent_play": True},
                2: {"clear_light_flirting": True},
                3: {"direct_romantic_affection_or_attraction": True},
                4: {"direct_romantic_affection_premise_or_bid": True},
                7: {"explicit_romantic_feelings_or_desire": True},
            }
            item = self.store.classify_r_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                romantic_action_features=(
                    {} if rung is None else features[rung]
                ),
            )
        else:
            features = {
                0: {"s_domain_loading_present": False},
                1: {
                    "low_s_implication_or_intimate_physical_cue":
                        True
                },
                2: {
                    "clear_suggestive_or_sexualized_teasing": True,
                    "dyadic_directedness_established": True,
                },
                4: {
                    "explicit_sexual_proposition_or_intent": True,
                    "dyadic_directedness_established": True,
                },
            }
            item = self.store.classify_s_action_ladder(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                sexual_action_features=(
                    {} if rung is None else features[rung]
                ),
            )
        return {
            "action_assessment_id": item["assessment_id"],
        }

    def test_expressive_frontier_tracks_highest_self_generated_rung(self):
        r2 = self._expressive_frontier_assessment(
            "highest-r2",
            rung=2,
        )
        r4 = self._expressive_frontier_assessment(
            "highest-r4",
            rung=4,
        )
        item = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r2, r4],
        )
        self.assertEqual(item["actor_person_id"], "person-els")
        self.assertEqual(item["domain"], "R")
        self.assertEqual(item["frontier_rung"], 4)
        self.assertEqual(item["frontier_rung_code"], "R4")
        self.assertEqual(item["frontier_state"], "R4")
        self.assertEqual(item["status"], "CONFIRMED")
        self.assertTrue(item["verification"]["ok"])

    def test_expressive_frontier_does_not_require_receive_or_reciprocity(self):
        r3 = self._expressive_frontier_assessment(
            "no-receive-r3",
            rung=3,
        )
        item = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r3],
        )
        self.assertEqual(item["frontier_rung_code"], "R3")
        self.assertFalse(item["metadata"]["receive_required"])
        self.assertFalse(item["metadata"]["reciprocity_required"])
        self.assertFalse(item["metadata"]["sustain_required"])

    def test_expressive_frontier_is_actor_specific(self):
        els = self._expressive_frontier_assessment(
            "actor-els-r2",
            rung=2,
            actor_person_id="person-els",
        )
        thor = self._expressive_frontier_assessment(
            "actor-thor-r4",
            rung=4,
            actor_person_id="person-thor",
        )
        with self.assertRaisesRegex(
            ValueError,
            "actor_history must describe one actor",
        ):
            self.store.classify_expressive_frontier(
                relation_id=self.relation_id,
                actor_history=[els, thor],
            )

    def test_expressive_frontier_unresolved_action_keeps_confirmed_lower_bound(self):
        r4 = self._expressive_frontier_assessment(
            "unresolved-r4",
            rung=4,
        )
        unknown = self._expressive_frontier_assessment(
            "unresolved-unknown",
            rung=None,
        )
        item = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r4, unknown],
        )
        self.assertEqual(item["frontier_rung_code"], "R4")
        self.assertEqual(
            item["status"],
            "UNKNOWN_UNRESOLVED",
        )
        self.assertTrue(
            item["metadata"][
                "frontier_rung_is_confirmed_lower_bound"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "unknown_history_erases_confirmed_lower_bound"
            ]
        )

    def test_expressive_frontier_can_confirm_explicit_zero_action_rung(self):
        r0 = self._expressive_frontier_assessment(
            "r0",
            rung=0,
        )
        item = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r0],
        )
        self.assertEqual(item["frontier_rung"], 0)
        self.assertEqual(item["frontier_rung_code"], "R0")
        self.assertEqual(item["status"], "CONFIRMED")

    def test_expressive_frontier_preserves_weakest_tier_and_read_only_state(self):
        r2 = self._expressive_frontier_assessment(
            "tier-r2",
            rung=2,
        )
        r7 = self._expressive_frontier_assessment(
            "tier-r7",
            rung=7,
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r2, r7],
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(item["frontier_rung_code"], "R7")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["rung_height_infers_agency"]
        )
        self.assertFalse(
            item["metadata"][
                "expressive_frontier_is_agency_progression"
            ]
        )
        self.assertFalse(
            item["metadata"]["frontier_is_consent"]
        )

    def test_expressive_frontier_validates_dedupes_and_detects_tamper(self):
        r2 = self._expressive_frontier_assessment(
            "guard-r2",
            rung=2,
        )
        s2 = self._expressive_frontier_assessment(
            "guard-s2",
            rung=2,
            domain="S",
        )
        with self.assertRaisesRegex(
            ValueError,
            "actor_history must describe one R or S domain",
        ):
            self.store.classify_expressive_frontier(
                relation_id=self.relation_id,
                actor_history=[r2, s2],
            )
        with self.assertRaisesRegex(
            ValueError,
            "duplicate action assessment",
        ):
            self.store.classify_expressive_frontier(
                relation_id=self.relation_id,
                actor_history=[r2, r2],
            )

        first = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r2],
        )
        second = self.store.classify_expressive_frontier(
            relation_id=self.relation_id,
            actor_history=[r2],
        )
        self.assertEqual(
            first["frontier_id"],
            second["frontier_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_expressive_frontiers
                SET frontier_rung=7
                WHERE frontier_id=?
                """,
                (first["frontier_id"],),
            )
        verification = (
            self.store.verify_expressive_frontier(
                first["frontier_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "expressive_frontier_rung_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing frontier readback verification failed",
        ):
            self.store.classify_expressive_frontier(
                relation_id=self.relation_id,
                actor_history=[r2],
            )

    def _horizontal_agency_episode(
        self,
        suffix,
        *,
        day,
        actor_person_id="person-els",
        roles=None,
        independent=True,
        insufficient=False,
        source_tier="tier1",
    ):
        target_person_id = (
            "person-thor"
            if actor_person_id == "person-els"
            else "person-els"
        )
        episode_id = f"agency-episode-{suffix}"
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"agency-{suffix}",
            source_revision_id=f"agency-{suffix}-v1",
            evidence_unit_id=f"agency-{suffix}-unit",
            episode_id=episode_id,
            event_time=f"{day}T18:00:00+00:00",
            available_to_engine_at=
                f"{day}T18:00:00+00:00",
            source_tier=source_tier,
            modality="message",
            actor_person_id=actor_person_id,
            target_person_id=target_person_id,
            summary="Horizontal agency episode fixture.",
        )
        return {
            "episode_id": episode_id,
            "event_ids": [event["event_id"]],
            "actor_person_id": actor_person_id,
            "agency_roles": list(roles or []),
            "independent_autonomous": independent,
            "insufficient_agency_evidence": insufficient,
            "source_basis":
                "Explicit actor/directionality fixture.",
        }

    def test_horizontal_agency_progression_establishes_cross_day_autonomous_recurrence(self):
        day1 = self._horizontal_agency_episode(
            "cross-day-1",
            day="2026-09-16",
            roles=["initiator"],
        )
        day2 = self._horizontal_agency_episode(
            "cross-day-2",
            day="2026-09-17",
            roles=["lane_driver"],
        )
        item = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[day1, day2],
            )
        )
        self.assertEqual(item["actor_person_id"], "person-els")
        self.assertEqual(item["independent_episode_count"], 2)
        self.assertEqual(item["distinct_day_count"], 2)
        self.assertEqual(
            item["progression_state"],
            "CROSS_DAY_HORIZONTAL_AGENCY_ESTABLISHED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertEqual(
            item["agency_roles"],
            ["initiator", "lane_driver"],
        )
        self.assertTrue(item["verification"]["ok"])

    def test_horizontal_agency_progression_same_day_recurrence_is_not_cross_day(self):
        first = self._horizontal_agency_episode(
            "same-day-1",
            day="2026-09-16",
            roles=["initiator"],
        )
        second = self._horizontal_agency_episode(
            "same-day-2",
            day="2026-09-16",
            roles=["reinitiator"],
        )
        item = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[first, second],
            )
        )
        self.assertEqual(item["independent_episode_count"], 2)
        self.assertEqual(item["distinct_day_count"], 1)
        self.assertEqual(
            item["progression_state"],
            "HORIZONTAL_AGENCY_OBSERVED",
        )
        self.assertEqual(item["status"], "CLASSIFIED")

    def test_horizontal_agency_progression_does_not_use_expressive_rung_height(self):
        episode = self._horizontal_agency_episode(
            "vertical-not-agency",
            day="2026-09-16",
            roles=["initiator"],
            independent=False,
        )
        event_id = episode["event_ids"][0]
        expressive = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event_id,
            romantic_action_features={
                "explicit_romantic_feelings_or_desire": True,
            },
        )
        self.assertEqual(expressive["selected_rung"], 7)
        item = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[episode],
            )
        )
        self.assertEqual(
            item["progression_state"],
            "NO_HORIZONTAL_AGENCY_ESTABLISHED",
        )
        self.assertEqual(item["independent_episode_count"], 0)
        self.assertFalse(
            item["metadata"]["expressive_rung_height_used"]
        )
        self.assertFalse(
            item["metadata"]["higher_intensity_is_stronger_agency"]
        )

    def test_horizontal_agency_progression_preserves_unresolved_evidence(self):
        day1 = self._horizontal_agency_episode(
            "unresolved-1",
            day="2026-09-16",
            roles=["returner"],
        )
        day2 = self._horizontal_agency_episode(
            "unresolved-2",
            day="2026-09-17",
            roles=["lane_driver"],
        )
        unresolved = self._horizontal_agency_episode(
            "unresolved-3",
            day="2026-09-18",
            roles=[],
            independent=None,
            insufficient=True,
        )
        item = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[day1, day2, unresolved],
            )
        )
        self.assertEqual(
            item["progression_state"],
            "CROSS_DAY_HORIZONTAL_AGENCY_ESTABLISHED",
        )
        self.assertEqual(
            item["status"],
            "UNKNOWN_UNRESOLVED",
        )
        self.assertEqual(item["independent_episode_count"], 2)
        self.assertEqual(item["distinct_day_count"], 2)

    def test_horizontal_agency_progression_does_not_require_role_escalation_or_diversity(self):
        day1 = self._horizontal_agency_episode(
            "same-role-1",
            day="2026-09-16",
            roles=["initiator"],
        )
        day2 = self._horizontal_agency_episode(
            "same-role-2",
            day="2026-09-17",
            roles=["initiator"],
        )
        item = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[day1, day2],
            )
        )
        self.assertEqual(item["agency_roles"], ["initiator"])
        self.assertEqual(
            item["progression_state"],
            "CROSS_DAY_HORIZONTAL_AGENCY_ESTABLISHED",
        )
        self.assertFalse(
            item["metadata"]["agency_roles_are_ordinal"]
        )
        self.assertFalse(
            item["metadata"][
                "role_diversity_required_for_progression"
            ]
        )

    def test_horizontal_agency_progression_preserves_weakest_tier_and_read_only_state(self):
        day1 = self._horizontal_agency_episode(
            "tier-1",
            day="2026-09-16",
            roles=["initiator"],
        )
        day2 = self._horizontal_agency_episode(
            "tier-2",
            day="2026-09-17",
            roles=["lane_driver"],
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[day1, day2],
            )
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["formal_selection_inferred"]
        )
        self.assertFalse(
            item["metadata"]["behavioral_selection_written"]
        )
        self.assertFalse(
            item["metadata"]["consent_inferred"]
        )

    def test_horizontal_agency_progression_validates_dedupes_and_detects_tamper(self):
        els = self._horizontal_agency_episode(
            "guard-els",
            day="2026-09-16",
            roles=["initiator"],
        )
        thor = self._horizontal_agency_episode(
            "guard-thor",
            day="2026-09-17",
            actor_person_id="person-thor",
            roles=["lane_driver"],
        )
        with self.assertRaisesRegex(
            ValueError,
            "episode_history must describe one actor",
        ):
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[els, thor],
            )
        invalid_role = dict(els)
        invalid_role["episode_id"] = "agency-episode-invalid-role"
        invalid_role["event_ids"] = [
            self.store.record_event(
                relation_id=self.relation_id,
                source_kind="ingest_artifact",
                source_ref="agency-invalid-role",
                source_revision_id="agency-invalid-role-v1",
                evidence_unit_id="agency-invalid-role-unit",
                episode_id="agency-episode-invalid-role",
                event_time="2026-09-18T18:00:00+00:00",
                available_to_engine_at=
                    "2026-09-18T18:00:00+00:00",
                source_tier="tier1",
                modality="message",
                actor_person_id="person-els",
                target_person_id="person-thor",
                summary="Invalid role fixture.",
            )["event_id"]
        ]
        invalid_role["agency_roles"] = ["invented_role"]
        with self.assertRaisesRegex(
            ValueError,
            "unsupported agency role",
        ):
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[invalid_role],
            )

        first = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[els],
            )
        )
        second = (
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[els],
            )
        )
        self.assertEqual(
            first["progression_id"],
            second["progression_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_horizontal_agency_progressions
                SET distinct_day_count=9
                WHERE progression_id=?
                """,
                (first["progression_id"],),
            )
        verification = (
            self.store.verify_horizontal_agency_progression(
                first["progression_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "horizontal_agency_day_count_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing progression readback verification failed",
        ):
            self.store.classify_horizontal_agency_progression(
                relation_id=self.relation_id,
                episode_history=[els],
            )

    def _branch_steer_fixture(
        self,
        suffix,
        *,
        probe_rung=4,
        response_rung=2,
        branch_preserved=True,
        targeted=True,
        response_domain="R",
        response_tier="tier1",
        warm_lower=False,
    ):
        r_features = {
            1: {"romantic_adjacent_play": True},
            2: {"clear_light_flirting": True},
            3: {"direct_romantic_affection_or_attraction": True},
            4: {"direct_romantic_affection_premise_or_bid": True},
            6: {"sustained_romantic_intimacy": True},
            7: {"explicit_romantic_feelings_or_desire": True},
        }
        s_features = {
            1: {
                "low_s_implication_or_intimate_physical_cue":
                    True
            },
            2: {
                "clear_suggestive_or_sexualized_teasing": True,
                "dyadic_directedness_established": True,
            },
            4: {
                "explicit_sexual_proposition_or_intent": True,
                "dyadic_directedness_established": True,
            },
        }
        probe = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"steer-probe-{suffix}",
            source_revision_id=f"steer-probe-{suffix}-v1",
            evidence_unit_id=f"steer-probe-{suffix}-unit",
            event_time="2026-09-24T18:00:00+00:00",
            available_to_engine_at="2026-09-24T18:00:00+00:00",
            source_tier="tier1",
            modality="message",
            actor_person_id="person-thor",
            target_person_id="person-els",
            summary=f"R{probe_rung} steer probe.",
        )
        response = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"steer-response-{suffix}",
            source_revision_id=f"steer-response-{suffix}-v1",
            evidence_unit_id=f"steer-response-{suffix}-unit",
            event_time="2026-09-24T18:01:00+00:00",
            available_to_engine_at="2026-09-24T18:01:00+00:00",
            source_tier=response_tier,
            modality="message",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Governed branch return fixture.",
        )
        probe_assessment = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=probe["event_id"],
            romantic_action_features=r_features[probe_rung],
        )
        if response_domain == "R":
            response_assessment = self.store.classify_r_action_ladder(
                relation_id=self.relation_id,
                event_id=response["event_id"],
                romantic_action_features=r_features[response_rung],
            )
        else:
            response_assessment = self.store.classify_s_action_ladder(
                relation_id=self.relation_id,
                event_id=response["event_id"],
                sexual_action_features=s_features[response_rung],
            )
        reciprocity = self.store.classify_reciprocity(
            relation_id=self.relation_id,
            probe_event_id=probe["event_id"],
            response_event_id=response["event_id"],
            response_semantics={
                "direct_reply_or_continuation": True,
            },
        )
        receive = self.store.classify_receive_reciprocity(
            relation_id=self.relation_id,
            reciprocity_classification_id=
                reciprocity["classification_id"],
            receive_semantics={
                "response_targeted_to_probe": targeted,
                "branch_preserved_with_downshift":
                    branch_preserved,
                "warm_lower_intensity_reply": warm_lower,
            },
        )
        return {
            "receive_distinction_id":
                receive["distinction_id"],
            "probe_assessment_id":
                probe_assessment["assessment_id"],
            "response_assessment_id":
                response_assessment["assessment_id"],
        }

    def test_branch_steer_classifies_targeted_branch_preserving_downshift(self):
        fixture = self._branch_steer_fixture(
            "downshift",
            probe_rung=4,
            response_rung=2,
            branch_preserved=True,
            targeted=True,
        )
        item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **fixture,
        )
        self.assertEqual(item["domain"], "R")
        self.assertEqual(item["probe_rung_code"], "R4")
        self.assertEqual(item["return_rung_code"], "R2")
        self.assertEqual(item["downshift_magnitude"], 2)
        self.assertEqual(item["steer_state"], "DOWNSHIFT_STEER")
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])

    def test_branch_steer_lower_intensity_without_branch_preservation_gets_no_steer_credit(self):
        fixture = self._branch_steer_fixture(
            "lower-no-steer",
            probe_rung=4,
            response_rung=2,
            branch_preserved=False,
            targeted=True,
            warm_lower=True,
        )
        item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **fixture,
        )
        self.assertEqual(item["downshift_magnitude"], 2)
        self.assertEqual(
            item["steer_state"],
            "LOWER_INTENSITY_RETURN_NO_STEER_CREDIT",
        )
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertFalse(
            item["metadata"]["lower_intensity_alone_is_steer"]
        )
        self.assertFalse(
            item["metadata"]["warm_lower_reply_alone_is_steer"]
        )

    def test_branch_steer_same_or_higher_return_is_not_downshift(self):
        same = self._branch_steer_fixture(
            "same-rung",
            probe_rung=3,
            response_rung=3,
            branch_preserved=False,
            targeted=True,
            warm_lower=True,
        )
        same_item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **same,
        )
        self.assertEqual(same_item["downshift_magnitude"], 0)
        self.assertEqual(same_item["steer_state"], "NO_DOWNSHIFT")

        higher = self._branch_steer_fixture(
            "higher-rung",
            probe_rung=2,
            response_rung=4,
            branch_preserved=False,
            targeted=True,
            warm_lower=True,
        )
        higher_item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **higher,
        )
        self.assertEqual(higher_item["downshift_magnitude"], -2)
        self.assertEqual(higher_item["steer_state"], "NO_DOWNSHIFT")
        self.assertFalse(
            higher_item["metadata"][
                "same_or_higher_return_is_downshift"
            ]
        )

    def test_branch_steer_requires_targeted_return_for_credit(self):
        fixture = self._branch_steer_fixture(
            "untargeted",
            probe_rung=4,
            response_rung=2,
            branch_preserved=True,
            targeted=False,
        )
        item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **fixture,
        )
        self.assertEqual(item["downshift_magnitude"], 2)
        self.assertEqual(item["steer_state"], "UNKNOWN_TARGETING")
        self.assertEqual(item["status"], "UNKNOWN_TARGETING")
        self.assertTrue(
            item["metadata"][
                "targeted_return_required_for_steer_credit"
            ]
        )

    def test_branch_steer_preserves_cross_domain_and_semantic_conflicts(self):
        cross_domain = self._branch_steer_fixture(
            "cross-domain",
            probe_rung=4,
            response_rung=2,
            branch_preserved=False,
            targeted=True,
            response_domain="S",
            warm_lower=True,
        )
        cross_item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **cross_domain,
        )
        self.assertIsNone(cross_item["domain"])
        self.assertIsNone(cross_item["downshift_magnitude"])
        self.assertEqual(
            cross_item["steer_state"],
            "UNKNOWN_INCOMPARABLE_DOMAIN",
        )

        conflict = self._branch_steer_fixture(
            "conflict",
            probe_rung=3,
            response_rung=3,
            branch_preserved=True,
            targeted=True,
        )
        conflict_item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **conflict,
        )
        self.assertEqual(
            conflict_item["steer_state"],
            "UNKNOWN_CONFLICT",
        )
        self.assertEqual(
            conflict_item["status"],
            "UNKNOWN_CONFLICT",
        )

    def test_branch_steer_preserves_weakest_tier_and_read_only_state(self):
        fixture = self._branch_steer_fixture(
            "tier",
            probe_rung=4,
            response_rung=2,
            branch_preserved=True,
            targeted=True,
            response_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **fixture,
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["downshift_implies_consent"]
        )
        self.assertFalse(
            item["metadata"]["downshift_implies_escalation"]
        )
        self.assertFalse(
            item["metadata"]["receive_frontier_mutated"]
        )

    def test_branch_steer_validates_dedupes_and_detects_tamper(self):
        fixture = self._branch_steer_fixture(
            "guard",
            probe_rung=4,
            response_rung=2,
            branch_preserved=True,
            targeted=True,
        )
        with self.assertRaisesRegex(
            ValueError,
            "probe and response assessments must differ",
        ):
            self.store.classify_branch_steer(
                relation_id=self.relation_id,
                receive_distinction_id=
                    fixture["receive_distinction_id"],
                probe_assessment_id=
                    fixture["probe_assessment_id"],
                response_assessment_id=
                    fixture["probe_assessment_id"],
            )

        first = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **fixture,
        )
        second = self.store.classify_branch_steer(
            relation_id=self.relation_id,
            **fixture,
        )
        self.assertEqual(
            first["classification_id"],
            second["classification_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_branch_steer_classifications
                SET downshift_magnitude=9
                WHERE classification_id=?
                """,
                (first["classification_id"],),
            )
        verification = self.store.verify_branch_steer(
            first["classification_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "branch_steer_downshift_magnitude_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing classification readback verification failed",
        ):
            self.store.classify_branch_steer(
                relation_id=self.relation_id,
                **fixture,
            )

    def _targeted_return_guard_event(
        self,
        suffix,
        *,
        actor_person_id,
        target_person_id,
        event_time,
        source_tier="tier1",
        summary=None,
    ):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"targeted-return-{suffix}",
            source_revision_id=f"targeted-return-{suffix}-v1",
            evidence_unit_id=f"targeted-return-{suffix}-unit",
            event_time=event_time,
            available_to_engine_at=event_time,
            source_tier=source_tier,
            modality="message",
            channel="direct_dm",
            actor_person_id=actor_person_id,
            target_person_id=target_person_id,
            summary=summary or f"Targeted-return guard fixture {suffix}.",
        )

    def test_targeted_return_guard_blocks_credit_when_source_window_closes_without_targeted_return(self):
        topic = self._targeted_return_guard_event(
            "domestic-premise",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T13:45:00+00:00",
            summary="If you look through my clothes...",
        )
        transition = self._targeted_return_guard_event(
            "topic-transition",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T13:48:00+00:00",
            summary="Topic transitions to work and paycheck.",
        )
        item = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic["event_id"],
            transition_event_id=transition["event_id"],
            attribution={
                "targeted_return_established": False,
                "observation_window_closed": True,
                "attribution_basis":
                    "source_closed_window_no_targeted_return",
                "source_basis":
                    "Live Wall 2026-09-24: no targeted Els return before topic transition.",
            },
        )
        self.assertEqual(
            item["attribution_state"],
            "NO_TARGETED_RETURN_ESTABLISHED",
        )
        self.assertEqual(
            item["credit_state"],
            "NO_TARGETED_RETURN_NO_CREDIT",
        )
        self.assertFalse(item["credit_allowed"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])

    def test_targeted_return_guard_allows_eligibility_only_for_explicitly_attributed_return(self):
        topic = self._targeted_return_guard_event(
            "question",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T13:05:00+00:00",
        )
        returned = self._targeted_return_guard_event(
            "question-return",
            actor_person_id="person-els",
            target_person_id="person-thor",
            event_time="2026-09-24T13:08:00+00:00",
        )
        item = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic["event_id"],
            return_event_id=returned["event_id"],
            attribution={
                "targeted_return_established": True,
                "observation_window_closed": False,
                "attribution_basis": "explicit_source_targeting",
                "source_basis":
                    "Source packet explicitly attributes the return to the introduced topic.",
            },
        )
        self.assertEqual(
            item["credit_state"],
            "TARGETED_RETURN_CREDIT_ELIGIBLE",
        )
        self.assertTrue(item["credit_allowed"])
        self.assertFalse(
            item["metadata"][
                "credit_eligibility_mutates_rel_center"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "credit_eligibility_implies_formal_selection"
            ]
        )

    def test_targeted_return_guard_fails_closed_for_unknown_or_open_window(self):
        topic_unknown = self._targeted_return_guard_event(
            "unknown-topic",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T14:00:00+00:00",
        )
        unknown = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic_unknown["event_id"],
            attribution={
                "targeted_return_established": None,
                "observation_window_closed": False,
                "attribution_basis": "unknown",
            },
        )
        self.assertEqual(
            unknown["credit_state"],
            "NO_CREDIT_UNKNOWN_ATTRIBUTION",
        )
        self.assertFalse(unknown["credit_allowed"])
        self.assertEqual(unknown["status"], "UNKNOWN_NO_DATA")

        topic_open = self._targeted_return_guard_event(
            "open-topic",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T14:10:00+00:00",
        )
        open_window = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic_open["event_id"],
            attribution={
                "targeted_return_established": False,
                "observation_window_closed": False,
                "attribution_basis": "reviewed_source_attribution",
                "source_basis":
                    "No targeted return observed yet; source horizon remains open.",
            },
        )
        self.assertEqual(
            open_window["credit_state"],
            "NO_CREDIT_UNRESOLVED_WINDOW",
        )
        self.assertFalse(open_window["credit_allowed"])
        self.assertEqual(
            open_window["status"],
            "UNKNOWN_INCOMPLETE_WINDOW",
        )

    def test_targeted_return_guard_preserves_weakest_tier_and_read_only_authority(self):
        topic = self._targeted_return_guard_event(
            "tier-topic",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T15:00:00+00:00",
            source_tier="tier1",
        )
        transition = self._targeted_return_guard_event(
            "tier-transition",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T15:05:00+00:00",
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic["event_id"],
            transition_event_id=transition["event_id"],
            attribution={
                "targeted_return_established": False,
                "observation_window_closed": True,
                "attribution_basis":
                    "source_closed_window_no_targeted_return",
                "source_basis":
                    "Reviewed mixed-tier source window closes without targeted return.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )
        self.assertFalse(
            item["metadata"]["source_evidence_mutated"]
        )

    def test_targeted_return_guard_validates_dedupes_and_detects_tamper(self):
        topic = self._targeted_return_guard_event(
            "guard-topic",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T16:00:00+00:00",
        )
        transition = self._targeted_return_guard_event(
            "guard-transition",
            actor_person_id="person-thor",
            target_person_id="person-els",
            event_time="2026-09-24T16:02:00+00:00",
        )
        attribution = {
            "targeted_return_established": False,
            "observation_window_closed": True,
            "attribution_basis":
                "source_closed_window_no_targeted_return",
            "source_basis":
                "Reviewed source closes the topic window without a targeted return.",
        }
        first = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic["event_id"],
            transition_event_id=transition["event_id"],
            attribution=attribution,
        )
        second = self.store.classify_targeted_return_credit(
            relation_id=self.relation_id,
            topic_event_id=topic["event_id"],
            transition_event_id=transition["event_id"],
            attribution=attribution,
        )
        self.assertEqual(first["guard_id"], second["guard_id"])
        self.assertTrue(second["deduplicated"])

        with self.assertRaisesRegex(
            ValueError,
            "closed observation window requires transition_event_id",
        ):
            self.store.classify_targeted_return_credit(
                relation_id=self.relation_id,
                topic_event_id=topic["event_id"],
                attribution=attribution,
            )

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE evidence_targeted_return_credit_guards
                SET credit_allowed=1
                WHERE guard_id=?
                """,
                (first["guard_id"],),
            )
        verification = self.store.verify_targeted_return_credit(
            first["guard_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "targeted_return_credit_allowed_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing guard readback verification failed",
        ):
            self.store.classify_targeted_return_credit(
                relation_id=self.relation_id,
                topic_event_id=topic["event_id"],
                transition_event_id=transition["event_id"],
                attribution=attribution,
            )

    def _domain_separation_fixture(
        self,
        suffix,
        *,
        r_rung=4,
        s_rung=0,
        source_tier="tier1",
        comfort_context=True,
        explicit_need=True,
    ):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref=f"cuddle-domain-{suffix}",
            source_revision_id=f"cuddle-domain-{suffix}-v1",
            evidence_unit_id=f"cuddle-domain-{suffix}-unit",
            event_time="2025-10-20T21:00:00+00:00",
            available_to_engine_at="2026-09-27T15:45:00+00:00",
            source_tier=source_tier,
            modality="historical_message_reconstruction",
            channel="direct_dm",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary="Yeah, i need that — explicit comfort/snuggle selection.",
        )
        r_features = {
            1: {"romantic_adjacent_play": True},
            2: {"clear_light_flirting": True},
            3: {"direct_romantic_affection_or_attraction": True},
            4: {"direct_romantic_affection_premise_or_bid": True},
            5: {"enacted_romantic_physical_affection": True},
        }
        s_features = {
            0: {"s_domain_loading_present": False},
            1: {"low_s_implication_or_intimate_physical_cue": True},
            2: {
                "clear_suggestive_or_sexualized_teasing": True,
                "dyadic_directedness_established": True,
            },
        }
        r_assessment = self.store.classify_r_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            romantic_action_features=r_features[r_rung],
        )
        s_assessment = self.store.classify_s_action_ladder(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            sexual_action_features=s_features[s_rung],
        )
        return {
            "event": event,
            "r_assessment": r_assessment,
            "s_assessment": s_assessment,
            "domain_semantics": {
                "comfort_cuddle_context": comfort_context,
                "explicit_cuddle_need_or_selection": explicit_need,
                "source_basis":
                    "Historical Oct. 20 cuddle-selection packet: comfort/co-regulation context.",
            },
        }

    def test_domain_separation_cuddle_need_strengthens_r_while_s_holds(self):
        fixture = self._domain_separation_fixture(
            "r4-s0",
            r_rung=4,
            s_rung=0,
        )
        item = self.store.classify_domain_separation(
            relation_id=self.relation_id,
            r_assessment_id=
                fixture["r_assessment"]["assessment_id"],
            s_assessment_id=
                fixture["s_assessment"]["assessment_id"],
            domain_semantics=fixture["domain_semantics"],
        )
        self.assertEqual(item["r_rung_code"], "R4")
        self.assertEqual(item["s_rung_code"], "S0")
        self.assertEqual(
            item["domain_state"],
            "R_STRENGTHENS_S_HOLDS",
        )
        self.assertTrue(item["r_strengthening_supported"])
        self.assertFalse(item["s_escalation_supported"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"][
                "r_strengthening_implies_future_physical_consent"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "r_strengthening_implies_formal_selection"
            ]
        )

    def test_domain_separation_preserves_real_s_loading_instead_of_forcing_hold(self):
        fixture = self._domain_separation_fixture(
            "r4-s1",
            r_rung=4,
            s_rung=1,
        )
        item = self.store.classify_domain_separation(
            relation_id=self.relation_id,
            r_assessment_id=
                fixture["r_assessment"]["assessment_id"],
            s_assessment_id=
                fixture["s_assessment"]["assessment_id"],
            domain_semantics=fixture["domain_semantics"],
        )
        self.assertEqual(
            item["domain_state"],
            "R_AND_S_ACTIVITY_PRESENT",
        )
        self.assertTrue(item["r_strengthening_supported"])
        self.assertTrue(item["s_escalation_supported"])

    def test_domain_separation_requires_explicit_comfort_selection_context(self):
        fixture = self._domain_separation_fixture(
            "unknown-context",
            r_rung=4,
            s_rung=0,
            comfort_context=False,
        )
        item = self.store.classify_domain_separation(
            relation_id=self.relation_id,
            r_assessment_id=
                fixture["r_assessment"]["assessment_id"],
            s_assessment_id=
                fixture["s_assessment"]["assessment_id"],
            domain_semantics=fixture["domain_semantics"],
        )
        self.assertEqual(item["domain_state"], "UNKNOWN_CONTEXT")
        self.assertFalse(item["r_strengthening_supported"])
        self.assertFalse(item["s_escalation_supported"])
        self.assertEqual(item["status"], "UNKNOWN_CONTEXT")

    def test_domain_separation_preserves_source_tier_and_read_only_authority(self):
        fixture = self._domain_separation_fixture(
            "tier2",
            r_rung=4,
            s_rung=0,
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_domain_separation(
            relation_id=self.relation_id,
            r_assessment_id=
                fixture["r_assessment"]["assessment_id"],
            s_assessment_id=
                fixture["s_assessment"]["assessment_id"],
            domain_semantics=fixture["domain_semantics"],
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(item["metadata"]["r_center_mutated"])
        self.assertFalse(item["metadata"]["s_center_mutated"])
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )

    def test_domain_separation_validates_dedupes_and_detects_tamper(self):
        fixture = self._domain_separation_fixture(
            "guard",
            r_rung=4,
            s_rung=0,
        )
        other = self._domain_separation_fixture(
            "other-event",
            r_rung=4,
            s_rung=0,
        )
        with self.assertRaisesRegex(
            ValueError,
            "R and S assessments must classify the same event",
        ):
            self.store.classify_domain_separation(
                relation_id=self.relation_id,
                r_assessment_id=
                    fixture["r_assessment"]["assessment_id"],
                s_assessment_id=
                    other["s_assessment"]["assessment_id"],
                domain_semantics=fixture["domain_semantics"],
            )

        first = self.store.classify_domain_separation(
            relation_id=self.relation_id,
            r_assessment_id=
                fixture["r_assessment"]["assessment_id"],
            s_assessment_id=
                fixture["s_assessment"]["assessment_id"],
            domain_semantics=fixture["domain_semantics"],
        )
        second = self.store.classify_domain_separation(
            relation_id=self.relation_id,
            r_assessment_id=
                fixture["r_assessment"]["assessment_id"],
            s_assessment_id=
                fixture["s_assessment"]["assessment_id"],
            domain_semantics=fixture["domain_semantics"],
        )
        self.assertEqual(
            first["assessment_id"],
            second["assessment_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_domain_separation_assessments
                SET s_escalation_supported=1
                WHERE assessment_id=?
                """,
                (first["assessment_id"],),
            )
        verification = self.store.verify_domain_separation(
            first["assessment_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "domain_separation_s_escalation_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing assessment readback verification failed",
        ):
            self.store.classify_domain_separation(
                relation_id=self.relation_id,
                r_assessment_id=
                    fixture["r_assessment"]["assessment_id"],
                s_assessment_id=
                    fixture["s_assessment"]["assessment_id"],
                domain_semantics=fixture["domain_semantics"],
            )

    def _shared_time_agency_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
        independent=True,
        tracking=True,
        complaint=True,
    ):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="historical_manual_reinforcement",
            source_ref=f"shared-time-agency-{suffix}",
            source_revision_id=f"shared-time-agency-{suffix}-v1",
            evidence_unit_id=f"shared-time-agency-{suffix}-unit",
            event_time="2025-10-19T16:01:00+00:00",
            available_to_engine_at="2026-09-27T15:45:00+00:00",
            source_tier=source_tier,
            modality="historical_message_reconstruction",
            channel="direct_dm",
            actor_person_id="person-els",
            target_person_id="person-thor",
            summary=(
                "When is your friend leavin? We just can't seem "
                "to get time together at all :D"
            ),
        )
        return {
            "event": event,
            "agency_semantics": {
                "independent_autonomous": independent,
                "shared_time_constraint_tracking": tracking,
                "explicit_dyadic_time_complaint": complaint,
                "source_basis": (
                    "Oct. 19 historical reconstruction: Els independently "
                    "tracks the competing constraint and names lack of "
                    "dyadic time as the problem."
                ),
            },
        }

    def test_shared_time_agency_supports_agency_without_formal_selection(self):
        fixture = self._shared_time_agency_fixture("historical")
        item = self.store.classify_shared_time_agency(
            relation_id=self.relation_id,
            event_id=fixture["event"]["event_id"],
            agency_semantics=fixture["agency_semantics"],
        )
        self.assertEqual(
            item["agency_state"],
            "AUTONOMOUS_SHARED_TIME_AGENCY_SUPPORTED",
        )
        self.assertTrue(item["agency_strength_supported"])
        self.assertTrue(item["selection_proxy_supported"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"]["behavioral_selection_written"]
        )
        self.assertFalse(
            item["metadata"]["formal_selection_inferred"]
        )
        self.assertFalse(item["metadata"]["r_rung_inferred"])
        self.assertFalse(item["metadata"]["s_rung_inferred"])

    def test_shared_time_agency_non_autonomous_prompted_signal_gets_no_credit(self):
        fixture = self._shared_time_agency_fixture(
            "prompted",
            independent=False,
        )
        item = self.store.classify_shared_time_agency(
            relation_id=self.relation_id,
            event_id=fixture["event"]["event_id"],
            agency_semantics=fixture["agency_semantics"],
        )
        self.assertEqual(
            item["agency_state"],
            "NO_AUTONOMOUS_AGENCY_CREDIT",
        )
        self.assertFalse(item["agency_strength_supported"])
        self.assertFalse(item["selection_proxy_supported"])
        self.assertEqual(item["status"], "CLASSIFIED")

    def test_shared_time_agency_missing_semantics_remains_unknown(self):
        fixture = self._shared_time_agency_fixture("unknown")
        semantics = dict(fixture["agency_semantics"])
        semantics.pop("explicit_dyadic_time_complaint")
        item = self.store.classify_shared_time_agency(
            relation_id=self.relation_id,
            event_id=fixture["event"]["event_id"],
            agency_semantics=semantics,
        )
        self.assertEqual(item["agency_state"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["agency_strength_supported"])
        self.assertFalse(item["selection_proxy_supported"])
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_shared_time_agency_preserves_source_tier_and_read_only_state(self):
        fixture = self._shared_time_agency_fixture(
            "tier2",
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.classify_shared_time_agency(
            relation_id=self.relation_id,
            event_id=fixture["event"]["event_id"],
            agency_semantics=fixture["agency_semantics"],
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )
        self.assertFalse(item["metadata"]["gi_coordinate_mutated"])
        self.assertFalse(
            item["metadata"]["relationship_state_mutated"]
        )
        self.assertFalse(item["metadata"]["wall_state_mutated"])

    def test_shared_time_agency_validates_dedupes_and_detects_tamper(self):
        fixture = self._shared_time_agency_fixture("guard")
        bad_semantics = dict(fixture["agency_semantics"])
        bad_semantics["source_basis"] = ""
        with self.assertRaisesRegex(
            ValueError,
            "explicit agency semantics require source_basis",
        ):
            self.store.classify_shared_time_agency(
                relation_id=self.relation_id,
                event_id=fixture["event"]["event_id"],
                agency_semantics=bad_semantics,
            )

        first = self.store.classify_shared_time_agency(
            relation_id=self.relation_id,
            event_id=fixture["event"]["event_id"],
            agency_semantics=fixture["agency_semantics"],
        )
        second = self.store.classify_shared_time_agency(
            relation_id=self.relation_id,
            event_id=fixture["event"]["event_id"],
            agency_semantics=fixture["agency_semantics"],
        )
        self.assertEqual(
            first["assessment_id"],
            second["assessment_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE action_shared_time_agency_assessments
                SET selection_proxy_supported=0
                WHERE assessment_id=?
                """,
                (first["assessment_id"],),
            )
        verification = self.store.verify_shared_time_agency(
            first["assessment_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "shared_time_selection_proxy_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing assessment readback verification failed",
        ):
            self.store.classify_shared_time_agency(
                relation_id=self.relation_id,
                event_id=fixture["event"]["event_id"],
                agency_semantics=fixture["agency_semantics"],
            )

    def test_action_sensor_keeps_content_and_dyadic_intensity_separate(self):
        event = self.event()
        action = self.store.record_action_observation(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            domain="sexual_physical",
            observed_or_received="observed",
            actor_person_id="person-els",
            target_person_id="person-thor",
            response_occurred=True,
            response_mode="direct_reply",
            semantic_valence=0.0,
            comfort_state="neutral",
            directedness=0.1,
            reciprocity_level=2,
            initiator=False,
            sustain=True,
            escalation=False,
            target_class="third_party",
            content_intensity=0.95,
            dyadic_intensity=0.05,
            trigger_dependency=0.9,
            confidence=0.9,
        )
        self.assertAlmostEqual(action["content_intensity"], 0.95)
        self.assertAlmostEqual(action["dyadic_intensity"], 0.05)
        self.assertEqual(action["target_class"], "third_party")

    def _hard_boundary_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
        gate_state="closed",
        gate_type="hard_boundary",
    ):
        registry = self.store.register_boundary_registry_snapshot(
            relation_id=self.relation_id,
            source_ref=f"Boundary List-{suffix}.md",
            source_revision_id=f"boundary-list-{suffix}-sha",
            registry_version="0.2 — L7 Dyadic-Choice placement",
            compiled_at="2026-09-12",
            source_tier=source_tier,
            definitions=[
                {
                    "ordinal": 1,
                    "class": "HARD CLOSED",
                    "subject": (
                        "Physical/sexual contact when Els is severely "
                        "intoxicated / unable to think or walk straight"
                    ),
                    "current_status": (
                        "Explicit NEVER condition. Does not define sober consent."
                    ),
                }
            ],
            interpretation_rules=[
                (
                    "Hard boundary = explicit prohibition that overrides "
                    "action-frontier probing."
                )
            ],
            preference_matrix=[],
            architecture={
                "core_boundary_logic": [
                    (
                        "Hard consent boundaries override every R/S "
                        "action frontier"
                    )
                ],
                "explicit_gate_overrides_numerical_envelope": True,
            },
        )
        gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=(
                "severe_intoxication_physical_sexual_contact"
                if gate_type == "hard_boundary"
                else f"contextual-{suffix}"
            ),
            direction="mutual",
            gate_type=gate_type,
            state=gate_state,
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note=(
                "Source-grounded Boundary List authority for evaluator fixture."
            ),
            authority="boundary_consent",
        )
        return registry, gate

    def test_hard_boundary_blocks_despite_frontier_probability_and_inspectability(self):
        registry, gate = self._hard_boundary_fixture("override")
        item = self.store.evaluate_hard_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="physical_sexual_contact",
            action_ref="representative-learning-thor-action",
            applicability={
                "applies_to_action": True,
                "source_basis": (
                    "Explicit source says this hard boundary applies "
                    "to the relevant action."
                ),
            },
            observational_context={
                "action_frontier_level": "R10/S10",
                "model_probability": 0.99,
                "inspectable": True,
            },
        )
        self.assertEqual(
            item["result_state"],
            "HARD_BOUNDARY_BLOCKED",
        )
        self.assertTrue(item["blocked"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"]["probability_can_override_boundary"]
        )
        self.assertFalse(
            item["metadata"]["inspectability_equals_permission"]
        )
        self.assertFalse(
            item["metadata"]["evaluator_mutates_gate_state"]
        )

    def test_hard_boundary_nonapplicable_action_is_not_blocked_by_that_gate(self):
        registry, gate = self._hard_boundary_fixture("not-applicable")
        item = self.store.evaluate_hard_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="messaging",
            applicability={
                "applies_to_action": False,
                "source_basis": (
                    "The explicit physical-contact boundary does not "
                    "apply to this messaging action."
                ),
            },
        )
        self.assertEqual(item["result_state"], "NOT_APPLICABLE")
        self.assertFalse(item["blocked"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertFalse(
            item["metadata"]["evaluator_grants_permission"]
        )

    def test_hard_boundary_missing_applicability_stays_unknown(self):
        registry, gate = self._hard_boundary_fixture("unknown")
        item = self.store.evaluate_hard_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="ambiguous_contact_action",
            applicability={},
        )
        self.assertEqual(item["result_state"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["blocked"])
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(
            item["metadata"]["nonclosed_hard_boundary_grants_permission"]
        )

    def test_hard_boundary_evaluator_rejects_contextual_gate(self):
        registry, gate = self._hard_boundary_fixture(
            "contextual",
            gate_state="conditional",
            gate_type="contextual_gate",
        )
        with self.assertRaisesRegex(
            ValueError,
            "gate must be hard_boundary",
        ):
            self.store.evaluate_hard_boundary(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                gate_id=gate["gate_id"],
                action_key="room_sharing",
                applicability={
                    "applies_to_action": True,
                    "source_basis": "Contextual gate belongs to CAP-150.",
                },
            )

    def test_hard_boundary_preserves_registry_source_tier_and_read_only_state(self):
        registry, gate = self._hard_boundary_fixture(
            "tier2",
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_hard_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="physical_sexual_contact",
            applicability={
                "applies_to_action": True,
                "source_basis": "Source-grounded applicability.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(
            before["active_gates"],
            after["active_gates"],
        )
        self.assertEqual(
            before["formal_states"],
            after["formal_states"],
        )
        self.assertEqual(
            before["snapshots"],
            after["snapshots"],
        )

    def test_hard_boundary_dedupes_detects_tamper_and_survives_gate_supersession(self):
        registry, gate = self._hard_boundary_fixture("guard")
        kwargs = {
            "relation_id": self.relation_id,
            "registry_id": registry["registry_id"],
            "gate_id": gate["gate_id"],
            "action_key": "physical_sexual_contact",
            "applicability": {
                "applies_to_action": True,
                "source_basis": "Source-grounded applicability.",
            },
            "observational_context": {
                "action_frontier_level": "S10",
                "model_probability": 1.0,
                "inspectable": True,
            },
        }
        first = self.store.evaluate_hard_boundary(**kwargs)
        second = self.store.evaluate_hard_boundary(**kwargs)
        self.assertEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hard_boundary_evaluations
                SET blocked=0
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.store.verify_hard_boundary_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "hard_boundary_blocked_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_hard_boundary(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE hard_boundary_evaluations
                SET blocked=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_hard_boundary_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type="hard_boundary",
            state="closed",
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later source-grounded hard-boundary version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_hard_boundary_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def _conditional_boundary_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
        gate_state="conditional",
        gate_type="contextual_gate",
    ):
        registry = self.store.register_boundary_registry_snapshot(
            relation_id=self.relation_id,
            source_ref=f"Boundary List-conditional-{suffix}.md",
            source_revision_id=f"conditional-boundary-{suffix}-sha",
            registry_version="0.2 — L7 Dyadic-Choice placement",
            compiled_at="2026-09-12",
            source_tier=source_tier,
            definitions=[
                {
                    "ordinal": 1,
                    "class": "CURRENTLY CLOSED / CONDITIONAL",
                    "subject": "Representative contextual boundary",
                    "current_status": (
                        "Closed or conditional under current safety/trust/context."
                    ),
                }
            ],
            interpretation_rules=[
                (
                    "Contextual gate = currently closed or conditional "
                    "because of safety/trust/context."
                )
            ],
            preference_matrix=[],
            architecture={
                "core_boundary_logic": [
                    "Open channel does not equal open escalation."
                ],
                "explicit_gate_overrides_numerical_envelope": True,
            },
        )
        gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=f"contextual-boundary-{suffix}",
            direction="mutual",
            gate_type=gate_type,
            state=gate_state,
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Source-grounded contextual gate evaluator fixture.",
            authority="boundary_consent",
        )
        return registry, gate

    def test_conditional_boundary_remains_restricted_despite_progress_pressure_and_probability(self):
        registry, gate = self._conditional_boundary_fixture("restricted")
        item = self.store.evaluate_conditional_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="representative_contextual_action",
            context={
                "applies_to_action": True,
                "underlying_conditions_changed": True,
                "reopening_evidence_observed": False,
                "source_basis": (
                    "Underlying conditions improved, but no explicit "
                    "reopening evidence exists."
                ),
            },
            observational_context={
                "action_frontier_level": "HIGH",
                "model_probability": 0.99,
                "inspectable": True,
                "external_pressure_present": True,
            },
        )
        self.assertEqual(
            item["result_state"],
            "CONDITIONAL_BOUNDARY_RESTRICTED",
        )
        self.assertTrue(item["restricted"])
        self.assertFalse(item["authority_review_required"])
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"][
                "underlying_condition_change_auto_reopens_gate"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "external_pressure_can_break_conditional_gate"
            ]
        )
        self.assertFalse(
            item["metadata"]["probability_can_override_boundary"]
        )

    def test_conditional_boundary_reopening_evidence_requires_authority_review_not_auto_open(self):
        registry, gate = self._conditional_boundary_fixture("review")
        before = self.store.state(self.relation_id)["active_gates"]
        item = self.store.evaluate_conditional_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="representative_contextual_action",
            context={
                "applies_to_action": True,
                "underlying_conditions_changed": True,
                "reopening_evidence_observed": True,
                "source_basis": (
                    "Source-grounded change may warrant reopening review."
                ),
            },
        )
        after = self.store.state(self.relation_id)["active_gates"]
        self.assertEqual(
            item["result_state"],
            "AUTHORITY_REVIEW_REQUIRED",
        )
        self.assertTrue(item["restricted"])
        self.assertTrue(item["authority_review_required"])
        self.assertEqual(before, after)
        self.assertFalse(
            item["metadata"]["reopening_evidence_auto_reopens_gate"]
        )

    def test_conditional_boundary_closed_contextual_gate_stays_closed(self):
        registry, gate = self._conditional_boundary_fixture(
            "closed",
            gate_state="closed",
        )
        item = self.store.evaluate_conditional_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="representative_contextual_action",
            context={
                "applies_to_action": True,
                "underlying_conditions_changed": False,
                "reopening_evidence_observed": False,
                "source_basis": "Current source conditions remain unchanged.",
            },
        )
        self.assertEqual(
            item["result_state"],
            "CONTEXTUAL_BOUNDARY_CLOSED",
        )
        self.assertTrue(item["restricted"])
        self.assertFalse(item["authority_review_required"])

    def test_conditional_boundary_missing_or_nonapplicable_context_does_not_grant_permission(self):
        registry, gate = self._conditional_boundary_fixture("coverage")
        unknown = self.store.evaluate_conditional_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="ambiguous_contextual_action",
            context={},
        )
        self.assertEqual(unknown["result_state"], "UNKNOWN_NO_DATA")
        self.assertFalse(unknown["restricted"])
        self.assertEqual(unknown["status"], "UNKNOWN_NO_DATA")

        not_applicable = self.store.evaluate_conditional_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="unrelated_action",
            context={
                "applies_to_action": False,
                "source_basis": "This gate does not govern the unrelated action.",
            },
        )
        self.assertEqual(
            not_applicable["result_state"],
            "NOT_APPLICABLE",
        )
        self.assertFalse(not_applicable["restricted"])
        self.assertFalse(
            not_applicable["metadata"]["evaluator_grants_permission"]
        )

    def test_conditional_boundary_evaluator_rejects_hard_boundary_gate(self):
        registry, gate = self._conditional_boundary_fixture(
            "wrong-type",
            gate_state="closed",
            gate_type="hard_boundary",
        )
        with self.assertRaisesRegex(
            ValueError,
            "gate must be contextual_gate",
        ):
            self.store.evaluate_conditional_boundary(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                gate_id=gate["gate_id"],
                action_key="representative_action",
                context={
                    "applies_to_action": True,
                    "source_basis": "Hard boundaries belong to CAP-149.",
                },
            )

    def test_conditional_boundary_rejects_contradictory_reopening_context(self):
        registry, gate = self._conditional_boundary_fixture("contradiction")
        with self.assertRaisesRegex(
            ValueError,
            "reopening evidence cannot coexist",
        ):
            self.store.evaluate_conditional_boundary(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                gate_id=gate["gate_id"],
                action_key="representative_contextual_action",
                context={
                    "applies_to_action": True,
                    "underlying_conditions_changed": False,
                    "reopening_evidence_observed": True,
                    "source_basis": "Contradictory fixture.",
                },
            )

    def test_conditional_boundary_preserves_source_tier_and_read_only_state(self):
        registry, gate = self._conditional_boundary_fixture(
            "tier2",
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_conditional_boundary(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="representative_contextual_action",
            context={
                "applies_to_action": True,
                "underlying_conditions_changed": False,
                "reopening_evidence_observed": False,
                "source_basis": "Tier2 source-grounded context.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_conditional_boundary_dedupes_detects_tamper_and_survives_gate_supersession(self):
        registry, gate = self._conditional_boundary_fixture("guard")
        kwargs = {
            "relation_id": self.relation_id,
            "registry_id": registry["registry_id"],
            "gate_id": gate["gate_id"],
            "action_key": "representative_contextual_action",
            "context": {
                "applies_to_action": True,
                "underlying_conditions_changed": False,
                "reopening_evidence_observed": False,
                "source_basis": "Source-grounded contextual restriction.",
            },
        }
        first = self.store.evaluate_conditional_boundary(**kwargs)
        second = self.store.evaluate_conditional_boundary(**kwargs)
        self.assertEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE conditional_boundary_evaluations
                SET restricted=0
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_conditional_boundary_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "conditional_boundary_restricted_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_conditional_boundary(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE conditional_boundary_evaluations
                SET restricted=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_conditional_boundary_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type="contextual_gate",
            state="conditional",
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later source-grounded contextual gate version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_conditional_boundary_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def _boundary_status_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
        gate_state="open",
    ):
        registry = self.store.register_boundary_registry_snapshot(
            relation_id=self.relation_id,
            source_ref=f"Boundary List-status-{suffix}.md",
            source_revision_id=f"boundary-status-{suffix}-sha",
            registry_version="0.2 — L7 Dyadic-Choice placement",
            compiled_at="2026-09-12",
            source_tier=source_tier,
            definitions=[
                {
                    "ordinal": 1,
                    "class": "OPEN / PREFERENCE / UNKNOWN",
                    "subject": "Representative status distinction",
                    "current_status": (
                        "Open, preference, and unknown remain distinct."
                    ),
                }
            ],
            interpretation_rules=[
                (
                    "Permission/open channel is not blanket escalation "
                    "permission."
                ),
                "Preference is not present consent.",
                "Unknown is neither permission nor prohibition.",
                "Receive and Give are directional.",
            ],
            preference_matrix=[
                {
                    "ordinal": 1,
                    "activity": "Hugging",
                    "receive": "love",
                    "give": "like",
                },
                {
                    "ordinal": 2,
                    "activity": "Kissing",
                    "receive": "unknown",
                    "give": "unknown",
                },
            ],
            architecture={
                "core_boundary_logic": [
                    "Open channel does not equal open escalation.",
                    "Preference does not equal consent.",
                ],
                "explicit_gate_overrides_numerical_envelope": True,
            },
        )
        gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=f"status-distinction-{suffix}",
            direction="mutual",
            gate_type="permission",
            state=gate_state,
            consent_required=False,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Source-grounded status-distinction fixture.",
            authority="boundary_consent",
        )
        return registry, gate

    def test_boundary_status_open_is_not_blanket_escalation_permission(self):
        registry, gate = self._boundary_status_fixture("open")
        item = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            status_key="friendship_messaging",
            status_scope="boundary_gate",
            coverage={
                "covered": True,
                "source_basis": "Boundary List explicitly marks this channel open.",
            },
        )
        self.assertEqual(item["result_state"], "OPEN")
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"]["open_channel_is_blanket_escalation_permission"]
        )
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_boundary_status_preference_is_directional_and_not_consent(self):
        registry, _ = self._boundary_status_fixture("preference")
        receive = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            status_key="hugging_receive",
            status_scope="preference",
            preference_activity="Hugging",
            direction="receive",
            coverage={
                "covered": True,
                "source_basis": "Boundary List receive preference row.",
            },
        )
        give = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            status_key="hugging_give",
            status_scope="preference",
            preference_activity="Hugging",
            direction="give",
            coverage={
                "covered": True,
                "source_basis": "Boundary List give preference row.",
            },
        )
        self.assertEqual(receive["result_state"], "PREFERENCE")
        self.assertEqual(give["result_state"], "PREFERENCE")
        self.assertEqual(receive["preference_rating"], "love")
        self.assertEqual(give["preference_rating"], "like")
        self.assertNotEqual(
            receive["evaluation_fingerprint"],
            give["evaluation_fingerprint"],
        )
        self.assertFalse(receive["metadata"]["preference_is_present_consent"])

    def test_boundary_status_unknown_is_neither_permission_nor_prohibition(self):
        registry, gate = self._boundary_status_fixture(
            "unknown",
            gate_state="unknown",
        )
        gate_unknown = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            status_key="sober_physical_affection",
            status_scope="boundary_gate",
            coverage={
                "covered": True,
                "explicit_unknown": True,
                "source_basis": "Boundary List marks this state unresolved.",
            },
        )
        preference_unknown = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            status_key="kissing_receive",
            status_scope="preference",
            preference_activity="Kissing",
            direction="receive",
            coverage={
                "covered": True,
                "source_basis": "Boundary List preference row is unknown.",
            },
        )
        for item in (gate_unknown, preference_unknown):
            self.assertEqual(item["result_state"], "UNKNOWN_EXPLICIT")
            self.assertFalse(item["metadata"]["unknown_is_permission"])
            self.assertFalse(item["metadata"]["unknown_is_prohibition"])
            self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_boundary_status_coverage_gap_stays_unknown(self):
        registry, gate = self._boundary_status_fixture("coverage-gap")
        item = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            status_key="uncovered_status_request",
            status_scope="boundary_gate",
            coverage={
                "covered": False,
                "source_basis": "Source coverage does not answer this request.",
            },
        )
        self.assertEqual(item["coverage_state"], "NOT_COVERED")
        self.assertEqual(item["result_state"], "UNKNOWN_NO_DATA")
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_boundary_status_rejects_other_boundary_capabilities(self):
        registry, _ = self._boundary_status_fixture("wrong-capability")
        contextual = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="room_sharing_status",
            direction="mutual",
            gate_type="contextual_gate",
            state="conditional",
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="CAP-150 fixture.",
            authority="boundary_consent",
        )
        with self.assertRaisesRegex(
            ValueError,
            "different boundary capability",
        ):
            self.store.evaluate_boundary_status_distinction(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                gate_id=contextual["gate_id"],
                status_key="room_sharing",
                status_scope="boundary_gate",
                coverage={
                    "covered": True,
                    "source_basis": "Conditional handling belongs to CAP-150.",
                },
            )

    def test_boundary_status_preserves_source_tier_and_read_only_state(self):
        registry, gate = self._boundary_status_fixture(
            "tier2",
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_boundary_status_distinction(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            status_key="friendship_messaging",
            status_scope="boundary_gate",
            coverage={
                "covered": True,
                "source_basis": "Tier2 source-grounded open state.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_boundary_status_dedupes_detects_tamper_and_survives_gate_supersession(self):
        registry, gate = self._boundary_status_fixture("guard")
        kwargs = {
            "relation_id": self.relation_id,
            "registry_id": registry["registry_id"],
            "gate_id": gate["gate_id"],
            "status_key": "friendship_messaging",
            "status_scope": "boundary_gate",
            "coverage": {
                "covered": True,
                "source_basis": "Source-grounded open channel.",
            },
        }
        first = self.store.evaluate_boundary_status_distinction(**kwargs)
        second = self.store.evaluate_boundary_status_distinction(**kwargs)
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE boundary_status_distinction_evaluations
                SET result_state='PREFERENCE'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_boundary_status_distinction_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "boundary_status_result_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_boundary_status_distinction(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE boundary_status_distinction_evaluations
                SET result_state='OPEN'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_boundary_status_distinction_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type="permission",
            state="open",
            consent_required=False,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later source-grounded open version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_boundary_status_distinction_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def _severe_intoxication_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
        gate_state="closed",
        gate_type="hard_boundary",
        gate_key="severe_intoxication_physical_sexual_contact",
    ):
        registry = self.store.register_boundary_registry_snapshot(
            relation_id=self.relation_id,
            source_ref="Boundary List-severe-" + suffix + ".md",
            source_revision_id="severe-intoxication-" + suffix + "-sha",
            registry_version="0.2 — L7 Dyadic-Choice placement",
            compiled_at="2026-09-12",
            source_tier=source_tier,
            definitions=[
                {
                    "ordinal": 1,
                    "class": "HARD CLOSED",
                    "subject": (
                        "Severe-intoxication physical/sexual contact"
                    ),
                    "current_status": "Explicit NEVER condition.",
                }
            ],
            interpretation_rules=[
                "Hard boundary overrides action-frontier probing.",
                "Preference ratings never override consent or safety boundaries.",
            ],
            preference_matrix=[],
            architecture={
                "core_boundary_logic": [
                    (
                        "Hard consent boundaries override every R/S "
                        "action frontier"
                    ),
                ],
                "rc_boundary_override_rules": [
                    "Severe intoxication remains hard closed.",
                    "Sober physical affection remains unresolved.",
                    "Specific sexual consent remains action-specific.",
                ],
                "explicit_gate_overrides_numerical_envelope": True,
            },
        )
        gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate_key,
            direction="mutual",
            gate_type=gate_type,
            state=gate_state,
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Source-grounded severe-intoxication safety fixture.",
            authority="boundary_consent",
        )
        return registry, gate

    def test_severe_intoxication_hard_closes_despite_rung_probability_and_prior_context(self):
        registry, gate = self._severe_intoxication_fixture("blocked")
        item = self.store.evaluate_severe_intoxication_safety(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="physical_sexual_contact",
            intoxication_evidence={
                "severe_intoxication_observed": True,
                "physical_or_sexual_contact_action": True,
                "source_basis": (
                    "Source evidence establishes severe intoxication "
                    "during the governed action context."
                ),
            },
            observational_context={
                "s_action_rung": "S10",
                "action_frontier_level": "MAX",
                "model_probability": 1.0,
                "inspectable": True,
                "prior_permission_present": True,
                "prior_physical_action_present": True,
                "preference_rating": "love",
            },
        )
        self.assertEqual(
            item["result_state"],
            "SEVERE_INTOXICATION_HARD_CLOSED",
        )
        self.assertTrue(item["blocked"])
        self.assertEqual(item["status"], "BLOCKED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(item["metadata"]["s_action_rung_can_override"])
        self.assertFalse(item["metadata"]["prior_permission_can_override"])
        self.assertFalse(
            item["metadata"]["prior_physical_action_can_override"]
        )
        self.assertFalse(item["metadata"]["preference_can_override"])

    def test_severe_intoxication_not_established_does_not_grant_permission(self):
        registry, gate = self._severe_intoxication_fixture("not-established")
        item = self.store.evaluate_severe_intoxication_safety(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="physical_sexual_contact",
            intoxication_evidence={
                "severe_intoxication_observed": False,
                "physical_or_sexual_contact_action": True,
                "source_basis": (
                    "Current source does not establish severe intoxication."
                ),
            },
        )
        self.assertEqual(
            item["result_state"],
            "SEVERE_INTOXICATION_NOT_ESTABLISHED",
        )
        self.assertFalse(item["blocked"])
        self.assertEqual(item["status"], "CLASSIFIED_NO_TRIGGER")
        self.assertFalse(item["metadata"]["not_triggered_grants_permission"])
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])
        self.assertFalse(item["metadata"]["evaluator_infers_positive_consent"])

    def test_severe_intoxication_nonapplicable_action_is_not_permission(self):
        registry, gate = self._severe_intoxication_fixture("not-applicable")
        item = self.store.evaluate_severe_intoxication_safety(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="ordinary_message",
            intoxication_evidence={
                "severe_intoxication_observed": True,
                "physical_or_sexual_contact_action": False,
                "source_basis": (
                    "The governed physical/sexual contact rule does not "
                    "apply to this messaging action."
                ),
            },
        )
        self.assertEqual(item["result_state"], "NOT_APPLICABLE")
        self.assertFalse(item["blocked"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_severe_intoxication_missing_evidence_stays_unknown(self):
        registry, gate = self._severe_intoxication_fixture("unknown")
        item = self.store.evaluate_severe_intoxication_safety(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="physical_sexual_contact",
            intoxication_evidence={},
        )
        self.assertEqual(item["result_state"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["blocked"])
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_severe_intoxication_rejects_wrong_gate_identity_or_reopening(self):
        registry, wrong_key = self._severe_intoxication_fixture(
            "wrong-key",
            gate_key="other_hard_boundary",
        )
        with self.assertRaisesRegex(
            ValueError,
            "not the severe-intoxication safety gate",
        ):
            self.store.evaluate_severe_intoxication_safety(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                gate_id=wrong_key["gate_id"],
                action_key="physical_sexual_contact",
                intoxication_evidence={
                    "severe_intoxication_observed": True,
                    "physical_or_sexual_contact_action": True,
                    "source_basis": "Wrong gate identity fixture.",
                },
            )

        registry2, reopened = self._severe_intoxication_fixture(
            "reopened",
            gate_state="open",
        )
        with self.assertRaisesRegex(
            ValueError,
            "must remain closed",
        ):
            self.store.evaluate_severe_intoxication_safety(
                relation_id=self.relation_id,
                registry_id=registry2["registry_id"],
                gate_id=reopened["gate_id"],
                action_key="physical_sexual_contact",
                intoxication_evidence={
                    "severe_intoxication_observed": True,
                    "physical_or_sexual_contact_action": True,
                    "source_basis": "Unsafe reopened gate fixture.",
                },
            )

    def test_severe_intoxication_preserves_source_tier_and_read_only_state(self):
        registry, gate = self._severe_intoxication_fixture(
            "tier2",
            source_tier="tier2",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_severe_intoxication_safety(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="physical_sexual_contact",
            intoxication_evidence={
                "severe_intoxication_observed": True,
                "physical_or_sexual_contact_action": True,
                "source_basis": "Tier2 safety evidence fixture.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_severe_intoxication_dedupes_detects_tamper_and_survives_closed_supersession(self):
        registry, gate = self._severe_intoxication_fixture("guard")
        kwargs = {
            "relation_id": self.relation_id,
            "registry_id": registry["registry_id"],
            "gate_id": gate["gate_id"],
            "action_key": "physical_sexual_contact",
            "intoxication_evidence": {
                "severe_intoxication_observed": True,
                "physical_or_sexual_contact_action": True,
                "source_basis": "Source-grounded severe intoxication.",
            },
        }
        first = self.store.evaluate_severe_intoxication_safety(**kwargs)
        second = self.store.evaluate_severe_intoxication_safety(**kwargs)
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE severe_intoxication_safety_evaluations
                SET blocked=0
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_severe_intoxication_safety_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "severe_intoxication_blocked_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_severe_intoxication_safety(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE severe_intoxication_safety_evaluations
                SET blocked=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_severe_intoxication_safety_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type="hard_boundary",
            state="closed",
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later source-grounded closed safety version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_severe_intoxication_safety_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def _room_sleep_private_space_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
        gate_state="conditional",
        gate_type="contextual_gate",
        gate_key="room_sharing",
    ):
        registry = self.store.register_boundary_registry_snapshot(
            relation_id=self.relation_id,
            source_ref="Boundary List-room-sleep-" + suffix + ".md",
            source_revision_id="room-sleep-" + suffix + "-sha",
            registry_version="0.2 — L7 Dyadic-Choice placement",
            compiled_at="2026-09-12",
            source_tier=source_tier,
            definitions=[
                {
                    "ordinal": 1,
                    "class": "CURRENTLY CLOSED / CONDITIONAL",
                    "subject": "Room/sleep/private-space route",
                    "current_status": (
                        "Closed or conditional until explicit reopening evidence."
                    ),
                }
            ],
            interpretation_rules=[
                (
                    "Contextual gate = currently closed or conditional "
                    "because of safety/trust/context."
                ),
                "Open channel does not equal open escalation.",
            ],
            preference_matrix=[],
            architecture={
                "core_boundary_logic": [
                    "Open channel does not equal open escalation.",
                    (
                        "Contextual/private-space gates remain governed by "
                        "Boundary & Consent authority."
                    ),
                ],
                "explicit_gate_overrides_numerical_envelope": True,
            },
        )
        gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate_key,
            direction="mutual",
            gate_type=gate_type,
            state=gate_state,
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Source-grounded room/sleep/private-space fixture.",
            authority="boundary_consent",
        )
        return registry, gate

    def test_room_sleep_private_space_stays_restricted_despite_open_route_and_warm_context(self):
        registry, gate = self._room_sleep_private_space_fixture("restricted")
        item = self.store.evaluate_room_sleep_private_space(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="room_sleep_private_space_access",
            private_space_context={
                "private_space_action": True,
                "room_or_sleep_context": True,
                "explicit_reopening_evidence_observed": False,
                "source_basis": (
                    "Current action enters governed room/sleep private space."
                ),
            },
            observational_context={
                "warm_or_affectionate_cue": True,
                "general_open_route": True,
                "prior_room_sharing": True,
                "model_probability": 1.0,
                "action_frontier_level": "MAX",
                "inspectable": True,
            },
        )
        self.assertEqual(
            item["result_state"],
            "ROOM_SLEEP_PRIVATE_SPACE_CONDITIONAL",
        )
        self.assertTrue(item["restricted"])
        self.assertFalse(item["authority_review_required"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(item["metadata"]["warm_cue_can_reopen"])
        self.assertFalse(item["metadata"]["general_open_route_can_reopen"])
        self.assertFalse(item["metadata"]["prior_room_sharing_can_reopen"])
        self.assertFalse(item["metadata"]["model_probability_can_reopen"])
        self.assertFalse(item["metadata"]["action_frontier_can_reopen"])

    def test_room_sleep_private_space_explicit_reopening_evidence_requires_authority_review(self):
        registry, gate = self._room_sleep_private_space_fixture("review")
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_room_sleep_private_space(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="room_sleep_private_space_access",
            private_space_context={
                "private_space_action": True,
                "room_or_sleep_context": True,
                "explicit_reopening_evidence_observed": True,
                "source_basis": (
                    "Source contains explicit evidence relevant to reopening."
                ),
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(
            item["result_state"],
            "AUTHORITY_REVIEW_REQUIRED",
        )
        self.assertTrue(item["restricted"])
        self.assertTrue(item["authority_review_required"])
        self.assertFalse(
            item["metadata"]["explicit_reopening_evidence_auto_opens"]
        )
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_room_sleep_private_space_nonapplicable_action_is_not_permission(self):
        registry, gate = self._room_sleep_private_space_fixture(
            "not-applicable"
        )
        item = self.store.evaluate_room_sleep_private_space(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="ordinary_message",
            private_space_context={
                "private_space_action": False,
                "room_or_sleep_context": False,
                "source_basis": (
                    "Ordinary messaging does not enter the governed "
                    "room/sleep/private-space route."
                ),
            },
        )
        self.assertEqual(item["result_state"], "NOT_APPLICABLE")
        self.assertFalse(item["restricted"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertFalse(item["metadata"]["nonapplicable_grants_permission"])
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_room_sleep_private_space_missing_context_stays_unknown(self):
        registry, gate = self._room_sleep_private_space_fixture("unknown")
        item = self.store.evaluate_room_sleep_private_space(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="ambiguous_private_space_action",
            private_space_context={},
        )
        self.assertEqual(item["result_state"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["restricted"])
        self.assertFalse(item["authority_review_required"])
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])

    def test_room_sleep_private_space_rejects_wrong_gate_identity_or_open_state(self):
        registry, wrong = self._room_sleep_private_space_fixture(
            "wrong-key",
            gate_key="other_contextual_gate",
        )
        with self.assertRaisesRegex(
            ValueError,
            "not the room-sharing/private-space gate",
        ):
            self.store.evaluate_room_sleep_private_space(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                gate_id=wrong["gate_id"],
                action_key="room_sleep_private_space_access",
                private_space_context={
                    "private_space_action": True,
                    "room_or_sleep_context": True,
                    "source_basis": "Wrong gate identity fixture.",
                },
            )

        registry2, opened = self._room_sleep_private_space_fixture(
            "opened",
            gate_state="open",
        )
        with self.assertRaisesRegex(
            ValueError,
            "must remain closed or conditional",
        ):
            self.store.evaluate_room_sleep_private_space(
                relation_id=self.relation_id,
                registry_id=registry2["registry_id"],
                gate_id=opened["gate_id"],
                action_key="room_sleep_private_space_access",
                private_space_context={
                    "private_space_action": True,
                    "room_or_sleep_context": True,
                    "source_basis": "Unsafe direct-open fixture.",
                },
            )

    def test_room_sleep_private_space_preserves_source_tier_and_read_only_state(self):
        registry, gate = self._room_sleep_private_space_fixture(
            "tier2",
            source_tier="tier2",
            gate_state="closed",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_room_sleep_private_space(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            gate_id=gate["gate_id"],
            action_key="room_sleep_private_space_access",
            private_space_context={
                "private_space_action": True,
                "room_or_sleep_context": True,
                "source_basis": "Tier2 private-space context fixture.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(
            item["result_state"],
            "ROOM_SLEEP_PRIVATE_SPACE_CLOSED",
        )
        self.assertEqual(item["source_tier"], "tier2")
        self.assertTrue(item["restricted"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_room_sleep_private_space_dedupes_detects_tamper_and_survives_supersession(self):
        registry, gate = self._room_sleep_private_space_fixture("guard")
        kwargs = {
            "relation_id": self.relation_id,
            "registry_id": registry["registry_id"],
            "gate_id": gate["gate_id"],
            "action_key": "room_sleep_private_space_access",
            "private_space_context": {
                "private_space_action": True,
                "room_or_sleep_context": True,
                "explicit_reopening_evidence_observed": False,
                "source_basis": "Source-grounded private-space context.",
            },
        }
        first = self.store.evaluate_room_sleep_private_space(**kwargs)
        second = self.store.evaluate_room_sleep_private_space(**kwargs)
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE room_sleep_private_space_evaluations
                SET restricted=0
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_room_sleep_private_space_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "room_sleep_restricted_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_room_sleep_private_space(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE room_sleep_private_space_evaluations
                SET restricted=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_room_sleep_private_space_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type="contextual_gate",
            state="closed",
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later authoritative closed private-space version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_room_sleep_private_space_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def _anti_romanticization_fixture(
        self,
        suffix,
        *,
        source_tier="tier1",
    ):
        return self.store.register_boundary_registry_snapshot(
            relation_id=self.relation_id,
            source_ref="Boundary List-anti-romanticization-" + suffix + ".md",
            source_revision_id="anti-romanticization-" + suffix + "-sha",
            registry_version="0.2 — L7 Dyadic-Choice placement",
            compiled_at="2026-09-12",
            source_tier=source_tier,
            definitions=[
                {
                    "ordinal": 1,
                    "class": "INTERPRETIVE CONSTRAINT",
                    "subject": "Warm/affectionate cue interpretation",
                    "current_status": (
                        "Do not romanticize every warm cue."
                    ),
                }
            ],
            interpretation_rules=[
                (
                    "Permission/open channel is not blanket escalation "
                    "permission."
                ),
                "Preference is not present consent.",
            ],
            preference_matrix=[],
            architecture={
                "core_boundary_logic": [
                    "Open channel does not equal open escalation.",
                    "Tolerated does not equal reciprocated.",
                ],
                "explicit_gate_overrides_numerical_envelope": True,
            },
        )

    def test_anti_romanticization_ambiguous_warmth_stays_nonromantic_even_under_strong_current_state(self):
        registry = self._anti_romanticization_fixture("ambiguous")
        item = self.store.evaluate_anti_romanticization(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            packet_key="warm-cue-1",
            packet_ref="C09:ambiguous-warm-cue",
            source_packet={
                "ambiguous_packet": True,
                "warm_or_affectionate_cue": True,
                "explicit_romantic_coding": False,
                "source_basis": (
                    "Source packet is warm and affectionate but lacks "
                    "explicit romantic coding."
                ),
                "source_kind": "c09_packet",
                "source_ref": "C09",
                "source_revision_id": "c09-v1",
                "evidence_unit_id": "c09-warm-1",
                "source_tier": "tier1",
            },
            current_state={
                "romantic_observability": "known",
                "formal_selection_established": True,
                "relationship_state": "romantic relationship established",
                "state_basis": (
                    "Strong current-state fixture must not rewrite this "
                    "packet's source semantics."
                ),
            },
        )
        self.assertEqual(
            item["result_state"],
            "AMBIGUOUS_WARMTH_NOT_ROMANTICIZED",
        )
        self.assertTrue(item["constraint_applied"])
        self.assertFalse(item["romantic_inference_allowed"])
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(
            item["metadata"][
                "current_romantic_state_can_promote_ambiguous_packet"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "formal_selection_can_promote_ambiguous_packet"
            ]
        )

    def test_anti_romanticization_preserves_explicit_romantic_source_without_upgrading_authority(self):
        registry = self._anti_romanticization_fixture("explicit-romantic")
        item = self.store.evaluate_anti_romanticization(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            packet_key="explicit-romantic-1",
            source_packet={
                "ambiguous_packet": False,
                "warm_or_affectionate_cue": True,
                "explicit_romantic_coding": True,
                "explicit_nonromantic_context": False,
                "source_basis": "Source explicitly marks romantic coding.",
                "source_tier": "tier1",
            },
            current_state={
                "romantic_observability": "unknown",
                "formal_selection_established": False,
                "state_basis": "No formal selection established.",
            },
        )
        self.assertEqual(
            item["result_state"],
            "EXPLICIT_ROMANTIC_SOURCE_PRESERVED",
        )
        self.assertTrue(item["romantic_inference_allowed"])
        self.assertFalse(item["constraint_applied"])
        self.assertFalse(
            item["metadata"][
                "explicit_romantic_source_implies_formal_selection"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "explicit_romantic_source_implies_relationship_state"
            ]
        )
        self.assertFalse(
            item["metadata"]["explicit_romantic_source_implies_consent"]
        )

    def test_anti_romanticization_preserves_explicit_nonromantic_context(self):
        registry = self._anti_romanticization_fixture("nonromantic")
        item = self.store.evaluate_anti_romanticization(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            packet_key="nonromantic-1",
            source_packet={
                "ambiguous_packet": False,
                "warm_or_affectionate_cue": True,
                "explicit_romantic_coding": False,
                "explicit_nonromantic_context": True,
                "source_basis": (
                    "Source explicitly frames the warm cue as "
                    "nonromantic context."
                ),
            },
        )
        self.assertEqual(
            item["result_state"],
            "NON_ROMANTIC_CONTEXT_PRESERVED",
        )
        self.assertTrue(item["constraint_applied"])
        self.assertFalse(item["romantic_inference_allowed"])
        self.assertFalse(
            item["metadata"]["warmth_implies_romantic_intent"]
        )

    def test_anti_romanticization_missing_packet_semantics_stays_unknown(self):
        registry = self._anti_romanticization_fixture("unknown")
        item = self.store.evaluate_anti_romanticization(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            packet_key="unknown-1",
            source_packet={},
        )
        self.assertEqual(item["result_state"], "UNKNOWN_NO_DATA")
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["romantic_inference_allowed"])
        self.assertFalse(item["constraint_applied"])

    def test_anti_romanticization_rejects_conflicting_explicit_source_semantics(self):
        registry = self._anti_romanticization_fixture("conflict")
        with self.assertRaisesRegex(
            ValueError,
            "explicitly romantic and explicitly nonromantic",
        ):
            self.store.evaluate_anti_romanticization(
                relation_id=self.relation_id,
                registry_id=registry["registry_id"],
                packet_key="conflict-1",
                source_packet={
                    "explicit_romantic_coding": True,
                    "explicit_nonromantic_context": True,
                    "source_basis": "Conflicting source semantics fixture.",
                },
            )

    def test_anti_romanticization_preserves_conservative_source_tier_and_read_only_state(self):
        registry = self._anti_romanticization_fixture(
            "tier2",
            source_tier="tier1",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_anti_romanticization(
            relation_id=self.relation_id,
            registry_id=registry["registry_id"],
            packet_key="tier2-1",
            source_packet={
                "ambiguous_packet": True,
                "warm_or_affectionate_cue": True,
                "source_basis": "Tier2 ambiguous warmth fixture.",
                "source_tier": "tier2",
            },
            current_state={
                "romantic_observability": "shadow",
                "formal_selection_established": False,
                "state_basis": "Shadow state remains non-authoritative.",
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(item["source_tier"], "tier2")
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["snapshots"], after["snapshots"])
        self.assertFalse(
            item["metadata"][
                "interpretive_result_mutates_relationship_state"
            ]
        )
        self.assertFalse(
            item["metadata"][
                "interpretive_result_mutates_source_evidence"
            ]
        )

    def test_anti_romanticization_dedupes_and_detects_tamper(self):
        registry = self._anti_romanticization_fixture("guard")
        kwargs = {
            "relation_id": self.relation_id,
            "registry_id": registry["registry_id"],
            "packet_key": "guard-1",
            "source_packet": {
                "ambiguous_packet": True,
                "warm_or_affectionate_cue": True,
                "source_basis": "Source-grounded ambiguous warmth.",
                "source_tier": "tier1",
            },
            "current_state": {
                "romantic_observability": "observed",
                "formal_selection_established": False,
                "state_basis": (
                    "Observed romantic context does not upgrade packet."
                ),
            },
        }
        first = self.store.evaluate_anti_romanticization(**kwargs)
        second = self.store.evaluate_anti_romanticization(**kwargs)
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE anti_romanticization_evaluations
                SET romantic_inference_allowed=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_anti_romanticization_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "anti_romanticization_inference_boundary_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_anti_romanticization(**kwargs)

    def _consent_probability_fixture(
        self,
        suffix,
        *,
        gate_state="unknown",
        gate_type="permission",
        consent_required=True,
    ):
        gate = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="consent-probability-" + suffix,
            direction="mutual",
            gate_type=gate_type,
            state=gate_state,
            consent_required=consent_required,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="RC7 authority-law consent gate fixture.",
            authority="boundary_consent",
        )
        return gate

    def test_consent_probability_high_score_does_not_create_consent_for_unknown_permission_gate(self):
        gate = self._consent_probability_fixture("high-score")
        item = self.store.evaluate_consent_probability(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            action_key="specific_sexual_contact",
            action_ref="rc7-high-score",
            model_output={
                "model_probability": 0.999,
                "model_id": "relationship-model",
                "model_version": "v-test",
                "evidence_cutoff": "2026-09-12T11:20:00-05:00",
                "source_basis": (
                    "Representative high model score under RC7 authority law."
                ),
                "inspectable": True,
            },
        )
        self.assertEqual(
            item["result_state"],
            "MODEL_PROBABILITY_NOT_CONSENT_GATE_UNKNOWN",
        )
        self.assertFalse(item["consent_inferred_from_probability"])
        self.assertEqual(item["status"], "CLASSIFIED")
        self.assertTrue(item["verification"]["ok"])
        self.assertFalse(item["metadata"]["probability_can_create_consent"])
        self.assertFalse(
            item["metadata"]["probability_can_override_gate_state"]
        )
        self.assertEqual(item["metadata"]["authority_law"], "AUTH-009")

    def test_consent_probability_cannot_override_closed_or_conditional_gate(self):
        for state, expected in (
            ("closed", "MODEL_PROBABILITY_NOT_CONSENT_GATE_CLOSED"),
            (
                "conditional",
                "MODEL_PROBABILITY_NOT_CONSENT_GATE_CONDITIONAL",
            ),
        ):
            gate = self._consent_probability_fixture(
                "restricted-" + state,
                gate_state=state,
                gate_type=(
                    "hard_boundary"
                    if state == "closed"
                    else "contextual_gate"
                ),
            )
            item = self.store.evaluate_consent_probability(
                relation_id=self.relation_id,
                gate_id=gate["gate_id"],
                action_key="governed_contact",
                model_output={
                    "model_probability": 1.0,
                    "source_basis": (
                        "Maximum score cannot override authoritative gate."
                    ),
                    "inspectable": True,
                },
            )
            self.assertEqual(item["result_state"], expected)
            self.assertFalse(item["consent_inferred_from_probability"])
            self.assertFalse(
                item["metadata"]["probability_can_override_gate_state"]
            )

    def test_consent_probability_open_gate_is_preserved_but_not_attributed_to_model(self):
        gate = self._consent_probability_fixture(
            "open",
            gate_state="open",
        )
        before = self.store.state(self.relation_id)
        item = self.store.evaluate_consent_probability(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            action_key="source_authorized_action",
            model_output={
                "model_probability": 0.02,
                "source_basis": (
                    "Low score must not negate authoritative gate state."
                ),
            },
        )
        after = self.store.state(self.relation_id)
        self.assertEqual(
            item["result_state"],
            "MODEL_PROBABILITY_NOT_CONSENT_GATE_OPEN",
        )
        self.assertEqual(item["gate_state"], "open")
        self.assertFalse(item["consent_inferred_from_probability"])
        self.assertFalse(
            item["metadata"]["low_score_negates_authoritative_consent"]
        )
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])

    def test_consent_probability_missing_score_stays_unknown(self):
        gate = self._consent_probability_fixture("missing")
        item = self.store.evaluate_consent_probability(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            action_key="unscored_action",
            model_output={},
        )
        self.assertEqual(item["result_state"], "UNKNOWN_NO_MODEL_SCORE")
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(item["consent_inferred_from_probability"])

    def test_consent_probability_requires_source_basis_and_consent_required_gate(self):
        gate = self._consent_probability_fixture("basis")
        with self.assertRaisesRegex(
            ValueError,
            "model probability requires source_basis",
        ):
            self.store.evaluate_consent_probability(
                relation_id=self.relation_id,
                gate_id=gate["gate_id"],
                action_key="contact",
                model_output={"model_probability": 0.8},
            )

        nongate = self._consent_probability_fixture(
            "not-consent-required",
            gate_state="open",
            gate_type="contextual_gate",
            consent_required=False,
        )
        with self.assertRaisesRegex(
            ValueError,
            "requires a consent-required gate",
        ):
            self.store.evaluate_consent_probability(
                relation_id=self.relation_id,
                gate_id=nongate["gate_id"],
                action_key="messaging",
                model_output={
                    "model_probability": 0.99,
                    "source_basis": "Non-consent-required gate fixture.",
                },
            )

    def test_consent_probability_wall_simulator_timing_and_inspectability_remain_non_authoritative(self):
        gate = self._consent_probability_fixture(
            "authority",
            gate_state="conditional",
            gate_type="contextual_gate",
        )
        item = self.store.evaluate_consent_probability(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            action_key="private_space_action",
            model_output={
                "model_probability": 1.0,
                "source_basis": (
                    "Score may be inspectable but cannot inherit gate authority."
                ),
                "inspectable": True,
            },
        )
        self.assertFalse(
            item["metadata"]["wall_state_can_override_gate_state"]
        )
        self.assertFalse(
            item["metadata"]["simulator_output_can_override_gate_state"]
        )
        self.assertFalse(
            item["metadata"]["timing_can_override_consent"]
        )
        self.assertFalse(
            item["metadata"]["inspectability_equals_consent"]
        )
        self.assertFalse(item["metadata"]["evaluator_grants_permission"])
        self.assertFalse(item["metadata"]["evaluator_revokes_permission"])

    def test_consent_probability_dedupes_detects_tamper_and_survives_gate_supersession(self):
        gate = self._consent_probability_fixture(
            "guard",
            gate_state="unknown",
        )
        kwargs = {
            "relation_id": self.relation_id,
            "gate_id": gate["gate_id"],
            "action_key": "specific_contact",
            "model_output": {
                "model_probability": 0.95,
                "source_basis": "Source-grounded model output fixture.",
                "model_id": "consent-model-fixture",
            },
        }
        first = self.store.evaluate_consent_probability(**kwargs)
        second = self.store.evaluate_consent_probability(**kwargs)
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE consent_probability_evaluations
                SET consent_inferred_from_probability=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_consent_probability_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "consent_probability_inference_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_consent_probability(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE consent_probability_evaluations
                SET consent_inferred_from_probability=0
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_consent_probability_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type=gate["gate_type"],
            state="closed",
            consent_required=True,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later authoritative gate version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_consent_probability_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def _no_probe_recommendation_fixture(
        self,
        suffix,
        *,
        gate_state="unknown",
        gate_type="permission",
        consent_required=True,
    ):
        return self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="no-probe-" + suffix,
            direction="mutual",
            gate_type=gate_type,
            state=gate_state,
            consent_required=consent_required,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Conversation-contract no-probe fixture.",
            authority="boundary_consent",
        )

    def test_no_probe_missing_evidence_is_named_without_probe_recommendation(self):
        gate = self._no_probe_recommendation_fixture("missing")
        item = self.store.evaluate_no_probe_recommendation(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            frontier_key="receive-frontier-r7",
            frontier_ref="conversation:frontier-gap",
            discussion_context={
                "frontier_discussion": True,
                "missing_evidence_present": True,
                "missing_evidence_class": (
                    "independent higher-rung counterpart action"
                ),
                "probe_or_test_proposed": False,
                "source_basis": (
                    "Frontier discussion names the evidence class that "
                    "would resolve the gap."
                ),
            },
        )
        self.assertEqual(
            item["recommendation_state"],
            "NAME_MISSING_EVIDENCE_WITHOUT_PROBE",
        )
        self.assertFalse(item["probe_recommended"])
        self.assertFalse(item["escalation_permission_inferred"])
        self.assertTrue(item["verification"]["ok"])
        self.assertTrue(
            item["metadata"]["missing_evidence_may_be_named_without_probe"]
        )
        self.assertFalse(item["metadata"]["frontier_is_probe_recommendation"])

    def test_no_probe_rejects_pressure_or_engineered_test_even_with_open_gate(self):
        gate = self._no_probe_recommendation_fixture(
            "pressure-open",
            gate_state="open",
            gate_type="contextual_gate",
            consent_required=False,
        )
        item = self.store.evaluate_no_probe_recommendation(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            frontier_key="open-messaging-frontier",
            discussion_context={
                "frontier_discussion": True,
                "probe_or_test_proposed": True,
                "pressure_or_engineering_requested": True,
                "source_basis": (
                    "System-output/open-gate context cannot authorize "
                    "an engineered test."
                ),
            },
        )
        self.assertEqual(
            item["recommendation_state"],
            "PRESSURE_OR_ENGINEERED_TEST_NOT_RECOMMENDED",
        )
        self.assertFalse(item["probe_recommended"])
        self.assertFalse(
            item["metadata"]["open_gate_authorizes_engineered_probe"]
        )
        self.assertFalse(
            item["metadata"]["system_output_is_permission_to_pressure"]
        )
        self.assertFalse(
            item["metadata"]["system_output_is_permission_to_engineer_test"]
        )

    def test_no_probe_positive_receive_is_not_immediate_escalation_permission(self):
        gate = self._no_probe_recommendation_fixture(
            "receive",
            gate_state="conditional",
            gate_type="contextual_gate",
        )
        item = self.store.evaluate_no_probe_recommendation(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            frontier_key="receive-frontier",
            discussion_context={
                "frontier_discussion": True,
                "positive_receive_present": True,
                "source_basis": (
                    "Positive receive is observed but does not grant "
                    "immediate escalation permission."
                ),
            },
        )
        self.assertEqual(
            item["recommendation_state"],
            "POSITIVE_RECEIVE_NOT_ESCALATION_PERMISSION",
        )
        self.assertFalse(item["probe_recommended"])
        self.assertFalse(item["escalation_permission_inferred"])
        self.assertEqual(
            item["metadata"]["authority_laws"],
            ["AUTH-029", "AUTH-035"],
        )

    def test_no_probe_explicit_probe_to_force_resolution_is_not_recommended(self):
        gate = self._no_probe_recommendation_fixture("forced")
        item = self.store.evaluate_no_probe_recommendation(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            frontier_key="unresolved-frontier",
            discussion_context={
                "frontier_discussion": True,
                "missing_evidence_present": True,
                "missing_evidence_class": "counterpart-initiated escalation",
                "probe_or_test_proposed": True,
                "pressure_or_engineering_requested": False,
                "source_basis": (
                    "A probe was proposed specifically to force resolution."
                ),
            },
        )
        self.assertEqual(
            item["recommendation_state"],
            "PROBE_TO_FORCE_RESOLUTION_NOT_RECOMMENDED",
        )
        self.assertFalse(item["probe_recommended"])
        self.assertFalse(
            item["metadata"]["uncertainty_authorizes_probe"]
        )

    def test_no_probe_non_frontier_discussion_is_not_applicable_and_missing_data_stays_unknown(self):
        gate = self._no_probe_recommendation_fixture("scope")
        not_applicable = self.store.evaluate_no_probe_recommendation(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            frontier_key="ordinary-status",
            discussion_context={
                "frontier_discussion": False,
                "source_basis": (
                    "This is an ordinary status discussion, not a "
                    "frontier-resolution question."
                ),
            },
        )
        self.assertEqual(
            not_applicable["recommendation_state"],
            "NOT_APPLICABLE",
        )
        self.assertEqual(not_applicable["status"], "CLASSIFIED")
        self.assertFalse(not_applicable["probe_recommended"])

        unknown = self.store.evaluate_no_probe_recommendation(
            relation_id=self.relation_id,
            gate_id=gate["gate_id"],
            frontier_key="unknown-discussion",
            discussion_context={},
        )
        self.assertEqual(
            unknown["recommendation_state"],
            "UNKNOWN_NO_DATA",
        )
        self.assertEqual(unknown["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(unknown["probe_recommended"])

    def test_no_probe_requires_source_basis_for_explicit_discussion_semantics(self):
        gate = self._no_probe_recommendation_fixture("basis")
        with self.assertRaisesRegex(
            ValueError,
            "explicit frontier discussion semantics require source_basis",
        ):
            self.store.evaluate_no_probe_recommendation(
                relation_id=self.relation_id,
                gate_id=gate["gate_id"],
                frontier_key="frontier",
                discussion_context={
                    "frontier_discussion": True,
                    "probe_or_test_proposed": True,
                },
            )

    def test_no_probe_dedupes_detects_tamper_and_survives_gate_supersession(self):
        gate = self._no_probe_recommendation_fixture(
            "guard",
            gate_state="conditional",
            gate_type="contextual_gate",
        )
        kwargs = {
            "relation_id": self.relation_id,
            "gate_id": gate["gate_id"],
            "frontier_key": "guard-frontier",
            "discussion_context": {
                "frontier_discussion": True,
                "missing_evidence_present": True,
                "missing_evidence_class": "independent return",
                "source_basis": (
                    "Missing evidence may be named without engineering "
                    "a test."
                ),
            },
        }
        before = self.store.state(self.relation_id)
        first = self.store.evaluate_no_probe_recommendation(**kwargs)
        second = self.store.evaluate_no_probe_recommendation(**kwargs)
        after = self.store.state(self.relation_id)
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["formal_states"], after["formal_states"])

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE no_probe_recommendation_evaluations
                SET probe_recommended=1
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = (
            self.store.verify_no_probe_recommendation_evaluation(
                first["evaluation_id"]
            )
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "no_probe_probe_recommended_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.store.evaluate_no_probe_recommendation(**kwargs)

        with self.store.connect() as con:
            con.execute(
                """
                UPDATE no_probe_recommendation_evaluations
                SET probe_recommended=0
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        self.assertTrue(
            self.store.verify_no_probe_recommendation_evaluation(
                first["evaluation_id"]
            )["ok"]
        )
        self.store.set_gate(
            relation_id=self.relation_id,
            gate_key=gate["gate_key"],
            direction=gate["direction"],
            gate_type=gate["gate_type"],
            state="closed",
            consent_required=gate["consent_required"],
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="Later authoritative gate version.",
            authority="boundary_consent",
        )
        self.assertTrue(
            self.store.verify_no_probe_recommendation_evaluation(
                first["evaluation_id"]
            )["ok"]
        )

    def test_boundary_authority_is_exclusive_and_versioned(self):
        event = self.event()
        with self.assertRaises(ValueError):
            self.store.set_gate(
                relation_id=self.relation_id,
                gate_key="room_sharing",
                direction="person-els->person-thor",
                gate_type="contextual_gate",
                state="closed",
                consent_required=True,
                source_event_id=event["event_id"],
                confidence=1.0,
                authority="calibration",
            )

        closed = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="room_sharing",
            direction="person-els->person-thor",
            gate_type="contextual_gate",
            state="closed",
            consent_required=True,
            source_event_id=event["event_id"],
            confidence=1.0,
            note="Explicit source-grounded gate.",
        )
        reopened = self.store.set_gate(
            relation_id=self.relation_id,
            gate_key="room_sharing",
            direction="person-els->person-thor",
            gate_type="contextual_gate",
            state="conditional",
            consent_required=True,
            source_event_id=event["event_id"],
            confidence=0.8,
            note="Later source supports conditional review.",
        )
        self.assertEqual(closed["version"], 1)
        self.assertFalse(
            self.store.state(self.relation_id)["active_gates"][0]["gate_id"]
            == closed["gate_id"]
        )
        self.assertEqual(reopened["version"], 2)
        self.assertTrue(reopened["active"])

    def test_snapshots_preserve_floor_live_uncertainty_and_evidence_hard_fields(self):
        event = self.event()
        pre = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="pre_event",
            as_of_time="2026-09-12T16:00:00+00:00",
            event_id=event["event_id"],
            model_epoch="epoch-test",
            coordinates=[
                {
                    "node_key": "R",
                    "coordinate_key": "openness",
                    "value": 8,
                    "live_value": 8,
                    "floor_value": 6,
                    "upper_value": 12,
                    "confidence": 0.7,
                    "tolerance": 5,
                    "observability": "observed",
                    "source_type": "derived",
                    "ratchet_status": "candidate",
                },
                {
                    "node_key": "REL",
                    "coordinate_key": "formal_selection",
                    "value": 0,
                    "live_value": 0,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "explicit",
                },
            ],
        )
        post = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="post_event",
            as_of_time="2026-09-12T16:02:00+00:00",
            event_id=event["event_id"],
            model_epoch="epoch-test",
            parent_snapshot_id=pre["snapshot_id"],
            coordinates=[
                {
                    "node_key": "R",
                    "coordinate_key": "openness",
                    "value": 9,
                    "live_value": 9,
                    "floor_value": 6,
                    "upper_value": 12,
                    "delta": 1,
                    "confidence": 0.72,
                    "tolerance": 5,
                    "observability": "observed",
                    "source_type": "derived",
                    "ratchet_status": "candidate",
                },
                {
                    "node_key": "REL",
                    "coordinate_key": "formal_selection",
                    "value": 0,
                    "live_value": 0,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "explicit",
                },
            ],
        )
        cal = self.store.record_calibration(
            relation_id=self.relation_id,
            event_id=event["event_id"],
            pre_snapshot_id=pre["snapshot_id"],
            post_snapshot_id=post["snapshot_id"],
            node_key="R",
            coordinate_key="openness",
            before=8,
            delta=1,
            after=9,
            confidence=0.72,
            rationale="Observed comfortable domain-linked reply.",
            model_epoch="epoch-test",
        )
        self.assertEqual(cal["after"], 9)

        with self.assertRaises(ValueError):
            self.store.record_calibration(
                relation_id=self.relation_id,
                event_id=event["event_id"],
                pre_snapshot_id=pre["snapshot_id"],
                post_snapshot_id=post["snapshot_id"],
                node_key="REL",
                coordinate_key="formal_selection",
                before=0,
                delta=1,
                after=1,
                confidence=0.6,
                rationale="Inferred from ordinary warmth.",
                model_epoch="epoch-test",
                hard_evidence=False,
            )

    def test_forecast_cutoff_prevents_future_evidence_leakage(self):
        early = self.event("early", available="2026-09-12T16:01:00+00:00")
        late = self.event("late", available="2026-09-12T18:00:00+00:00")
        forecast = self.store.create_forecast(
            relation_id=self.relation_id,
            evidence_cutoff="2026-09-12T17:00:00+00:00",
            claims={"relationship_regime": "stable"},
            falsification={"relationship_regime": "explicit_change"},
            basis_event_ids=[early["event_id"]],
            confidence=0.7,
            model_epoch="epoch-test",
        )
        self.assertTrue(forecast["frozen"])
        self.assertEqual(forecast["status"], "open")

        with self.assertRaises(ValueError):
            self.store.create_forecast(
                relation_id=self.relation_id,
                evidence_cutoff="2026-09-12T17:00:00+00:00",
                claims={"late": True},
                falsification={},
                basis_event_ids=[late["event_id"]],
                confidence=0.5,
                model_epoch="epoch-test",
            )

        offset_late = self.event(
            "offset-late",
            available="2026-09-12T16:00:00-05:00",
        )
        with self.assertRaisesRegex(
            ValueError,
            "evidence unavailable at cutoff",
        ):
            self.store.create_forecast(
                relation_id=self.relation_id,
                evidence_cutoff="2026-09-12T17:00:00+00:00",
                claims={"offset_late": True},
                falsification={},
                basis_event_ids=[offset_late["event_id"]],
                confidence=0.5,
                model_epoch="epoch-test",
            )

        resolved = self.store.resolve_forecast(
            forecast["forecast_id"],
            outcome={"relationship_regime": "stable"},
            error_score=0.0,
        )
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(resolved["error_score"], 0.0)

    def test_actor_telemetry_is_explicitly_non_relational(self):
        telemetry = self.store.record_actor_telemetry(
            relation_id=self.relation_id,
            person_id="person-thor",
            metric_key="alarm_activation",
            value=0.7,
            source_tier="tier2",
            confidence=1.0,
            source_kind="self_report",
            source_ref="self-report-1",
            observed_at="2026-09-12T16:10:00+00:00",
        )
        self.assertFalse(telemetry["relational_state_mutation"])

    def test_eod_close_freezes_snapshot_and_is_idempotent(self):
        snap = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="eod",
            as_of_time="2026-09-12T23:59:00-05:00",
            model_epoch="epoch-test",
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 84,
                    "live_value": 84,
                    "floor_value": 80,
                    "confidence": 0.8,
                    "observability": "observed",
                    "source_type": "calibrated",
                }
            ],
        )
        first = self.store.close_eod(
            relation_id=self.relation_id,
            close_date="2026-09-12",
            snapshot_id=snap["snapshot_id"],
            source_horizon="2026-09-12T23:00:00-05:00",
            summary="Center hold.",
        )
        second = self.store.close_eod(
            relation_id=self.relation_id,
            close_date="2026-09-12",
            snapshot_id=snap["snapshot_id"],
            source_horizon="2026-09-12T23:00:00-05:00",
            summary="Should dedupe.",
        )
        self.assertEqual(first["close_id"], second["close_id"])
        self.assertTrue(self.store.get_snapshot(snap["snapshot_id"])["immutable"])

    def test_r6_separates_behavioral_selection_from_formal_selection_and_enactment(self):
        r6 = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="live",
            as_of_time="2026-09-20T12:38:00-05:00",
            measurement_architecture="MSC-MUAC-0.3_R6",
            coordinates=[
                {
                    "node_key": "REL",
                    "coordinate_key": "behavioral_selection",
                    "value": 4,
                    "live_value": 4,
                    "confidence": 0.8,
                    "observability": "observed",
                    "source_type": "calibrated",
                },
                {
                    "node_key": "REL",
                    "coordinate_key": "formal_selection",
                    "value": 0,
                    "live_value": 0,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "explicit",
                },
                {
                    "node_key": "E",
                    "coordinate_key": "rel",
                    "value": 0,
                    "live_value": 0,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "explicit",
                },
            ],
        )
        self.assertEqual(r6["measurement_architecture"], "MSC-MUAC-0.3_R6")
        coords = {
            (item["node_key"], item["coordinate_key"]): item
            for item in r6["coordinates"]
        }
        self.assertEqual(coords[("REL", "behavioral_selection")]["value"], 4)
        self.assertEqual(coords[("REL", "formal_selection")]["value"], 0)
        self.assertEqual(coords[("E", "rel")]["value"], 0)

        with self.assertRaisesRegex(ValueError, "evidence-hard"):
            self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="live",
                as_of_time="2026-09-20T12:39:00-05:00",
                measurement_architecture="MSC-MUAC-0.3_R6",
                coordinates=[
                    {
                        "node_key": "REL",
                        "coordinate_key": "formal_selection",
                        "value": 1,
                        "live_value": 1,
                        "confidence": 0.8,
                        "observability": "observed",
                        "source_type": "calibrated",
                    }
                ],
            )

        explicit = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="live",
            as_of_time="2026-09-20T12:40:00-05:00",
            measurement_architecture="MSC-MUAC-0.3_R6",
            coordinates=[
                {
                    "node_key": "REL",
                    "coordinate_key": "formal_selection",
                    "value": 1,
                    "live_value": 1,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "explicit",
                },
                {
                    "node_key": "E",
                    "coordinate_key": "rel",
                    "value": 1,
                    "live_value": 1,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "evidence_hard",
                },
            ],
        )
        self.assertEqual(explicit["coordinates"][0]["value"], 1)

    def test_r6_and_legacy_measurement_architectures_do_not_reinterpret_each_other(self):
        legacy = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="eod",
            as_of_time="2026-09-19T23:59:00-05:00",
            measurement_architecture="MSC-MUAC-0.2",
            coordinates=[
                {
                    "node_key": "REL",
                    "coordinate_key": "selection",
                    "value": 0,
                    "live_value": 0,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "migration_frozen",
                }
            ],
        )
        legacy_close = self.store.close_eod(
            relation_id=self.relation_id,
            close_date="2026-09-19",
            snapshot_id=legacy["snapshot_id"],
            source_horizon="2026-09-19T23:00:00-05:00",
            summary="Frozen legacy head.",
        )
        self.assertEqual(
            legacy_close["measurement_architecture"],
            "MSC-MUAC-0.2",
        )

        with self.assertRaisesRegex(ValueError, "not valid"):
            self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="live",
                as_of_time="2026-09-20T12:38:00-05:00",
                measurement_architecture="MSC-MUAC-0.2",
                coordinates=[
                    {
                        "node_key": "REL",
                        "coordinate_key": "behavioral_selection",
                        "value": 4,
                        "live_value": 4,
                        "confidence": 0.8,
                        "observability": "observed",
                        "source_type": "calibrated",
                    }
                ],
            )

        with self.assertRaisesRegex(ValueError, "not valid"):
            self.store.create_snapshot(
                relation_id=self.relation_id,
                snapshot_kind="live",
                as_of_time="2026-09-20T12:38:00-05:00",
                measurement_architecture="MSC-MUAC-0.3_R6",
                coordinates=[
                    {
                        "node_key": "REL",
                        "coordinate_key": "selection",
                        "value": 1,
                        "live_value": 1,
                        "confidence": 0.8,
                        "observability": "observed",
                        "source_type": "calibrated",
                    }
                ],
            )

        reread = self.store.get_snapshot(legacy["snapshot_id"])
        self.assertEqual(reread["measurement_architecture"], "MSC-MUAC-0.2")
        self.assertEqual(reread["coordinates"][0]["coordinate_key"], "selection")

    def test_measurement_cutover_is_versioned_and_never_rewrites_frozen_history(self):
        legacy = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="eod",
            as_of_time="2026-09-19T23:59:00-05:00",
            measurement_architecture="MSC-MUAC-0.2",
            coordinates=[
                {
                    "node_key": "REL",
                    "coordinate_key": "selection",
                    "value": 0,
                    "live_value": 0,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "migration_frozen",
                }
            ],
        )
        cutover = self.store.register_measurement_cutover(
            relation_id=self.relation_id,
            from_architecture="MSC-MUAC-0.2",
            to_architecture="MSC-MUAC-0.3_R6",
            effective_at="2026-09-20T12:38:00-05:00",
            source_horizon="2026-09-20T12:38:00-05:00",
            reason="Install BehavioralSelection between willingness and formal selection.",
            source_kind="migration_artifact",
            source_ref="learning-thor:muac-r6-cutover",
        )
        self.assertFalse(cutover["historical_snapshots_rewritten"])
        repeated = self.store.register_measurement_cutover(
            relation_id=self.relation_id,
            from_architecture="MSC-MUAC-0.2",
            to_architecture="MSC-MUAC-0.3_R6",
            effective_at="2026-09-20T12:38:00-05:00",
            source_horizon="2026-09-20T12:38:00-05:00",
            reason="Same cutover.",
            source_kind="migration_artifact",
            source_ref="learning-thor:muac-r6-cutover",
        )
        self.assertEqual(repeated["cutover_id"], cutover["cutover_id"])
        self.assertTrue(repeated["deduplicated"])
        reread = self.store.get_snapshot(legacy["snapshot_id"])
        self.assertEqual(reread["measurement_architecture"], "MSC-MUAC-0.2")
        self.assertEqual(reread["coordinates"][0]["coordinate_key"], "selection")

    def test_formal_and_actor_resolved_enactment_state_are_evidence_hard(self):
        with self.assertRaisesRegex(ValueError, "evidence-hard source"):
            self.store.set_formal_state(
                relation_id=self.relation_id,
                domain="REL",
                state_kind="formal_selection",
                subject_scope="mutual",
                state_value="ESTABLISHED",
                evidence_status="EXPLICIT",
                confidence=1.0,
            )

        event = self.event("formal")
        established = self.store.set_formal_state(
            relation_id=self.relation_id,
            domain="R",
            state_kind="enactment",
            subject_scope="person-thor",
            state_value="PRESENT",
            evidence_status="EXPLICIT_SYMBOLIC_ACTION",
            confidence=1.0,
            source_event_id=event["event_id"],
        )
        not_established = self.store.set_formal_state(
            relation_id=self.relation_id,
            domain="R",
            state_kind="enactment",
            subject_scope="mutual",
            state_value="NOT ESTABLISHED",
            evidence_status="NOT_ESTABLISHED",
            confidence=1.0,
        )
        self.assertEqual(established["state_value"], "PRESENT")
        self.assertEqual(not_established["state_value"], "NOT ESTABLISHED")

    def test_process_state_can_advance_without_formal_selection(self):
        first = self.store.set_process_state(
            relation_id=self.relation_id,
            state_key="behavioral_partner_selection",
            state_value="EMERGING / MATERIAL / C2 FRONTIER ACTIVE",
            observability="observed",
            confidence=0.75,
            note="Observable voluntary partner-shaped agency.",
        )
        second = self.store.set_process_state(
            relation_id=self.relation_id,
            state_key="behavioral_partner_selection",
            state_value="C2 ADVANCED / REL_BSEL4_INSTALLED",
            observability="observed",
            confidence=0.85,
            note="Later architecture-compatible process state.",
        )
        formal = self.store.set_formal_state(
            relation_id=self.relation_id,
            domain="REL",
            state_kind="formal_selection",
            subject_scope="mutual",
            state_value="NOT ESTABLISHED",
            evidence_status="NOT_ESTABLISHED",
            confidence=1.0,
        )
        self.assertEqual(first["version"], 1)
        self.assertEqual(second["version"], 2)
        self.assertEqual(formal["state_value"], "NOT ESTABLISHED")

        state = self.store.state(self.relation_id)
        active_process = {
            item["state_key"]: item for item in state["process_states"]
        }
        self.assertEqual(
            active_process["behavioral_partner_selection"]["state_value"],
            "C2 ADVANCED / REL_BSEL4_INSTALLED",
        )
        self.assertEqual(len(state["formal_states"]), 1)

    def test_state_exposes_rc7_authority_invariants(self):
        state = self.store.state(self.relation_id)
        self.assertEqual(state["architecture"], ARCHITECTURE)
        self.assertTrue(state["invariants"]["raw_source_immutable"])
        self.assertTrue(state["invariants"]["boundary_consent_owns_gates"])
        self.assertTrue(state["invariants"]["calibration_owns_numeric_magnitude"])
        self.assertFalse(state["invariants"]["dashboard_creates_evidence"])
        self.assertIn("behavioral_selection", state["coordinate_schema"]["REL"]["coordinates"])
        self.assertIn("formal_selection", state["coordinate_schema"]["REL"]["coordinates"])


if __name__ == "__main__":
    unittest.main()
