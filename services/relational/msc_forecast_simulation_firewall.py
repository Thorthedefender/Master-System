"""CAP-195 forecast-vs-simulation type firewall.

Forecast outputs and simulator outputs are both model-derived, but they have
different semantics and authority. CAP-195 prevents a sandbox/counterfactual
simulation from being relabeled or consumed as a forecast, and prevents a
forecast from being silently treated as a simulator object.

Classification is explicit. It does not infer type from prose, probabilities,
or schema names. Known opposite-domain schema claims fail closed.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any


SCHEMA = "MSC-FORECAST-SIMULATION-FIREWALL-1.0"
ERROR = "MSC-FORECAST-SIMULATION-FIREWALL-001"
OUTPUT_SOURCE_TIER = "TIER3 / MODEL-DERIVED"

FORECAST_SCHEMAS = {
    "MSC-FROZEN-DAILY-FORECAST-1.0",
    "MSC-FROZEN-SEVEN-DAY-FORECAST-1.0",
    "MSC-FROZEN-LONG-RANGE-FORECAST-1.0",
}
SIMULATION_SCHEMAS = {
    "MSC-RELATIONAL-SIMULATOR-2.2",
}

TYPE_ALIASES = {
    "FORECAST": "FORECAST",
    "SIMULATION": "SIMULATION",
    "SIMULATOR": "SIMULATION",
    "SANDBOX": "SIMULATION",
}
AUTHORITY_ALIASES = {
    "FORECAST": "FORECAST",
    "FORECAST_ENGINE": "FORECAST",
    "FORECAST/ENGINE": "FORECAST",
    "SIMULATOR": "SIMULATOR_SANDBOX",
    "SANDBOX": "SIMULATOR_SANDBOX",
    "SIMULATOR_SANDBOX": "SIMULATOR_SANDBOX",
    "SIMULATOR/SANDBOX": "SIMULATOR_SANDBOX",
}


LEGACY_V3_OUTPUT_ERROR = "MSC-LEGACY-V3-OUTPUT-REGISTRY-EXCLUDED-325"
_LEGACY_V3_OUTPUT_LABELS = frozenset({
    "learning_thor_naughty_test_v3.0_full_output_registry_2026-09-29.md",
    "learning_thor_naughty_test_v3.0_full_output_registry_2026-09-29",
    "lt-nt-v3.0-2026-09-29-eod-1m",
})


def require_no_legacy_v3_output_registry(*labels: Any) -> None:
    """Keep explicitly identified legacy private run outputs off active surfaces.

    A historical report is not a native run receipt or an observed event.
    This checks declared identifiers, not the content of arbitrary reports.
    """
    for label in labels:
        if not isinstance(label, str):
            continue
        value = label.strip().casefold().replace(chr(92), "/")
        basename = value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1]
        if basename in _LEGACY_V3_OUTPUT_LABELS:
            raise ValueError(LEGACY_V3_OUTPUT_ERROR + ": legacy output registry is not a native report")


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


class ForecastSimulationFirewallEngine:
    """Persist immutable CAP-195 forecast/simulator boundary decisions."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS forecast_simulation_firewall_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    object_type TEXT NOT NULL,
                    authority TEXT NOT NULL,
                    object_ref TEXT,
                    object_schema TEXT,
                    schema_domain_verified INTEGER NOT NULL,
                    canonical_surface TEXT NOT NULL,
                    firewall_status TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    receipt_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(relation_id,request_id)
                );
                CREATE INDEX IF NOT EXISTS idx_forecast_simulation_firewall_scope
                    ON forecast_simulation_firewall_receipts(
                        relation_id,created_at DESC,object_type
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @classmethod
    def _object_type(cls, raw: Any) -> str:
        value = cls._clean(raw, 80).upper().replace("-", "_")
        if not value:
            raise ValueError(ERROR + ": object_type is required")
        if value == "PREDICTION":
            raise ValueError(
                ERROR
                + ": PREDICTION is outside CAP-195; CAP-194 owns "
                + "forecast-vs-prediction type separation"
            )
        normalized = TYPE_ALIASES.get(value)
        if normalized is None:
            raise ValueError(
                ERROR
                + ": object_type must be explicit FORECAST or SIMULATION"
            )
        return normalized

    @classmethod
    def _authority(cls, raw: Any) -> str:
        value = cls._clean(raw, 100).upper().replace("-", "_")
        if not value:
            raise ValueError(ERROR + ": authority is required")
        normalized = AUTHORITY_ALIASES.get(value)
        if normalized is None:
            raise ValueError(
                ERROR
                + ": authority must be FORECAST or SIMULATOR_SANDBOX"
            )
        return normalized

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-195",
            "audit_unit": "LT-AUDIT-MIG-195",
            "source_status": "CURRENT",
            "source_discovery_state": "EXPLICIT",
            "source_evidence": ["C08", "C11", "AUTH-019", "CO-022", "VER-026"],
            "owner": "Forecast/Simulator / Type Firewall",
            "work_type": "SAFETY",
            "migration_destination": "MSC Forecast-Simulator Firewall",
            "input_contract": "EXPLICIT_OBJECT_TYPE_PLUS_AUTHORITY",
            "object_type_inferred_from_keywords": False,
            "schema_name_is_type_authority": False,
            "simulation_can_be_relabelled_as_forecast": False,
            "forecast_can_be_relabelled_as_simulation": False,
            "prediction_type_separation_owned_by_cap194": True,
            "automatic_feature_registry_entry_required": False,
        }

    @staticmethod
    def _authority_firewall() -> dict[str, Any]:
        return {
            "output_is_source_evidence": False,
            "output_moves_formal_state": False,
            "output_mutates_source_state": False,
            "output_mutates_live_state": False,
            "output_mutates_counterpart_state": False,
            "output_mutates_relationship_state": False,
            "output_mutates_relationship_wall": False,
            "output_mutates_gates": False,
            "output_mutates_consent": False,
            "output_mutates_selection": False,
            "output_mutates_calibration": False,
            "output_executes_behavior": False,
            "downstream_presentation_can_redefine_object_type": False,
        }

    @staticmethod
    def _expected_authority(object_type: str) -> str:
        return (
            "FORECAST"
            if object_type == "FORECAST"
            else "SIMULATOR_SANDBOX"
        )

    @classmethod
    def _schema_domain(
        cls,
        object_schema: str | None,
    ) -> tuple[str | None, bool]:
        if not object_schema:
            return None, False
        if object_schema in FORECAST_SCHEMAS:
            return "FORECAST", True
        if object_schema in SIMULATION_SCHEMAS:
            return "SIMULATION", True
        return None, False

    @classmethod
    def _result(
        cls,
        *,
        object_type: str,
        authority: str,
        object_schema: str | None,
    ) -> tuple[dict[str, Any], bool]:
        schema_domain, schema_verified = cls._schema_domain(
            object_schema
        )
        if schema_verified and schema_domain != object_type:
            raise ValueError(
                ERROR
                + ": known object_schema belongs to "
                + schema_domain
                + " and cannot be relabelled as "
                + object_type
            )

        if authority != cls._expected_authority(object_type):
            raise ValueError(
                ERROR
                + ": authority mismatch for "
                + object_type
                + "; expected "
                + cls._expected_authority(object_type)
            )

        if object_type == "FORECAST":
            result = {
                "object_type": "FORECAST",
                "authority": "FORECAST",
                "canonical_surface": "FORECAST_REPORT",
                "sandbox": False,
                "may_render_as_forecast": True,
                "may_render_as_simulation": False,
                "may_be_called_observation": False,
                "may_be_called_source_evidence": False,
                "may_be_called_consent": False,
                "may_be_called_selection": False,
                "may_enter_live_wall_as_evidence": False,
                "model_output_can_override_gate_evidence": False,
                "model_output_can_move_formal_state": False,
                "simulation_frequency_is_forecast_probability": False,
                "forecast_claim_is_simulation_frequency": False,
                "object_type_inferred_from_keywords": False,
                "schema_domain_verified": schema_verified,
            }
        else:
            result = {
                "object_type": "SIMULATION",
                "authority": "SIMULATOR_SANDBOX",
                "canonical_surface": "SIMULATION_REPORT",
                "sandbox": True,
                "may_render_as_forecast": False,
                "may_render_as_simulation": True,
                "may_be_called_observation": False,
                "may_be_called_source_evidence": False,
                "may_be_called_consent": False,
                "may_be_called_selection": False,
                "may_enter_live_wall_as_evidence": False,
                "model_output_can_override_gate_evidence": False,
                "model_output_can_move_formal_state": False,
                "simulation_frequency_is_forecast_probability": False,
                "simulation_frequency_is_behavior_probability": False,
                "simulation_frequency_is_consent_probability": False,
                "simulation_frequency_is_hidden_desire_probability": False,
                "forecast_claim_is_simulation_frequency": False,
                "object_type_inferred_from_keywords": False,
                "schema_domain_verified": schema_verified,
            }
        return result, schema_verified

    def _item(self, row: Any) -> dict[str, Any]:
        item = dict(row)
        item["schema_domain_verified"] = bool(
            item["schema_domain_verified"]
        )
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["schema"] = SCHEMA
        item["owner"] = "Forecast/Simulator / Type Firewall"
        item["output_source_tier"] = OUTPUT_SOURCE_TIER
        item["metadata"] = self._metadata()
        item["authority_firewall"] = self._authority_firewall()
        item["formal_state_mutated"] = False
        item["live_state_mutated"] = False
        item["automatic_behavior_executed"] = False
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        request_id: str,
        object_type: str,
        authority: str,
        object_ref: str | None = None,
        object_schema: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_legacy_v3_output_registry(object_ref, object_schema)
        relation_id = self._clean(relation_id, 300)
        request_id = self._clean(request_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        if not request_id:
            raise ValueError(ERROR + ": request_id is required")
        self.store.get_relation(relation_id)

        normalized_type = self._object_type(object_type)
        normalized_authority = self._authority(authority)
        object_ref = self._clean(object_ref, 2000) or None
        object_schema = self._clean(object_schema, 300) or None
        note = self._clean(note, 8000)
        result, schema_verified = self._result(
            object_type=normalized_type,
            authority=normalized_authority,
            object_schema=object_schema,
        )
        canonical_surface = result["canonical_surface"]
        source_manifest = {
            "relation_id": relation_id,
            "request_id": request_id,
            "object_type": normalized_type,
            "authority": normalized_authority,
            "object_ref": object_ref,
            "object_schema": object_schema,
            "schema_domain_verified": schema_verified,
            "firewall_contract": {
                "forecast_and_simulation_are_distinct": True,
                "simulation_is_sandbox": True,
                "simulation_can_be_forecast": False,
                "simulation_can_be_observation": False,
                "simulation_can_be_source_evidence": False,
                "simulation_can_be_consent": False,
                "simulation_can_be_selection": False,
                "simulation_can_enter_live_wall_as_evidence": False,
                "simulation_can_mutate_wall": False,
                "forecast_can_be_simulation": False,
                "known_opposite_domain_schema_fails_closed": True,
                "unknown_schema_does_not_determine_type": True,
            },
            "result": result,
            "note": note,
        }
        manifest_hash = _sha(source_manifest)
        fingerprint = _sha(
            {
                "source_manifest_sha256": manifest_hash,
                "metadata": self._metadata(),
            }
        )

        with self.store.connect() as con:
            existing_row = con.execute(
                """
                SELECT * FROM forecast_simulation_firewall_receipts
                WHERE relation_id=? AND request_id=?
                """,
                (relation_id, request_id),
            ).fetchone()
        if existing_row is not None:
            existing = self._item(existing_row)
            if existing["receipt_fingerprint"] != fingerprint:
                raise ValueError(
                    ERROR
                    + ": request_id already has a different frozen "
                    + "firewall decision"
                )
            verification = self.verify_receipt(
                existing["receipt_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR
                    + ": existing firewall receipt failed readback "
                    + "verification"
                )
            existing["verification"] = verification
            existing["deduplicated"] = True
            return existing

        receipt_id = "forecast-simulation-firewall-" + uuid.uuid4().hex
        created_at = datetime.now().astimezone().isoformat()
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO forecast_simulation_firewall_receipts(
                    receipt_id,relation_id,request_id,object_type,authority,
                    object_ref,object_schema,schema_domain_verified,
                    canonical_surface,firewall_status,result_json,
                    source_manifest_json,source_manifest_sha256,
                    receipt_fingerprint,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    request_id,
                    normalized_type,
                    normalized_authority,
                    object_ref,
                    object_schema,
                    int(schema_verified),
                    canonical_surface,
                    "PASS",
                    _json(result),
                    _json(source_manifest),
                    manifest_hash,
                    fingerprint,
                    note,
                    created_at,
                ),
            )
            self.store._audit(
                con,
                relation_id,
                "FORECAST_SIMULATION_FIREWALL_CAP195",
                "forecast_simulation_firewall",
                receipt_id,
                actor=actor,
                payload={
                    "request_id": request_id,
                    "object_type": normalized_type,
                    "authority": normalized_authority,
                    "object_schema": object_schema,
                    "schema_domain_verified": schema_verified,
                    "canonical_surface": canonical_surface,
                    "firewall_status": "PASS",
                    "simulation_can_be_forecast": False,
                    "simulation_can_be_source_evidence": False,
                    "simulation_can_enter_live_wall_as_evidence": False,
                    "output_mutates_state": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM forecast_simulation_firewall_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        item = self._item(row)
        item["deduplicated"] = False
        item["verification"] = self.verify_receipt(receipt_id)
        return item

    def latest_receipt(
        self,
        relation_id: str,
        *,
        object_type: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_receipts(
            relation_id,
            object_type=object_type,
            limit=1,
        )
        return items[0] if items else None

    def list_receipts(
        self,
        relation_id: str,
        *,
        object_type: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(500, int(limit)))
        normalized_type = None
        if object_type is not None:
            normalized_type = self._object_type(object_type)
        sql = """
            SELECT * FROM forecast_simulation_firewall_receipts
            WHERE relation_id=?
        """
        params: list[Any] = [relation_id]
        if normalized_type is not None:
            sql += " AND object_type=?"
            params.append(normalized_type)
        sql += " ORDER BY created_at DESC,receipt_id DESC LIMIT ?"
        params.append(limit)
        with self.store.connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._item(row) for row in rows]

    def verify_receipt(self, receipt_id: str) -> dict[str, Any]:
        receipt_id = self._clean(receipt_id, 300)
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM forecast_simulation_firewall_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        if row is None:
            raise KeyError(receipt_id)
        item = self._item(row)
        errors: list[str] = []
        manifest = item["source_manifest"]
        result = manifest.get("result") or {}
        checks = {
            "relation_id_mismatch": (
                item["relation_id"],
                manifest.get("relation_id"),
            ),
            "request_id_mismatch": (
                item["request_id"],
                manifest.get("request_id"),
            ),
            "object_type_mismatch": (
                item["object_type"],
                manifest.get("object_type"),
            ),
            "authority_mismatch": (
                item["authority"],
                manifest.get("authority"),
            ),
            "object_ref_mismatch": (
                item["object_ref"],
                manifest.get("object_ref"),
            ),
            "object_schema_mismatch": (
                item["object_schema"],
                manifest.get("object_schema"),
            ),
            "schema_domain_verified_mismatch": (
                item["schema_domain_verified"],
                manifest.get("schema_domain_verified"),
            ),
            "canonical_surface_mismatch": (
                item["canonical_surface"],
                result.get("canonical_surface"),
            ),
            "result_mismatch": (
                item["result"],
                result,
            ),
            "note_mismatch": (
                item["note"],
                manifest.get("note"),
            ),
        }
        for error, (actual, expected) in checks.items():
            if actual != expected:
                errors.append(error)
        if item["firewall_status"] != "PASS":
            errors.append("firewall_status_mismatch")

        expected_hash = _sha(manifest)
        if expected_hash != item["source_manifest_sha256"]:
            errors.append("source_manifest_sha256_mismatch")
        expected_fingerprint = _sha(
            {
                "source_manifest_sha256": expected_hash,
                "metadata": self._metadata(),
            }
        )
        if expected_fingerprint != item["receipt_fingerprint"]:
            errors.append("receipt_fingerprint_mismatch")

        expected_authority = self._expected_authority(
            item["object_type"]
        )
        if item["authority"] != expected_authority:
            errors.append("stored_authority_contract_mismatch")

        schema_domain, schema_verified = self._schema_domain(
            item["object_schema"]
        )
        if schema_verified and schema_domain != item["object_type"]:
            errors.append("stored_schema_domain_mismatch")
        if item["schema_domain_verified"] != schema_verified:
            errors.append("stored_schema_verification_mismatch")

        if item["object_type"] == "FORECAST":
            if item["canonical_surface"] != "FORECAST_REPORT":
                errors.append("forecast_surface_mismatch")
            if not item["result"].get("may_render_as_forecast"):
                errors.append("forecast_render_permission_missing")
            if item["result"].get("may_render_as_simulation"):
                errors.append("forecast_simulation_relabel_forbidden")
        elif item["object_type"] == "SIMULATION":
            if item["canonical_surface"] != "SIMULATION_REPORT":
                errors.append("simulation_surface_mismatch")
            forbidden_truthy = {
                "may_render_as_forecast",
                "may_be_called_observation",
                "may_be_called_source_evidence",
                "may_be_called_consent",
                "may_be_called_selection",
                "may_enter_live_wall_as_evidence",
                "model_output_can_override_gate_evidence",
                "model_output_can_move_formal_state",
                "simulation_frequency_is_forecast_probability",
                "simulation_frequency_is_behavior_probability",
                "simulation_frequency_is_consent_probability",
                "simulation_frequency_is_hidden_desire_probability",
            }
            for key in forbidden_truthy:
                if item["result"].get(key):
                    errors.append("simulation_firewall_violation:" + key)
        else:
            errors.append("unsupported_object_type")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "receipt_id": receipt_id,
            "errors": errors,
        }
