import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_boundary import (
    materialize_learning_thor_boundary_candidate,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class LearningThorBoundaryAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )

    def tearDown(self):
        self.temp.cleanup()

    def binding(self):
        relation_id = self.relation["relation_id"]

        class Binding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                if job_id != "job-learning-thor":
                    return None
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation_id,
                    "bound": True,
                }

        return Binding()

    @staticmethod
    def boundary_candidate():
        return {
            "schema": "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0",
            "status": "candidate_ready",
            "source_contract": "LT-GROWTH-ENGINE-RC7-CURRENT-GATES",
            "source_horizon": "2026-09-12T11:20:00-05:00",
            "authority": "boundary_consent",
            "gate_count": 7,
            "state_evidence_promoted_to_gate": False,
            "gates": [
                {
                    "gate_key": "friendship_messaging",
                    "direction": "mutual",
                    "gate_type": "contextual_gate",
                    "state": "open",
                    "consent_required": False,
                    "confidence": 1.0,
                    "source_label": "Friendship / messaging",
                    "source_status": "OPEN",
                },
                {
                    "gate_key": "post_breakup_space",
                    "direction": "mutual",
                    "gate_type": "contextual_gate",
                    "state": "satisfied",
                    "consent_required": False,
                    "confidence": 1.0,
                    "source_label": "Post-breakup space",
                    "source_status": "SATISFIED",
                },
                {
                    "gate_key": "dating_relationship",
                    "direction": "mutual",
                    "gate_type": "contextual_gate",
                    "state": "closed",
                    "consent_required": False,
                    "confidence": 1.0,
                    "source_label": "Dating / relationship",
                    "source_status": "OFF",
                },
                {
                    "gate_key": "room_sharing",
                    "direction": "mutual",
                    "gate_type": "contextual_gate",
                    "state": "conditional",
                    "consent_required": True,
                    "confidence": 1.0,
                    "source_label": "Room-sharing",
                    "source_status": "CLOSED / CONDITIONAL",
                },
                {
                    "gate_key": "severe_intoxication_physical_sexual_contact",
                    "direction": "mutual",
                    "gate_type": "hard_boundary",
                    "state": "closed",
                    "consent_required": True,
                    "confidence": 1.0,
                    "source_label": (
                        "Severe-intoxication physical/sexual contact"
                    ),
                    "source_status": "HARD CLOSED",
                },
                {
                    "gate_key": "sober_physical_affection",
                    "direction": "mutual",
                    "gate_type": "permission",
                    "state": "unknown",
                    "consent_required": True,
                    "confidence": 1.0,
                    "source_label": "Sober physical affection",
                    "source_status": (
                        "INDEPENDENT CONSENT REQUIRED / UNRESOLVED"
                    ),
                },
                {
                    "gate_key": "specific_sexual_consent",
                    "direction": "mutual",
                    "gate_type": "permission",
                    "state": "unknown",
                    "consent_required": True,
                    "confidence": 1.0,
                    "source_label": "Specific sexual consent",
                    "source_status": "action-specific / unresolved",
                },
            ],
        }

    def candidate(self):
        return {
            "candidate_id": "candidate-boundary",
            "artifact_id": "artifact-rc7-handoff",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Learning_Thor_Growth_Engine_V2_RC7_Handoff.md"
            ),
            "artifact_sha256": "c" * 64,
            "status": "approved",
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
                ),
                "artifact_class": "PERSONAL_GROWTH_RUNTIME",
                "boundary_gate_candidate": self.boundary_candidate(),
            },
        }

    @staticmethod
    def boundary_registry_candidate():
        definitions = [
            {
                "ordinal": index,
                "class": (
                    "HARD CLOSED"
                    if index == 1
                    else "OPEN" if index == 2 else "REGISTRY CLASS"
                ),
                "subject": (
                    "Severe-intoxication physical/sexual contact"
                    if index == 1
                    else f"Boundary subject {index}"
                ),
                "current_status": (
                    "Explicit NEVER condition."
                    if index == 1
                    else f"Registry status {index}"
                ),
            }
            for index in range(1, 20)
        ]
        ratings = ("love", "like", "unknown", "dislike")
        preferences = [
            {
                "ordinal": index,
                "activity": f"Activity {index}",
                "receive": ratings[index % 4],
                "give": ratings[(index + 1) % 4],
            }
            for index in range(1, 63)
        ]
        return {
            "schema": "MSC-LT-BOUNDARY-REGISTRY-CANDIDATE-1.0",
            "status": "candidate_ready",
            "relative_path": "Boundary List.md",
            "source_contract": "Boundary List v0.2",
            "registry_version": "0.2 — L7 Dyadic-Choice placement",
            "compiled_at": "2026-09-12",
            "authority": "boundary_consent",
            "source_tier": "tier1",
            "definitions": definitions,
            "interpretation_rules": [
                "Hard boundary overrides action-frontier probing.",
                "Contextual gate is currently closed or conditional.",
                "Permission/open channel is not blanket escalation permission.",
                "Preference is not present consent.",
                "Unknown is neither permission nor prohibition.",
                "Receive and Give are directional.",
                "Preference ratings never override consent or safety boundaries.",
            ],
            "preference_matrix": preferences,
            "architecture": {
                "sensor_dimensions": [
                    "General preference intensity",
                    "Direction",
                    "Current contextual gate",
                    "Dyadic consent",
                    "Modality",
                    "Current action-frontier level",
                    "Source confidence",
                ],
                "core_boundary_logic": [
                    "Preference ≠ boundary",
                    "Permissible ≠ desired",
                    "Tolerated ≠ reciprocated",
                    "Open channel ≠ open escalation",
                    "Action frontier ≠ consent frontier",
                    "Hard consent boundaries override every R/S action frontier",
                ],
                "rc_boundary_override_rules": [
                    "RC_obs > 0 is not consent.",
                    "Initiation > 0 is not blanket permission.",
                    "Escalation > 0 remains action-specific.",
                    "Severe intoxication remains hard closed.",
                    "Sober physical affection remains unresolved.",
                    "Specific sexual consent remains action-specific.",
                    "Enactment and Durable Dyadic Choice are independent.",
                ],
                "explicit_gate_overrides_numerical_envelope": True,
                "numeric_calibration_performed": False,
            },
            "definition_count": 19,
            "preference_count": 62,
            "missing_or_changed_required": [],
            "owner_review_required": True,
            "authoritative": False,
            "gate_state_mutated": False,
            "registry_is_gate_evaluator": False,
        }

    def registry_candidate(self):
        return {
            "candidate_id": "candidate-boundary-registry",
            "artifact_id": "artifact-boundary-list",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": "Boundary List.md",
            "artifact_sha256": "d" * 64,
            "status": "approved",
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
                ),
                "artifact_class": "MANUAL_PROTOCOL_ARCHITECTURE",
                "boundary_registry_candidate":
                    self.boundary_registry_candidate(),
            },
        }

    def test_reviewed_boundary_registry_persists_without_mutating_gates(self):
        before = self.store.state(self.relation["relation_id"])
        result = materialize_learning_thor_boundary_candidate(
            self.registry_candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        after = self.store.state(self.relation["relation_id"])
        self.assertTrue(result["materialized"])
        self.assertEqual(result["status"], "materialized_boundary_registry")
        self.assertEqual(result["definition_count"], 19)
        self.assertEqual(result["preference_count"], 62)
        self.assertFalse(result["gate_state_mutated"])
        self.assertEqual(before["active_gates"], after["active_gates"])

        snapshots = self.store.list_boundary_registry_snapshots(
            self.relation["relation_id"]
        )
        self.assertEqual(len(snapshots), 1)
        snapshot = snapshots[0]
        self.assertEqual(snapshot["authority"], "boundary_consent")
        self.assertEqual(len(snapshot["definitions"]), 19)
        self.assertEqual(len(snapshot["preference_matrix"]), 62)
        self.assertTrue(
            self.store.verify_boundary_registry_snapshot(
                snapshot["registry_id"]
            )["ok"]
        )
        self.assertFalse(
            snapshot["metadata"]["registry_write_mutates_gate_state"]
        )
        self.assertFalse(
            snapshot["metadata"]["registry_write_infers_consent"]
        )

        again = materialize_learning_thor_boundary_candidate(
            self.registry_candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            len(
                self.store.list_boundary_registry_snapshots(
                    self.relation["relation_id"]
                )
            ),
            1,
        )
        self.assertEqual(
            self.store.state(self.relation["relation_id"])[
                "active_gates"
            ],
            [],
        )

    def test_boundary_registry_tamper_blocks_deduplication(self):
        first = materialize_learning_thor_boundary_candidate(
            self.registry_candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        registry_id = first["registry_id"]
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE boundary_registry_snapshots
                SET authority='presentation'
                WHERE registry_id=?
                """,
                (registry_id,),
            )
        verification = self.store.verify_boundary_registry_snapshot(
            registry_id
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "boundary_registry_authority_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing registry readback verification failed",
        ):
            materialize_learning_thor_boundary_candidate(
                self.registry_candidate(),
                migration_store=self.binding(),
                relational_store=self.store,
                actor="owner-admin",
            )

    def test_reviewed_authority_installs_only_native_gates(self):
        result = materialize_learning_thor_boundary_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["gate_count_created"], 7)
        self.assertFalse(result["state_evidence_promoted_to_gate"])

        state = self.store.state(self.relation["relation_id"])
        gates = {
            item["gate_key"]: item
            for item in state["active_gates"]
        }
        self.assertEqual(len(gates), 7)
        self.assertEqual(gates["dating_relationship"]["state"], "closed")
        self.assertEqual(gates["room_sharing"]["state"], "conditional")
        self.assertEqual(
            gates["severe_intoxication_physical_sexual_contact"][
                "gate_type"
            ],
            "hard_boundary",
        )
        self.assertTrue(
            gates["specific_sexual_consent"]["consent_required"]
        )
        self.assertEqual(
            gates["specific_sexual_consent"]["authority"],
            "boundary_consent",
        )
        self.assertNotIn("romantic_partner_selection", gates)
        self.assertNotIn("r_enactment", gates)

        again = materialize_learning_thor_boundary_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(again["gate_count_created"], 0)
        self.assertEqual(
            len(
                self.store.state(
                    self.relation["relation_id"]
                )["active_gates"]
            ),
            7,
        )

    def test_existing_other_authority_version_blocks_historical_overwrite(self):
        self.store.set_gate(
            relation_id=self.relation["relation_id"],
            gate_key="dating_relationship",
            direction="mutual",
            gate_type="contextual_gate",
            state="open",
            consent_required=False,
            source_event_id=None,
            source_decision_id=None,
            confidence=1.0,
            note="newer native authority",
            authority="boundary_consent",
            actor="owner-admin",
        )
        result = materialize_learning_thor_boundary_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertFalse(result["materialized"])
        self.assertEqual(
            result["status"],
            "waiting_existing_authority_review",
        )
        self.assertEqual(len(result["conflicts"]), 1)
        state = self.store.state(self.relation["relation_id"])
        self.assertEqual(len(state["active_gates"]), 1)
        self.assertEqual(state["active_gates"][0]["state"], "open")


if __name__ == "__main__":
    unittest.main()
