import json
import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_content_analysis import analyze_content


class IngestContentAnalysisTests(unittest.TestCase):
    def test_json_engine_config_is_structurally_parsed_and_secrets_are_redacted(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "engine-config.json"
            path.write_text(
                """{
  "engine": {"name": "Thor Decoder", "build_type": "local"},
  "runtime": {"model": "example-model", "enabled": true},
  "api_token": "do-not-copy-this",
  "nested": {"password": "also-secret", "workers": 4}
}""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="engines/thor-decoder/engine-config.json",
                media_type="application/json",
            )
            self.assertEqual(result["status"], "parsed")
            self.assertEqual(result["parser"], "json")
            self.assertTrue(result["complete_file"])
            self.assertFalse(result["raw_text_copied_to_metadata"])
            self.assertTrue(result["secret_like_values_redacted"])
            self.assertTrue(result["system_definition_candidate"])
            self.assertIn("engine", result["system_signals"])
            values = result["structure"]["safe_scalar_values"]
            self.assertEqual(values["engine.name"], "Thor Decoder")
            self.assertEqual(values["runtime.enabled"], True)
            self.assertEqual(values["api_token"], "[REDACTED_SECRET_LIKE_KEY]")
            self.assertEqual(
                values["nested.password"],
                "[REDACTED_SECRET_LIKE_KEY]",
            )
            self.assertNotIn("do-not-copy-this", str(result))
            self.assertNotIn("also-secret", str(result))


    def test_json_conversation_extracts_text_and_people_without_promoting_identity(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "conversation.json"
            path.write_text(
                """{
  "title": "Planning chat",
  "messages": [
    {"author": {"name": "Thor"}, "content": {"parts": ["Ship the ingest fix first."]}},
    {"author": {"name": "Els"}, "content": {"parts": ["Then verify Memory and World."]}}
  ],
  "api_token": "do-not-copy-this"
}""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="raw_project/conversation.json",
                media_type="application/json",
            )
            self.assertEqual(result["status"], "parsed")
            self.assertTrue(result["review_candidate_text_extracted"])
            self.assertIn("Ship the ingest fix first.", result["document_candidate"]["text"])
            self.assertIn("Then verify Memory and World.", result["document_candidate"]["text"])
            self.assertNotIn("do-not-copy-this", str(result))
            people = {item["raw_text"]: item for item in result["person_candidates"]}
            self.assertIn("Thor", people)
            self.assertIn("Els", people)
            self.assertEqual(people["Thor"]["relationship_role"], "author")
            self.assertFalse(result["document_candidate"]["authoritative"])

    def test_structured_message_redacts_secret_like_lines(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "message.json"
            path.write_text(
                json.dumps({
                    "messages": [{
                        "content": {
                            "parts": [
                                "safe line\napi_token: do-not-store\nstill safe"
                            ]
                        }
                    }]
                }),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="message.json",
                media_type="application/json",
            )
            document = result["document_candidate"]
            self.assertIn("safe line", document["text"])
            self.assertIn("still safe", document["text"])
            self.assertNotIn("do-not-store", document["text"])
            self.assertEqual(document["secret_like_lines_redacted"], 1)

    def test_python_module_extracts_symbols_without_copying_source(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "decoder_engine.py"
            source = (
                "import json\n"
                "from pathlib import Path\n"
                "ENGINE_NAME = 'Thor'\n"
                "class DecoderEngine:\n"
                "    def decode(self, payload):\n"
                "        return payload\n"
            )
            path.write_text(source, encoding="utf-8")
            result = analyze_content(
                path,
                relative_path="engines/decoder_engine.py",
                media_type="text/x-python",
            )
            self.assertEqual(result["status"], "parsed")
            self.assertEqual(result["parser"], "python-ast")
            self.assertIn("DecoderEngine", result["symbols"]["classes"])
            self.assertIn("decode", result["symbols"]["functions"])
            self.assertIn("ENGINE_NAME", result["symbols"]["assignments"])
            self.assertTrue(result["system_definition_candidate"])
            self.assertNotIn(source, str(result))

    def test_markdown_extracts_bounded_review_candidate_and_redacts_secret_lines(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Learning Thor Notes.md"
            path.write_text(
                "# Calibration notes\n"
                "BehavioralSelection is distinct from FormalSelection.\n"
                "api_token: super-secret-value\n"
                "OperationalWall is not the CalibrationOverlay.\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="raw_project/Learning Thor Notes.md",
                media_type="text/markdown",
            )
            self.assertEqual(result["status"], "profiled")
            self.assertTrue(result["review_candidate_text_extracted"])
            candidate = result["document_candidate"]
            self.assertFalse(candidate["authoritative"])
            self.assertEqual(candidate["review_state"], "candidate_only")
            self.assertIn(
                "BehavioralSelection is distinct from FormalSelection.",
                candidate["text"],
            )
            self.assertIn(
                "OperationalWall is not the CalibrationOverlay.",
                candidate["text"],
            )
            self.assertNotIn("super-secret-value", candidate["text"])
            self.assertNotIn("api_token", candidate["text"])
            self.assertEqual(candidate["secret_like_lines_redacted"], 1)

    def test_learning_thor_current_heads_extracts_reviewable_control_state(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_Current_Heads.json"
            path.write_text(
                json.dumps({
                    "schema": "LT-GE-CURRENT-HEADS-1.1",
                    "as_of_local_date": "2026-09-24",
                    "timezone": "America/Chicago",
                    "status": "FORMAL_EOD_CLOSED / LT-MUAC-0.3_R6_ACTIVE",
                    "formal_eod_head": {
                        "date": "2026-09-24",
                        "measurement_architecture": "LT-MUAC-0.3_R6",
                        "state": {
                            "Aff": "98 ±2",
                            "R": [54, 22, 19, 13, 3],
                            "S": [16, 10, 9, 5, 1],
                            "REL_FORMAL_STATUS": "OFF",
                        },
                    },
                    "api_token": "must-not-survive",
                }),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Growth Engine Runtime/State/GE_Current_Heads.json"
                ),
                media_type="application/json",
            )
            candidate = result["learning_thor_control_state_candidate"]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(
                candidate["schema"],
                "LT-GE-CURRENT-HEADS-1.1",
            )
            self.assertFalse(candidate["authoritative"])
            self.assertTrue(candidate["owner_review_required"])
            self.assertEqual(
                candidate["data"]["formal_eod_head"]["state"]["R"],
                [54, 22, 19, 13, 3],
            )
            self.assertNotIn("api_token", candidate["data"])
            self.assertNotIn("must-not-survive", str(candidate))

    def test_learning_thor_eod_close_preserves_nested_vectors_for_review(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_EOD_Close_2026-09-15.json"
            path.write_text(
                json.dumps({
                    "schema": "LT-GE-EOD-CLOSE-1.2",
                    "date": "2026-09-15",
                    "close_id": "GE-EOD-2026-09-15",
                    "source_horizon": "2026-09-15T16:46:00-05:00",
                    "formal_wall": {
                        "Aff": "91 ±2",
                        "R": [51, 19, 16, 10, 3],
                        "S": [14, 7, 6, 4, 1],
                        "E_R": 0,
                        "E_S": 0,
                    },
                    "runtime_state_commit_status": "PASS_VERIFIED",
                    "final_close_receipt": "GE-EOD-2026-09-15-CLOSE-01",
                }),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Growth Engine Runtime/EOD/"
                    "GE_EOD_Close_2026-09-15.json"
                ),
                media_type="application/json",
            )
            candidate = result["learning_thor_control_state_candidate"]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(candidate["data"]["date"], "2026-09-15")
            self.assertEqual(
                candidate["data"]["formal_wall"]["S"],
                [14, 7, 6, 4, 1],
            )

    def test_calibration_state_uses_bounded_lineage_candidate_only(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_Calibration_State.json"
            path.write_text(
                json.dumps({
                    "schema": "LT-GE-CALIBRATION-STATE-1.0",
                    "status": "ACTIVE_VALIDATED_BASELINE",
                    "active_action_threshold_calibration": {
                        "name": "Learning_Thor_RS_Action_Threshold_Calibration_v0.8.md",
                        "file_id": "file-calibration-v08",
                        "status": "VALIDATED_AND_PROMOTED",
                        "version": "LT-RS-CAL-0.8",
                        "semantic_schema": "LT-RS-ACTION-SEM-0.1",
                        "timeline_horizon": "2026-09-12T15:57:00-05:00",
                    },
                    "validation": {
                        "historical_replay": "PASS",
                        "monotonic_S_lattice": "PASS",
                        "promotion_status": "VALIDATED_AND_PROMOTED",
                    },
                    "live_validation_overlay": {
                        "messages": ["private source text must stay review-only"]
                    },
                }),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Growth Engine Runtime/Calibration/"
                    "GE_Calibration_State.json"
                ),
                media_type="application/json",
            )
            self.assertIsNone(
                result["learning_thor_control_state_candidate"]
            )
            candidate = result[
                "learning_thor_calibration_state_candidate"
            ]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertTrue(candidate["bounded_lineage_only"])
            self.assertEqual(
                candidate["data"][
                    "active_action_threshold_calibration"
                ]["version"],
                "LT-RS-CAL-0.8",
            )
            self.assertNotIn("live_validation_overlay", candidate["data"])
            self.assertNotIn("private source text", str(candidate))

    def test_rc7_handoff_extracts_boundary_authority_not_state_evidence(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Learning_Thor_Growth_Engine_V2_RC7_Handoff.md"
            path.write_text(
                """# Learning Thor — Growth Engine V2.0-RC7 Canonical Handoff

**Status:** ARCHITECTURE FROZEN / ACCEPTED
**Current production-compatible checkpoint:** Sept. 12 through 11:20 CDT

### Boundary & Consent Engine
Sole authority for hard boundaries, consent requirements, reopening/closure, and gate state.

## 16. Current Gates

- Friendship / messaging: OPEN
- Post-breakup space: SATISFIED
- Dating / relationship: OFF
- Romantic partner selection: NOT DEMONSTRATED
- R-domain Selection: MAINTAINED > 0
- Room-sharing: CLOSED / CONDITIONAL
- Severe-intoxication physical/sexual contact: HARD CLOSED
- Sober physical affection: INDEPENDENT CONSENT REQUIRED / UNRESOLVED
- Specific sexual consent: action-specific / unresolved
- R Enactment: 0
- S Enactment: 0

---

## 17. Sept. 12 Native-Cutover Anchor
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result["learning_thor_boundary_gate_candidate"]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(candidate["gate_count"], 7)
            keys = {item["gate_key"] for item in candidate["gates"]}
            self.assertIn("specific_sexual_consent", keys)
            self.assertNotIn("romantic_partner_selection", keys)
            self.assertFalse(candidate["state_evidence_promoted_to_gate"])
            self.assertEqual(
                candidate["excluded_non_authority_lines"]["R Enactment"],
                "0",
            )

    def test_boundary_list_extracts_registry_without_gate_execution(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Boundary List.md"
            definitions = [
                ("HARD CLOSED", "Severe intoxication", "Explicit NEVER condition."),
                ("L7 STATUS REFERENCE", "Durable dyadic choice", "L7 DC = OFF."),
                ("CURRENTLY CLOSED / CONDITIONAL", "Room sharing", "No reopening observed."),
                ("RESET TRIGGER", "Dependency behavior", "Return resets repair."),
                ("CONDITIONAL EXPECTATION", "Self regulation", "Independence required."),
                ("BEHAVIORAL EXPECTATION", "Overwhelm management", "Communicate clearly."),
                ("OPEN", "Friendship", "Explicitly wanted."),
                ("OPEN", "Messaging", "Explicitly open."),
                ("SATISFIED / OPENED", "Space request", "Satisfied."),
                ("OPEN", "Shared event presence", "Planned."),
                ("PERMISSIBLE FRAME", "Low pressure connection", "Accepted frame only."),
                ("TOLERATED INSTANCE", "Attraction statement", "Not blanket permission."),
                ("GENERAL PERMISSIVE SIGNAL", "Attention and flirting", "General only."),
                ("INTERPRETIVE CONSTRAINT", "Warm cues", "Do not romanticize every cue."),
                ("FORMAT CONSTRAINT", "Long distance commitment", "Disfavored."),
                ("UNKNOWN / INDEPENDENT CONSENT REQUIRED", "Sober physical affection", "Unknown."),
                ("UNKNOWN / NOT REOPENED", "Future dating", "Requires new evidence."),
                ("UNKNOWN / NOT REOPENED", "Future room sharing", "Requires new evidence."),
                ("EMPIRICAL / PENDING", "Action levels", "Frontier is not permission."),
            ]
            inventory_rows = "\n".join(
                f"| {cls} | {subject} | {status} |"
                for cls, subject, status in definitions
            )
            ratings = ["❤️", "👍", "?", "👎"]
            preference_rows = "\n".join(
                f"| Activity {i} | {ratings[i % 4]} | {ratings[(i + 1) % 4]} |"
                for i in range(1, 63)
            )
            path.write_text(
                f"""# Learning Thor — Boundary List

**Version:** 0.2 — L7 Dyadic-Choice placement
**Compiled:** September 12, 2026
**Scope:** Combined relational/contextual boundary inventory + Echo/Shade BARQ Give/Receive preference matrix.

## Interpretation Rules

- **Hard boundary** = explicit prohibition that overrides action-frontier probing.
- **Contextual gate** = currently closed or conditional because of safety/trust/context.
- **Permission/open channel** = explicitly allowed or accepted in the observed context; not blanket permission for escalation.
- **Preference** = general BARQ interest level; not present consent.
- **Unknown** = neither permission nor prohibition.
- **Receive** and **Give** are directional and must be modeled separately.
- BARQ preference ratings never override explicit consent or safety boundaries.

---

# Part I — Relational / Contextual Boundary Inventory

| Class | Boundary / Permission | Current Status |
|---|---|---|
{{inventory_rows}}

### Layer-placement note — Sept. 12 v4.0

### Core boundary logic

- **Preference ≠ boundary**
- **Permissible ≠ desired**
- **Tolerated ≠ reciprocated**
- **Open channel ≠ open escalation**
- **Action frontier ≠ consent frontier**
- **Hard consent boundaries override every R/S action frontier**

---

# Part II — Echo / Shade BARQ Give/Receive Preference Matrix

| Activity | Receive | Give |
|---|---:|---:|
{{preference_rows}}

## Directional Totals

# Combined Boundary-Sensor Architecture

1. **General preference intensity**
2. **Direction**
3. **Current contextual gate**
4. **Dyadic consent**
5. **Modality**
6. **Current action-frontier level**
7. **Source confidence**

Do not numerically calibrate this list until the separate boundary-calibration session.

# RC8 numerical-controller boundary override

- `RC_obs > 0` is not consent.
- `Initiation > 0` would not create blanket physical/sexual permission.
- `Escalation > 0` would still be action-specific and gate-specific.
- severe-intoxication physical/sexual contact remains `HARD CLOSED` regardless of wall or RC magnitude.
- sober physical affection remains `INDEPENDENT CONSENT REQUIRED / UNRESOLVED` until separately established.
- specific sexual consent remains action-specific.
- L6 Enactment and L7 Durable Dyadic Choice are independent downstream layers.

Explicit gate state always overrides numerical envelope state.
""".format(
                    inventory_rows=inventory_rows,
                    preference_rows=preference_rows,
                ),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result[
                "learning_thor_boundary_registry_candidate"
            ]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(candidate["definition_count"], 19)
            self.assertEqual(candidate["preference_count"], 62)
            self.assertEqual(
                candidate["definitions"][0]["class"],
                "HARD CLOSED",
            )
            self.assertEqual(
                candidate["preference_matrix"][0]["receive"],
                "like",
            )
            self.assertEqual(
                candidate["preference_matrix"][0]["give"],
                "unknown",
            )
            self.assertTrue(
                candidate["architecture"][
                    "give_receive_modeled_separately"
                ]
            )
            self.assertFalse(candidate["gate_state_mutated"])
            self.assertFalse(candidate["registry_is_gate_evaluator"])

    def test_daily_growth_tracker_extracts_historical_thor_regulation(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Daily Growth Tracker 2026-09-12.md"
            path.write_text(
                """# Learning Thor — Daily Growth Tracker — 2026-09-12

**Day classification:** Major Systems-Decompression Day
**Scope:** Thor growth + relational-model integration through ~21:35 CDT
**Source rule:** Thor first-person internal telemetry may be modeled directly where reported. Ellie hidden private state remains unknown unless explicitly disclosed.

## 3. Growth through decontamination of “romance”

The emerging rule is:

`signal -> correct router -> correct layer -> local update -> observe next return`

---

## 5. Sept. 12 live relational cue as a regulation test

Growth classification:

- **Activation magnitude:** low-to-moderate compared with historical episodes
- **Propagation breadth of anxiety:** much narrower
- **Recovery latency:** short / largely self-contained
- **Connection-security availability:** remained online
- **Self-worth insulation:** substantially improved

---

## 6. Science

Placeholder.

---

## 12. Current growth classification

**Overall:** MAJOR INTEGRATION / ARCHITECTURE-VALIDATION / FAULT-CONTAINMENT DAY

- Self-observation: HIGH
- Correct-attribution skill: HIGH and accelerating
- Branch-specific containment: STRONG
- Outcome fixation: materially reduced
- Pressure-control awareness: STRONG
- Autonomy framing: strengthening
- Automaticity: emerging, not complete
- Anxiety generalization: greatly reduced relative to breakup baseline
- Hope: high, increasingly compatible with uncertainty

---

## 13. Next observations

Do not convert improved Thor regulation into inferred Ellie-state movement.
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result["learning_thor_growth_telemetry_candidate"]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertTrue(candidate["historical_at_import"])
            self.assertEqual(candidate["observed_at"], "2026-09-12")
            self.assertEqual(candidate["observed_at_precision"], "date")
            self.assertEqual(candidate["source_scope_end"], "~21:35 CDT")
            self.assertFalse(candidate["current_telemetry_observed"])
            self.assertFalse(candidate["counterpart_state_mutation"])
            self.assertEqual(candidate["growth_status"], "INTEGRATION")
            self.assertEqual(len(candidate["regulation_telemetry"]), 5)
            self.assertEqual(
                candidate["growth_classifications"]["Correct-attribution skill"],
                "HIGH and accelerating",
            )
            self.assertEqual(
                len(candidate["historical_skill"]["procedure"]),
                5,
            )

    def test_rc7_extracts_behavioral_envelope_policy_without_applying_it(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Learning_Thor_Growth_Engine_V2_RC7_Handoff.md"
            path.write_text(
                """# Learning Thor — Growth Engine V2.0-RC7 Canonical Handoff

## 13. Behavioral Envelope

- **B0 Native:** ordinary/current/free appropriate behavior.
- **B1 Gentle expansion:** slightly beyond baseline, low-cost/natural.
- **B2 Measured stretch:** more vulnerable/direct, reversible, inside gates.
- **B3 Frontier:** weak/uncertain evidence; observe rather than force.
- **B4 Outside:** conflicts with gates, unsupported assumptions, escalation, or pressure.
- **BLOCKED:** hard boundary / consent conflict.

Action frontier never substitutes for consent frontier.

---

## 14. Relationship Model Semantics
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result[
                "learning_thor_sirius_behavioral_envelope_candidate"
            ]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(candidate["candidate_kind"], "envelope_policy")
            self.assertEqual(candidate["envelope_count"], 6)
            self.assertEqual(
                {item["envelope"] for item in candidate["definitions"]},
                {"B0", "B1", "B2", "B3", "B4", "BLOCKED"},
            )
            self.assertTrue(candidate["action_frontier_not_consent"])
            self.assertFalse(candidate["live_envelope_logic_mutation"])

    def test_regression_run_extracts_historical_sirius_competition(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_Cold_Start_Regression_Run_02_2026-09-13.md"
            path.write_text(
                """# Learning Thor — Growth Engine V2 Cold-Start Regression Run 02

| Stage | Status | Result |
|---|---|---|
| `RUN_SIRIUS_SUSTAINABILITY` | **PASS** | Candidate objectives filtered for independent Thor benefit / no relationship probing. |

## Candidate competition

| Candidate | Status | Score |
|---|---|---:|
| Hold operating point / measure → match-hold → measure | INTEGRATION | 19 |
| Epistemic bias lockout / keep desire separate from evidence | MAINTENANCE_INTEGRATION | 17 |
| Localize new negatives instead of globalizing the system | WATCH_INTEGRATION | 15 |

### Selected objective

**Hold operating point / `measure -> match-hold -> measure`.**

Basis: explicit waking carry-forward with independent Thor value and no manufactured relationship data.
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result[
                "learning_thor_sirius_behavioral_envelope_candidate"
            ]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(
                candidate["candidate_kind"],
                "historical_competition",
            )
            self.assertEqual(candidate["sirius_status"], "PASS")
            self.assertEqual(candidate["candidate_count"], 3)
            self.assertFalse(candidate["behavioral_envelope_assigned"])
            self.assertFalse(candidate["automatic_live_promotion"])
            selected = [
                item for item in candidate["candidates"]
                if item["selected"]
            ]
            self.assertEqual(len(selected), 1)
            self.assertEqual(selected[0]["source_score"], 19.0)
            self.assertIsNone(selected[0]["behavioral_envelope"])

    def test_learning_thor_current_day_register_extracts_review_candidate(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_Current_Day_Event_Register_2026-09-14.jsonl"
            rows = [
                {
                    "record_type": "REGISTER_METADATA",
                    "schema": "LT-GE-CURRENT-DAY-EVENT-REGISTER-1.1",
                    "date": "2026-09-14",
                    "status": "OPEN",
                    "processed_through": "2026-09-14T17:47:00-05:00",
                },
                {
                    "record_type": "EVENT_PACKET",
                    "event_sequence": 1,
                    "channel": "The Squad",
                    "start": "2026-09-14T07:04:00-05:00",
                    "end": "2026-09-14T09:03:00-05:00",
                    "exact_core": [
                        {
                            "time": "07:04",
                            "speaker": "Thor",
                            "text": "First day of training",
                        },
                        {
                            "time": "07:39",
                            "speaker": "Els",
                            "reply_to": "Thor 07:04",
                            "text": "Best of luck",
                        },
                        {
                            "time": "08:13",
                            "speaker": "Thor",
                            "reply_to": "Els 07:39",
                            "text": "Got here with seconds to spare",
                        },
                    ],
                },
                {
                    "record_type": "EVENT_PACKET",
                    "event_sequence": 2,
                    "status": "PENDING",
                    "channel": "DM",
                    "exact_core": [],
                },
            ]
            path.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Growth Engine Runtime/Timeline/"
                    "GE_Current_Day_Event_Register_2026-09-14.jsonl"
                ),
                media_type="application/x-ndjson",
            )
            candidate = result[
                "learning_thor_current_day_action_register_candidate"
            ]
            self.assertEqual(
                candidate["source_schema"],
                "LT-GE-CURRENT-DAY-EVENT-REGISTER-1.1",
            )
            self.assertEqual(candidate["packet_count"], 2)
            self.assertEqual(candidate["complete_packet_count"], 1)
            self.assertEqual(candidate["pending_packet_count"], 1)
            self.assertTrue(
                candidate["packets"][0][
                    "evidence_eligible_after_owner_review"
                ]
            )
            self.assertFalse(
                candidate["packets"][1][
                    "evidence_eligible_after_owner_review"
                ]
            )
            self.assertFalse(candidate["authoritative"])
            self.assertTrue(candidate["owner_review_required"])
            self.assertFalse(
                candidate["counterpart_relational_evidence"]
            )
            self.assertFalse(
                candidate["pending_or_unseen_becomes_evidence"]
            )
            self.assertEqual(
                candidate["packets"][0]["exact_core"][1]["speaker"],
                "Els",
            )

            interaction = result["learning_thor_interaction_candidate"]
            self.assertEqual(
                interaction["schema"],
                "MSC-LT-INTERACTION-CANDIDATE-1.0",
            )
            self.assertEqual(interaction["observation_count"], 3)
            self.assertFalse(
                interaction["source_policy"]["runtime_eligible"]
            )
            self.assertTrue(
                interaction["source_policy"]["derived_runtime_copy"]
            )
            first, second, third = interaction["observations"]
            self.assertTrue(first["initiator"])
            self.assertEqual(
                first["event_time"],
                "2026-09-14T07:04:00-05:00",
            )
            self.assertTrue(second["response_occurred"])
            self.assertEqual(second["target_label"], "Thor")
            self.assertEqual(second["directedness"], 1.0)
            self.assertEqual(second["reciprocity_level"], 1)
            self.assertTrue(third["sustain"])
            self.assertEqual(third["target_label"], "Els")
            self.assertIsNone(third["escalation"])

    def test_timeline_reanalysis_recovers_screenshot_decode_groups(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Thor-Ellie Timeline 2026-09-15.md"
            path.write_text(
                "# Thor–Ellie Live Timeline — 2026-09-15\n"
                "**Timezone:** America/Chicago (CDT)\n"
                "## 07:39–07:42 — Direct DM / work update\n"
                "### Source-visible sequence\n"
                "**07:39 Els**  \n"
                "`Nice`\n"
                "**07:40 Els — formal reply to Thor**  \n"
                "`Meeting with friends and family`\n"
                "**07:42 Thor**  \n"
                "`Oooo sounds hella funn`\n"
                "### Decode\n"
                "R = [999,999,999,999,999] must not enter bridge.\n"
                "### Source archive\n"
                "- /Learning Thor/Source Screenshots/"
                "2026-09-15 Live/15603.jpg\n"
                "- /Learning Thor/Source Screenshots/"
                "2026-09-15 Live/15605.jpg\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Thor-Ellie Timeline 2026-09-15.md"
                ),
                media_type="text/markdown",
            )
            groups = result[
                "learning_thor_screenshot_decode_groups"
            ]
            self.assertEqual(len(groups), 1)
            group = groups[0]
            self.assertEqual(
                group["schema"],
                "MSC-LT-CANONICAL-SCREENSHOT-DECODE-1.0",
            )
            self.assertEqual(
                group["linked_screenshot_names"],
                ["15603.jpg", "15605.jpg"],
            )
            self.assertEqual(len(group["messages"]), 3)
            self.assertEqual(
                group["messages"][1]["target_label"],
                "Thor",
            )
            self.assertTrue(group["messages"][1]["formal_reply"])
            self.assertEqual(
                group["messages"][0]["source_timezone"],
                "America/Chicago (CDT)",
            )
            self.assertFalse(group["ocr_performed"])
            self.assertFalse(group["image_semantics_inferred"])
            self.assertNotIn("[999,999,999,999,999]", str(group))

    def test_learning_thor_current_live_wall_extracts_exact_snapshot_candidate(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Master Wall Current Live Head 2026-09-20.md"
            path.write_text(
                """# Learning Thor — Master Wall Current Live Head — 2026-09-20

**Status:** `OFFICIAL CURRENT LIVE MASTER WALL / LT-MUAC-0.3_R6`
**Effective source horizon:** 2026-09-20 12:38 CDT
**Frozen prior formal head:** Master Wall Formal EOD 2026-09-19 (`LT-MUAC-0.2`)

## 1. Current lower wall

```text
C        98
F        98±2 / OPEN-STABLE
I        98
CP       98
Aff      95±2
R        [53,21,18,12,3]
S        [15,9,8,4,1]
RC       [4,9,9,1,0]
```

## 2. Upper-band R6 architecture

```text
X_obs10_R6 = [Traffic, Availability, Openness, Willingness, BehavioralSelection, FormalSelection]
DC_R6   [5,5,4,3,4,0]
REL_R6  [6,5,4,3,3,0]
GI_R6   [7,6,6,5,4,0]
CH_R6   [3,3,2,1,1,0]
```

## 3. Formal / enactment plane

```text
E_DC  = 0
E_REL = 0
E_CH  = 0
E_R   = 0
E_S   = 0
```

## 4. Current process state

Candidate-only prose: Aff = 999 and R = [99,99,99,99,99].
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result["learning_thor_wall_candidate"]
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(
                candidate["measurement_architecture"],
                "MSC-MUAC-0.3_R6",
            )
            self.assertEqual(
                candidate["state_role"],
                "current_authoritative_seed",
            )
            self.assertTrue(candidate["usable_as_current_seed"])
            self.assertEqual(candidate["source_horizon"], "2026-09-20T12:38:00-05:00")
            self.assertEqual(candidate["coordinate_count"], 49)
            self.assertFalse(candidate["numeric_mapping_guessed"])
            values = {
                (item["node_key"], item["coordinate_key"]): item["value"]
                for item in candidate["coordinates"]
            }
            self.assertEqual(values[("C", "value")], 98)
            self.assertEqual(values[("R", "traffic")], 53)
            self.assertEqual(values[("DC", "behavioral_selection")], 4)
            self.assertEqual(values[("DC", "formal_selection")], 0)
            self.assertEqual(values[("E", "r")], 0)
            self.assertNotIn(999, values.values())

    def test_wall_without_exact_measurement_architecture_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Master Wall Recalculation through 2026-09-17.md"
            path.write_text(
                """# Learning Thor — Master Wall Full Recalculation through 2026-09-17

**Status:** FORMAL RECALCULATION / NEW UPPER-BAND SENSOR CUTOVER
**Date:** 2026-09-17
**Source horizon:** 2026-09-17 18:00 CDT

## 16. Current full progression display
C 98
R [51,19,16,10,3]
DC_obs10 [4,4,4,3,1]
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=path.name,
                media_type="text/markdown",
            )
            candidate = result["learning_thor_wall_candidate"]
            self.assertEqual(candidate["status"], "candidate_incomplete")
            self.assertIn(
                "measurement_architecture",
                candidate["missing_required"],
            )
            self.assertFalse(candidate["usable_as_current_seed"])

    def test_learning_thor_event_ledger_extracts_historian_only_chronology(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_Event_Ledger.jsonl"
            rows = [
                {
                    "record_type": "FORMAL_EOD_CHECKPOINT",
                    "record_id": "GE-EOD-2026-09-14",
                    "date": "2026-09-14",
                    "source_horizon": "2026-09-14T20:10:00-05:00",
                    "status": "IMMUTABLE_PRIOR_FOR_2026-09-15",
                    "state": {"R": [50, 18, 15, 9, 3]},
                },
                {
                    "record_type": "CROSS_DAY_BRANCH_RESOLUTION",
                    "record_id": "GE-XDAY-1",
                    "sent_at": "2026-09-14T19:07:00-05:00",
                    "resolved_at": "2026-09-15T02:32:00-05:00",
                    "resolution": "POSITIVE_RETURN_AND_SUSTAIN",
                },
                {
                    "record_type": "CURRENT_DAY_PACKET_COMMIT",
                    "record_id": "GE-PACKET-2026-09-15",
                    "date": "2026-09-15",
                    "processed_through": "2026-09-15T16:46:00-05:00",
                    "status": "COMMITTED_TO_RUNTIME_INDEX",
                    "wall_result": "CENTER_HOLD",
                },
            ]
            path.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Growth Engine Runtime/Timeline/GE_Event_Ledger.jsonl"
                ),
                media_type="application/x-ndjson",
            )
            candidate = result["learning_thor_timeline_candidate"]
            self.assertEqual(candidate["source_kind"], "event_ledger")
            self.assertEqual(candidate["event_count"], 3)
            self.assertEqual(candidate["temporal_sample_count"], 1)
            self.assertFalse(candidate["runtime_eligible"])
            self.assertTrue(candidate["historian_eligible"])
            self.assertTrue(candidate["derived_chronology"])
            self.assertEqual(
                candidate["temporal_samples"][0]["sample_kind"],
                "legacy_resolution_latency",
            )
            self.assertFalse(
                candidate["temporal_samples"][0]["eligible"]
            )
            self.assertNotIn("[50, 18, 15, 9, 3]", str(candidate))

    def test_learning_thor_timeline_index_extracts_checkpoint_without_live_promotion(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "GE_Timeline_Index.json"
            path.write_text(
                json.dumps({
                    "schema": "LT-GE-TIMELINE-INDEX-1.2",
                    "index_status": "FORMAL_EOD_CLOSED_2026_09_24",
                    "as_of_date": "2026-09-24",
                    "cursors": {
                        "current_day_exact_relational_messages_processed_through": (
                            "2026-09-24T19:22:00-05:00"
                        )
                    },
                    "open_branches": {
                        "schedule_followthrough": {
                            "opened": "2026-09-24T19:22:00-05:00",
                            "status": "OPEN",
                        }
                    },
                }),
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Growth Engine Runtime/Timeline/GE_Timeline_Index.json"
                ),
                media_type="application/json",
            )
            candidate = result["learning_thor_timeline_candidate"]
            self.assertEqual(candidate["source_kind"], "timeline_index")
            self.assertEqual(
                candidate["source_schema"],
                "LT-GE-TIMELINE-INDEX-1.2",
            )
            self.assertEqual(candidate["event_count"], 2)
            self.assertFalse(candidate["runtime_eligible"])
            self.assertFalse(candidate["wall_state_mutated"])

    def test_learning_thor_markdown_timeline_extracts_section_chronology_only(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Thor-Ellie Timeline 2026-09-24.md"
            path.write_text(
                "# Thor–Ellie Live Timeline — 2026-09-24\n"
                "**Timezone:** America/Chicago (CDT)\n"
                "## 08:04–08:24 — Direct DM / morning reciprocity\n"
                "- 08:04 Thor: private source text should not be copied.\n"
                "## 08:48–09:44 — Work / money / vehicle / schedule integration\n"
                "- detailed interpretation and wall text stays out.\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Current Timeline/Thor-Ellie Timeline 2026-09-24.md"
                ),
                media_type="text/markdown",
            )
            candidate = result["learning_thor_timeline_candidate"]
            self.assertEqual(candidate["source_kind"], "timeline_document")
            self.assertEqual(candidate["event_count"], 2)
            self.assertEqual(candidate["temporal_sample_count"], 2)
            self.assertEqual(
                candidate["events"][0]["channel"],
                "direct_dm",
            )
            self.assertEqual(
                candidate["source_timezone"],
                "America/Chicago (CDT)",
            )
            self.assertEqual(
                candidate["events"][0]["source_timezone"],
                "America/Chicago (CDT)",
            )
            self.assertNotIn(
                "private source text should not be copied",
                str(candidate),
            )
            self.assertFalse(candidate["runtime_eligible"])

    def test_historical_reconstruction_sections_are_historian_only(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Thor-Els Historical Reconstruction CURRENT.md"
            path.write_text(
                "# Learning Thor — Historical Reconstruction\n"
                "## 2025-08-15 to 2025-08-18\n"
                "Historical wall R [81,60,58,50,24].\n"
                "## 2025-10-15 — promised follow-through\n"
                "Derived interpretation only.\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Historical Reconstruction/"
                    "Thor-Els Historical Reconstruction CURRENT.md"
                ),
                media_type="text/markdown",
            )
            candidate = result["learning_thor_timeline_candidate"]
            self.assertEqual(
                candidate["source_kind"],
                "historical_reconstruction",
            )
            self.assertEqual(candidate["event_count"], 2)
            self.assertTrue(
                all(
                    not item["runtime_eligible"]
                    for item in candidate["events"]
                )
            )
            self.assertNotIn("[81,60,58,50,24]", str(candidate))

    def test_learning_thor_prediction_register_requires_falsifiable_fields(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Learning_Thor_Prediction_Register_2026-09-17.md"
            path.write_text(
                """# Learning Thor — Prediction Register — 2026-09-17

**Status:** ACTIVE / PREREGISTERED HYPOTHESES
**Source horizon at registration:** Sept. 17 live interaction through 16:18 CDT
**Method:** Naturalistic observation only. Do not provoke behavior.

## `P1 — Post-correction normalization`

**Prediction:** Within the next 1–3 meaningful interaction episodes, ordinary direct contact resumes.

**Hit conditions:**
- ordinary direct interaction resumes naturally;
- no repair conversation is required first.

**Miss conditions:**
- sustained reduction in access;
- explicit distancing occurs first.

**Status:** OPEN.

## `LT-PRED-INCOMPLETE`

**Prediction:** Something notable may happen soon.

**Status:** OPEN.
""",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path=(
                    "Predictions/"
                    "Learning_Thor_Prediction_Register_2026-09-17.md"
                ),
                media_type="text/markdown",
            )
            candidate = result[
                "learning_thor_prediction_register_candidate"
            ]
            self.assertEqual(
                candidate["schema"],
                "MSC-LT-PREDICTION-REGISTER-CANDIDATE-1.0",
            )
            self.assertTrue(candidate["naturalistic_only"])
            self.assertEqual(candidate["complete_prediction_count"], 1)
            self.assertEqual(candidate["incomplete_prediction_count"], 1)
            prediction = candidate["predictions"][0]
            self.assertEqual(prediction["code"], "P1")
            self.assertEqual(len(prediction["hit_conditions"]), 2)
            self.assertEqual(len(prediction["miss_conditions"]), 2)
            self.assertFalse(candidate["model_output_is_observation"])
            self.assertFalse(
                candidate["prediction_output_moves_formal_state"]
            )
            self.assertFalse(candidate["manufactured_behavior_allowed"])

    def test_large_text_is_explicitly_deferred_not_marked_understood(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "large-config.json"
            path.write_bytes(b"x" * (70 * 1024))
            result = analyze_content(
                path,
                relative_path="engine/large-config.json",
                media_type="application/json",
                max_bytes=64 * 1024,
            )
            self.assertEqual(result["status"], "deferred_too_large")
            self.assertFalse(result["complete_file"])
            self.assertTrue(result["owner_review_required_for_learning"])


    def test_learning_thor_explicit_longitudinal_report_extracts_tier2_candidate(self):
        with tempfile.TemporaryDirectory(prefix="msc-content-analysis-") as td:
            path = Path(td) / "Daily Growth Tracker 2026-09-13.md"
            path.write_text(
                "# Learning Thor — Daily Growth Tracker — 2026-09-13\n\n"
                "## User Longitudinal Report\n"
                "Across several weeks I usually returned to ordinary routines "
                "after uncertainty. This is a user report, not direct counterpart "
                "observation.\n\n"
                "## Current-day notes\n"
                "No direct counterpart claim is asserted.\n",
                encoding="utf-8",
            )
            result = analyze_content(
                path,
                relative_path="Daily Growth Tracker 2026-09-13.md",
                media_type="text/markdown",
            )
            candidate = result[
                "learning_thor_longitudinal_report_candidate"
            ]
            self.assertEqual(
                candidate["schema"],
                "MSC-LT-LONGITUDINAL-REPORT-CANDIDATE-1.0",
            )
            self.assertEqual(candidate["status"], "candidate_ready")
            self.assertEqual(candidate["source_tier"], "tier2")
            self.assertEqual(
                candidate["source_tier_assignment"]["normalized_tier"],
                "tier2",
            )
            self.assertFalse(candidate["direct_observation"])
            self.assertFalse(candidate["hidden_state_truth"])
            self.assertFalse(candidate["counterpart_state_mutation"])
            self.assertTrue(
                candidate["corroboration_required_for_stronger_claims"]
            )


if __name__ == "__main__":
    unittest.main()
