"""PR37-096 atomic native multi-source withdrawal regressions."""
import hashlib
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from services.fabric import msc_source_withdrawal as w
from services.fabric.msc_context_manifest import ContextHold


class WithdrawalBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "cycles.sqlite"
        self.con = sqlite3.connect(self.path)
        self.addCleanup(self.con.close)
        self.con.executescript("CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY);" + w.DDL)
        self.con.execute("BEGIN IMMEDIATE")
        self.now = datetime.now(timezone.utc)
        self.entries = [
            {"lane": "domain_input", "reference": "a" * 64, "token": "t" * 32},
            {"lane": "domain_grant", "reference": "b" * 64, "token": "u" * 32},
        ]
        self.keys = [w.key(r["lane"], r["reference"]) for r in self.entries]
        self.grants = [
            {"grant_id": "owner-grant-" + str(i), "operator": "owner", "source_key": k,
             "token_sha256": hashlib.sha256(r["token"].encode()).hexdigest(),
             "expires_at": (self.now + timedelta(minutes=5)).isoformat()}
            for i, (r, k) in enumerate(zip(self.entries, self.keys))
        ]
        self.env = {w.ENV: json.dumps(self.grants)}

    def batch(self, entries=None):
        return w.withdraw_many(self.con, self.entries if entries is None else entries,
                               self.now, environ=self.env)

    def assert_unwithdrawn(self):
        for k in self.keys:
            self.assertIsNone(w.load(self.con, k))
        self.assertTrue(self.con.in_transaction)

    def test_batch_commit_and_exact_retry(self):
        result = self.batch()
        self.assertTrue(result["registry_atomic"])
        self.assertFalse(result["cross_store_atomic"])
        self.assertFalse(result["grants_authority"])
        self.assertEqual(result, self.batch())
        self.assertEqual([r["source_key"] for r in result["receipts"]], self.keys)
        with sqlite3.connect(self.path) as peer:
            for k in self.keys:
                self.assertIsNone(w.load(peer, k))
            self.con.commit()
            for k in self.keys:
                with self.assertRaises(ContextHold):
                    w.require_keys(peer, [k])

    def test_second_grant_denied_rolls_back_first(self):
        self.env[w.ENV] = json.dumps(self.grants[:1])
        with self.assertRaises(PermissionError):
            self.batch()
        self.assert_unwithdrawn()

    def test_failed_second_tombstone_rolls_back_batch(self):
        self.con.execute(
            "CREATE TEMP TRIGGER reject_second BEFORE INSERT ON cognitive_source_withdrawal_tombstones "
            "WHEN NEW.source_key='" + self.keys[1] + "' BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.batch()
        self.assert_unwithdrawn()

    def test_failed_batch_preserves_prior_withdrawal(self):
        prior = w.withdraw(self.con, **self.entries[0], now=self.now, environ=self.env)
        self.env[w.ENV] = json.dumps(self.grants[:1])
        with self.assertRaises(PermissionError):
            self.batch()
        self.assertEqual(w.load(self.con, self.keys[0]), prior)
        self.assertIsNone(w.load(self.con, self.keys[1]))

    def test_invalid_batch_does_not_write(self):
        for entries in ([], self.entries * 17, [self.entries[0]] * 2,
                        [self.entries[0], {**self.entries[1], "provider": "untrusted"}]):
            with self.subTest(entries_count=len(entries)), self.assertRaises(ValueError):
                self.batch(entries)
            self.assert_unwithdrawn()

    def test_changed_policy_rolls_back_batch(self):
        real = w.withdraw
        def changing(*args, **kwargs):
            receipt = real(*args, **kwargs)
            self.env[w.ENV] = "[]"
            return receipt
        with patch.object(w, "withdraw", side_effect=changing):
            with self.assertRaises(PermissionError):
                self.batch()
        self.assert_unwithdrawn()

    def test_caller_rollback_preserves_transaction_ownership(self):
        self.batch()
        self.con.rollback()
        for k in self.keys:
            self.assertIsNone(w.load(self.con, k))

    def test_forged_reauthorization_receipt_is_denied(self):
        receipt = self.batch()["receipts"][0]
        receipt["automatic_reauthorization"] = True
        receipt["receipt_sha256"] = w.digest({k: v for k, v in receipt.items()
                                               if k != "receipt_sha256"})
        self.con.execute("UPDATE cognitive_source_withdrawals SET receipt_json=? WHERE source_key=?",
                         (json.dumps(receipt), self.keys[0]))
        self.con.execute("UPDATE cognitive_source_withdrawal_tombstones SET receipt_sha256=? WHERE source_key=?",
                         (receipt["receipt_sha256"], self.keys[0]))
        with self.assertRaises(ValueError):
            w.require_keys(self.con, [self.keys[0]])

    def test_engine_entrypoint_commits_then_evicts(self):
        from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
        from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
        from services.fabric.msc_logic_rules import LogicRuleStore
        from services.fabric import msc_replay_cache as cache
        root = self.path.parent
        engine = CognitiveCycleEngine(root / "native-cycles.sqlite3",
                                      ExpandedCognitiveFabricStore(root / "fabric.sqlite3"),
                                      LogicRuleStore(root / "logic.sqlite3"))
        cache.evict_shared()
        self.addCleanup(cache.evict_shared)
        cache.shared_put("batch-fixture", b'{"facts":{}}')
        with patch.dict("os.environ", self.env):
            result = engine.withdraw_reasoning_sources(self.entries)
        self.assertEqual([r["source_key"] for r in result["receipts"]], self.keys)
        self.assertIsNone(cache.shared_get("batch-fixture"))
        with sqlite3.connect(engine.db_path) as peer:
            for k in self.keys:
                with self.assertRaises(ContextHold):
                    w.require_keys(peer, [k])


if __name__ == "__main__":
    unittest.main()
