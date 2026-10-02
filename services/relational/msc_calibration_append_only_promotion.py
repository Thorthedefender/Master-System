"""CAP-199 Learning Thor append-only calibration promotion.

A validated calibration candidate may become a new independent calibration
artifact version only after CAP-198 historical replay validation. Promotion is
append-only: the prior version remains immutable for back-checking/version
history, and a separate live-head pointer may advance only for validation
receipts explicitly eligible for live promotion.

Historical-only validations may be preserved as versioned promoted artifacts,
but they never silently become the live current head. Promotion creates
calibration-derived state only; it never rewrites source evidence, wall state,
gates, consent, or relationship state.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any


SCHEMA = "MSC-CALIBRATION-APPEND-ONLY-PROMOTION-1.0"
ERROR = "MSC-RC-CALIBRATION-APPEND-ONLY-PROMOTION-001"
PRIMARY_AUTHORITY_LAW = "AUTH-034"
AUTHORITY_LAWS = (
    "AUTH-024",
    "AUTH-027",
    "AUTH-032",
    "AUTH-034",
    "AUTH-038",
    "AUTH-039",
)
VALID_VALIDATION_STATUSES = {"VALIDATED", "VALIDATED_HISTORICAL"}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CalibrationAppendOnlyPromotionEngine:
    """Promote verified CAP-198 validations without overwriting history."""

    def __init__(self, store: Any, replay_validator: Any) -> None:
        self.store = store
        self.replay_validator = replay_validator
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS calibration_promoted_versions (
                    promotion_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    validation_id TEXT NOT NULL,
                    candidate_evaluation_id TEXT NOT NULL,
                    candidate_key TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    predecessor_version TEXT NOT NULL,
                    new_version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    promotion_lane TEXT NOT NULL,
                    promotion_status TEXT NOT NULL,
                    live_head_advanced INTEGER NOT NULL,
                    artifact_json TEXT NOT NULL,
                    validation_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    promotion_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,new_version),
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_promoted_versions
                    ON calibration_promoted_versions(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS calibration_promotion_heads (
                    relation_id TEXT PRIMARY KEY,
                    live_promotion_id TEXT NOT NULL,
                    live_version TEXT NOT NULL,
                    source_lineage_id TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _version_tuple(version: str) -> tuple[int, ...] | None:
        match = re.fullmatch(
            r"LT-RS-CAL-(\d+(?:\.\d+)*)",
            version.strip(),
        )
        if match is None:
            return None
        return tuple(int(part) for part in match.group(1).split("."))

    @classmethod
    def _require_increment(
        cls,
        *,
        predecessor_version: str,
        new_version: str,
    ) -> None:
        if predecessor_version == new_version:
            raise ValueError(
                ERROR + ": new_version must differ from predecessor version"
            )
        prior = cls._version_tuple(predecessor_version)
        new = cls._version_tuple(new_version)
        if prior is None or new is None:
            raise ValueError(
                ERROR
                + ": calibration versions must use LT-RS-CAL-<numeric-version>"
            )
        width = max(len(prior), len(new))
        prior_cmp = prior + (0,) * (width - len(prior))
        new_cmp = new + (0,) * (width - len(new))
        if new_cmp <= prior_cmp:
            raise ValueError(
                ERROR + ": new_version must increment predecessor version"
            )

    def _load_validation(
        self,
        *,
        relation_id: str,
        validation_id: str,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        verification = self.replay_validator.verify_validation(validation_id)
        if not verification.get("ok"):
            raise ValueError(
                ERROR + ": replay validation failed integrity verification"
            )
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_historical_replay_validations
                WHERE validation_id=? AND relation_id=?
                """,
                (validation_id, relation_id),
            ).fetchone()
        if row is None:
            raise ValueError(
                ERROR + ": replay validation does not belong to relation"
            )
        item = dict(row)
        try:
            candidate = json.loads(item["candidate_json"])
            replay_fixtures = json.loads(item["replay_fixtures_json"])
            promotion_checks = json.loads(item["promotion_checks_json"])
            backcheck = json.loads(item["backcheck_json"])
            result = json.loads(item["result_json"])
            source_manifest = json.loads(item["source_manifest_json"])
        except Exception as exc:
            raise ValueError(
                ERROR + ": replay validation payload is invalid"
            ) from exc

        if item["status"] not in VALID_VALIDATION_STATUSES:
            raise ValueError(
                ERROR + ": validation status is not promotable"
            )
        if not bool(item["promotion_eligible"]):
            raise ValueError(
                ERROR + ": validation is not promotion eligible"
            )
        if not bool(item["historical_replay_passed"]):
            raise ValueError(
                ERROR + ": historical replay did not pass"
            )
        if candidate.get("status") == "REVIEW_REQUIRED":
            raise ValueError(
                ERROR + ": candidate still carries unresolved review state"
            )
        return {
            "validation_id": item["validation_id"],
            "relation_id": item["relation_id"],
            "candidate_evaluation_id": item["candidate_evaluation_id"],
            "candidate_key": item["candidate_key"],
            "source_lineage_id": item["source_lineage_id"],
            "replay_horizon": item["replay_horizon"],
            "result_state": item["result_state"],
            "status": item["status"],
            "historical_replay_passed": bool(
                item["historical_replay_passed"]
            ),
            "promotion_eligible": bool(item["promotion_eligible"]),
            "live_promotion_eligible": bool(
                item["live_promotion_eligible"]
            ),
            "candidate": candidate,
            "replay_fixtures": replay_fixtures,
            "promotion_checks": promotion_checks,
            "backcheck": backcheck,
            "result": result,
            "source_manifest": source_manifest,
            "source_manifest_sha256": item[
                "source_manifest_sha256"
            ],
            "validation_fingerprint": item[
                "validation_fingerprint"
            ],
        }

    def _source_lineage(
        self,
        *,
        relation_id: str,
        source_lineage_id: str,
    ) -> dict[str, Any]:
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE lineage_id=? AND relation_id=?
                """,
                (source_lineage_id, relation_id),
            ).fetchone()
        if row is None:
            raise ValueError(
                ERROR + ": source calibration lineage not found"
            )
        item = dict(row)
        return {
            "lineage_id": item["lineage_id"],
            "relation_id": item["relation_id"],
            "version": item["version"],
            "semantic_schema": item["semantic_schema"],
            "source_status": item["source_status"],
            "source_kind": item["source_kind"],
            "source_ref": item["source_ref"],
            "source_revision_id": item["source_revision_id"],
            "source_horizon": item["source_horizon"],
            "legacy_promoted": bool(item["legacy_promoted"]),
            "runnable_profile_created": bool(
                item["runnable_profile_created"]
            ),
        }

    def current_head(self, relation_id: str) -> dict[str, Any]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_promotion_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
        if row is not None:
            item = dict(row)
            item["head_kind"] = "CAP199_PROMOTED_VERSION"
            return item

        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM relational_calibration_source_lineage
                WHERE relation_id=? AND legacy_promoted=1
                ORDER BY created_at DESC,lineage_id DESC
                LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
        if row is None:
            return {
                "relation_id": relation_id,
                "head_kind": "UNKNOWN_NO_PROMOTED_CALIBRATION",
                "live_promotion_id": None,
                "live_version": None,
                "source_lineage_id": None,
                "updated_at": None,
            }
        return {
            "relation_id": relation_id,
            "head_kind": "SOURCE_LINEAGE_BOOTSTRAP",
            "live_promotion_id": None,
            "live_version": row["version"],
            "source_lineage_id": row["lineage_id"],
            "updated_at": row["created_at"],
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-199",
            "source_status": "CURRENT",
            "source_discovery_state": "KNOWN",
            "source_evidence": "GE_Calibration_State.json",
            "work_type": "CALIBRATION",
            "owner": "Calibration/Promotion Manager",
            "foundation_transactions": [10],
            "authority_laws": list(AUTHORITY_LAWS),
            "primary_authority_law": PRIMARY_AUTHORITY_LAW,
            "output_source_tier": "tier3",
            "never_overwrite_previous_version": True,
            "promote_only_after_validation": True,
            "growth_engine_may_promote_without_replay_validation": False,
            "promotion_creates_new_independent_artifact_version": True,
            "prior_version_preserved_for_backcheck": True,
            "current_head_is_pointer_not_history_rewrite": True,
            "historical_promotion_can_advance_live_head": False,
            "promotion_creates_source_observation": False,
            "promotion_creates_relationship_probability": False,
            "derived_output_can_upgrade_source_tier": False,
            "promotion_mutates_source_evidence": False,
            "promotion_mutates_wall_state": False,
            "promotion_mutates_gate_state": False,
            "promotion_mutates_consent": False,
            "promotion_mutates_relationship_state": False,
            "cap_137_freeze_policy_implemented_here": False,
            "cap_138_center_hold_implemented_here": False,
            "cap_139_confidence_strengthening_implemented_here": False,
            "cap_196_residual_tracking_implemented_here": False,
            "cap_197_candidate_staging_implemented_here": False,
            "cap_198_historical_replay_validation_implemented_here": False,
        }

    @staticmethod
    def _source_hash(
        source_manifest: dict[str, Any],
        artifact: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest": source_manifest,
                    "artifact": artifact,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _fingerprint(
        source_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_hash,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["live_head_advanced"] = bool(
            item["live_head_advanced"]
        )
        item["artifact"] = json.loads(item.pop("artifact_json"))
        item["validation"] = json.loads(
            item.pop("validation_json")
        )
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Calibration/Promotion Manager"
        item["source_evidence_mutated"] = False
        item["wall_mutated"] = False
        item["gate_state_mutated"] = False
        item["consent_mutated"] = False
        item["relationship_state_mutated"] = False
        return item

    def promote(
        self,
        *,
        relation_id: str,
        validation_id: str,
        expected_current_head_version: str,
        new_version: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        validation_id = self._clean(validation_id, 300)
        expected_current_head_version = self._clean(
            expected_current_head_version,
            160,
        )
        new_version = self._clean(new_version, 160)
        if not all(
            (
                relation_id,
                validation_id,
                expected_current_head_version,
                new_version,
            )
        ):
            raise ValueError(
                ERROR
                + ": relation_id, validation_id, expected_current_head_version, and new_version are required"
            )

        validation = self._load_validation(
            relation_id=relation_id,
            validation_id=validation_id,
        )
        source_lineage = self._source_lineage(
            relation_id=relation_id,
            source_lineage_id=validation["source_lineage_id"],
        )
        live_promotion = validation["live_promotion_eligible"]
        lane = "LIVE" if live_promotion else "HISTORICAL"

        if live_promotion:
            predecessor_version = expected_current_head_version
        else:
            predecessor_version = source_lineage["version"]
        self._require_increment(
            predecessor_version=predecessor_version,
            new_version=new_version,
        )

        artifact = {
            "version": new_version,
            "predecessor_version": predecessor_version,
            "promotion_lane": lane,
            "semantic_schema": validation["candidate"][
                "semantic_schema"
            ],
            "source_horizon": validation["candidate"][
                "source_horizon"
            ],
            "candidate_key": validation["candidate_key"],
            "candidate_state": validation["candidate"][
                "proposal"
            ].get("candidate_state"),
            "candidate_delta": validation["candidate"][
                "proposal"
            ].get("delta"),
            "candidate_reason": validation["candidate"][
                "proposal"
            ].get("reason"),
            "backcheck": validation["backcheck"],
            "validation_status": validation["status"],
            "historical_replay_passed": validation[
                "historical_replay_passed"
            ],
            "source_lineage_id": validation["source_lineage_id"],
            "source_validation_id": validation_id,
            "source_candidate_evaluation_id": validation[
                "candidate_evaluation_id"
            ],
            "source_tier": "tier3",
            "source_observation_created": False,
            "previous_version_overwritten": False,
        }
        source_manifest = {
            "validation": validation,
            "source_lineage": source_lineage,
            "expected_current_head_version": (
                expected_current_head_version
            ),
            "new_version": new_version,
            "source_contract": {
                "never_overwrite_previous_version": True,
                "promote_only_after_validation": True,
                "historical_replay_required": True,
                "increment_independent_calibration_version": True,
                "previous_version_preserved_for_backcheck": True,
                "historical_validation_may_be_versioned": True,
                "historical_validation_advances_live_head": False,
                "growth_engine_may_promote_without_replay_validation": False,
            },
        }
        metadata = self._metadata()
        source_hash = self._source_hash(source_manifest, artifact)
        fingerprint = self._fingerprint(source_hash, metadata)

        with self.store.connect() as con:
            existing = con.execute(
                """
                SELECT * FROM calibration_promoted_versions
                WHERE promotion_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if existing is not None:
            item = self._item(existing)
            verification = self.verify_promotion(
                item["promotion_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing promotion readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            item["current_head"] = self.current_head(relation_id)
            return item

        with self.store.connect() as con:
            collision = con.execute(
                """
                SELECT promotion_id FROM calibration_promoted_versions
                WHERE relation_id=? AND new_version=?
                """,
                (relation_id, new_version),
            ).fetchone()
        if collision is not None:
            raise ValueError(
                ERROR + ": new_version already exists in promotion history"
            )

        current_head = self.current_head(relation_id)
        if live_promotion:
            if current_head["live_version"] is None:
                raise ValueError(
                    ERROR + ": no current promoted calibration head exists"
                )
            if (
                current_head["live_version"]
                != expected_current_head_version
            ):
                raise ValueError(
                    ERROR + ": stale current-head expectation"
                )

        promotion_id = "rel-cal-promotion-" + uuid.uuid4().hex
        created_at = _now()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO calibration_promoted_versions(
                    promotion_id,relation_id,validation_id,
                    candidate_evaluation_id,candidate_key,
                    source_lineage_id,predecessor_version,new_version,
                    semantic_schema,source_horizon,promotion_lane,
                    promotion_status,live_head_advanced,artifact_json,
                    validation_json,source_manifest_json,
                    source_manifest_sha256,promotion_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    promotion_id,
                    relation_id,
                    validation_id,
                    validation["candidate_evaluation_id"],
                    validation["candidate_key"],
                    validation["source_lineage_id"],
                    predecessor_version,
                    new_version,
                    artifact["semantic_schema"],
                    artifact["source_horizon"],
                    lane,
                    "VALIDATED_AND_PROMOTED",
                    int(live_promotion),
                    _json(artifact),
                    _json(validation),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    created_at,
                ),
            )
            if live_promotion:
                con.execute(
                    """
                    INSERT INTO calibration_promotion_heads(
                        relation_id,live_promotion_id,live_version,
                        source_lineage_id,updated_at
                    ) VALUES(?,?,?,?,?)
                    ON CONFLICT(relation_id) DO UPDATE SET
                        live_promotion_id=excluded.live_promotion_id,
                        live_version=excluded.live_version,
                        source_lineage_id=excluded.source_lineage_id,
                        updated_at=excluded.updated_at
                    """,
                    (
                        relation_id,
                        promotion_id,
                        new_version,
                        validation["source_lineage_id"],
                        created_at,
                    ),
                )
            row = con.execute(
                """
                SELECT * FROM calibration_promoted_versions
                WHERE promotion_id=?
                """,
                (promotion_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_promotion(promotion_id)
        item["deduplicated"] = False
        item["current_head"] = self.current_head(relation_id)
        return item

    def list_promotions(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(int(limit), 1000))
        with self.store.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM calibration_promoted_versions
                WHERE relation_id=?
                ORDER BY created_at DESC,promotion_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._item(row) for row in rows]

    def verify_promotion(self, promotion_id: str) -> dict[str, Any]:
        promotion_id = self._clean(promotion_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM calibration_promoted_versions
                WHERE promotion_id=?
                """,
                (promotion_id,),
            ).fetchone()
        if row is None:
            raise KeyError(promotion_id)

        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        validation = manifest.get("validation")
        source_lineage = manifest.get("source_lineage")
        contract = manifest.get("source_contract")

        if not isinstance(validation, dict):
            errors.append("validation_not_object")
            validation = {}
        if not isinstance(source_lineage, dict):
            errors.append("source_lineage_not_object")
            source_lineage = {}
        if not isinstance(contract, dict):
            errors.append("source_contract_not_object")
            contract = {}

        if item["validation"] != validation:
            errors.append("validation_payload_mismatch")
        if validation.get("validation_id") != item["validation_id"]:
            errors.append("validation_id_mismatch")
        if (
            validation.get("candidate_evaluation_id")
            != item["candidate_evaluation_id"]
        ):
            errors.append("candidate_evaluation_id_mismatch")
        if validation.get("candidate_key") != item["candidate_key"]:
            errors.append("candidate_key_mismatch")
        if (
            validation.get("source_lineage_id")
            != item["source_lineage_id"]
        ):
            errors.append("source_lineage_id_mismatch")
        if source_lineage.get("lineage_id") != item[
            "source_lineage_id"
        ]:
            errors.append("source_lineage_manifest_mismatch")
        if manifest.get("new_version") != item["new_version"]:
            errors.append("new_version_mismatch")

        expected_lane = (
            "LIVE"
            if validation.get("live_promotion_eligible")
            else "HISTORICAL"
        )
        expected_predecessor = (
            manifest.get("expected_current_head_version")
            if expected_lane == "LIVE"
            else source_lineage.get("version")
        )
        if item["promotion_lane"] != expected_lane:
            errors.append("promotion_lane_mismatch")
        if item["predecessor_version"] != expected_predecessor:
            errors.append("predecessor_version_mismatch")
        if item["live_head_advanced"] != (expected_lane == "LIVE"):
            errors.append("live_head_advanced_mismatch")
        if item["promotion_status"] != "VALIDATED_AND_PROMOTED":
            errors.append("promotion_status_mismatch")

        expected_artifact = {
            "version": item["new_version"],
            "predecessor_version": expected_predecessor,
            "promotion_lane": expected_lane,
            "semantic_schema": validation.get("candidate", {}).get(
                "semantic_schema"
            ),
            "source_horizon": validation.get("candidate", {}).get(
                "source_horizon"
            ),
            "candidate_key": validation.get("candidate_key"),
            "candidate_state": validation.get("candidate", {})
            .get("proposal", {})
            .get("candidate_state"),
            "candidate_delta": validation.get("candidate", {})
            .get("proposal", {})
            .get("delta"),
            "candidate_reason": validation.get("candidate", {})
            .get("proposal", {})
            .get("reason"),
            "backcheck": validation.get("backcheck"),
            "validation_status": validation.get("status"),
            "historical_replay_passed": validation.get(
                "historical_replay_passed"
            ),
            "source_lineage_id": validation.get("source_lineage_id"),
            "source_validation_id": validation.get("validation_id"),
            "source_candidate_evaluation_id": validation.get(
                "candidate_evaluation_id"
            ),
            "source_tier": "tier3",
            "source_observation_created": False,
            "previous_version_overwritten": False,
        }
        if item["artifact"] != expected_artifact:
            errors.append("artifact_payload_mismatch")
        if item["semantic_schema"] != expected_artifact[
            "semantic_schema"
        ]:
            errors.append("semantic_schema_mismatch")
        if item["source_horizon"] != expected_artifact[
            "source_horizon"
        ]:
            errors.append("source_horizon_mismatch")
        if item["metadata"] != self._metadata():
            errors.append("authority_metadata_mismatch")
        if contract.get(
            "never_overwrite_previous_version"
        ) is not True:
            errors.append("append_only_contract_missing")
        if contract.get(
            "growth_engine_may_promote_without_replay_validation"
        ) is not False:
            errors.append("replay_gate_contract_mismatch")

        expected_hash = self._source_hash(
            manifest,
            expected_artifact,
        )
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = self._fingerprint(
            expected_hash,
            self._metadata(),
        )
        if expected_fingerprint != item["promotion_fingerprint"]:
            errors.append("promotion_fingerprint_mismatch")

        return {
            "ok": not errors,
            "promotion_id": promotion_id,
            "schema": SCHEMA,
            "errors": errors,
        }
