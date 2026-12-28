import tempfile
import unittest
from pathlib import Path
from services.financial.msc_financial_store import FinancialStore

class ReviewProposalTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.store=FinancialStore(Path(temp.name)/"fixture.db")
        self.account=self.store.create_account(person_id="fixture",name="Synthetic",account_type="cash",currency="USD")
        self.merchant=self.store.upsert_merchant("private-fixture-marker")
        self.category=self.store.create_category("Fixture category")
        self.other=self.store.create_category("Another fixture category")
        self.tx=self.store.add_transaction(account_id=self.account["account_id"],amount_minor=-250,
            currency="USD",description="private-fixture-marker",occurred_at="2027-01-01T12:00Z",transaction_type="purchase",
            merchant_id=self.merchant["merchant_id"],source_kind="fixture",source_ref="tx-private-marker")
        self.rule={"rule_id":"fixture-rule","merchant_id":self.merchant["merchant_id"],"transaction_type":"purchase",
                   "category_id":self.category["category_id"]}
        self.ob=self.store.add_obligation(person_id="fixture",payee="private-fixture-marker",obligation_type="subscription",
            currency="USD",amount_minor=250,next_due_at="2027-01-15",source_kind="fixture",source_ref="ob-private-marker",cadence="monthly")
    def classification(self,**changes):
        args=dict(person_id="fixture",transaction_id=self.tx["transaction_id"],
                  expected_updated_at=self.tx["updated_at"],rules=[self.rule])
        return self.store.preview_category_classification(**dict(args,**changes))
    def recurring(self,**changes):
        args=dict(person_id="fixture",obligation_id=self.ob["obligation_id"],expected_updated_at=self.ob["updated_at"],
                  dates=["2027-01-15","2027-02-15"],currency="USD")
        return self.store.preview_recurring_proposal(**dict(args,**changes))
    def test_exact_classification_preview_has_no_write_or_private_text(self):
        before=self.store.db_path.read_bytes()
        result=self.classification()
        self.assertEqual(result["status"],"review_required")
        self.assertEqual(result["proposed_category_id"],self.category["category_id"])
        self.assertFalse(result["applied"])
        self.assertEqual(result,self.classification())
        self.assertNotIn("private-marker",str(result))
        self.assertNotIn("private-fixture-marker",str(result))
        self.assertEqual(before,self.store.db_path.read_bytes())
    def test_conflicting_or_absent_rule_is_not_applied(self):
        conflicting={**self.rule,"rule_id":"other-rule","category_id":self.other["category_id"]}
        result=self.classification(rules=[self.rule,conflicting])
        self.assertEqual(result["status"],"held")
        self.assertIsNone(result["proposed_category_id"])
        self.assertEqual(self.classification(rules=[{**self.rule,"transaction_type":"income"}])["status"],"no_match")
    def test_classification_scope_revision_and_inactive_category(self):
        self.assertEqual(self.classification(person_id="foreign")["status"],"held")
        self.assertEqual(self.classification(expected_updated_at="stale")["status"],"held")
        with self.store.connect() as c:c.execute("UPDATE categories SET status='archived' WHERE category_id=?",(self.category["category_id"],))
        self.assertEqual(self.classification()["status"],"held")
    def test_rule_validation_before_database_access(self):
        for rules in ([self.rule,self.rule],[{**self.rule,"description":"private"}],[],[{}]):
            with self.subTest(rules=rules),self.assertRaises(ValueError):self.classification(rules=rules)
    def test_recurring_explicit_dates_only_no_posting_or_scheduling(self):
        before=self.store.db_path.read_bytes()
        result=self.recurring()
        self.assertEqual(result["status"],"review_required")
        self.assertEqual(result["proposed_total_minor"],"500")
        self.assertEqual([r["date"] for r in result["occurrences"]],["2027-01-15","2027-02-15"])
        self.assertFalse(result["scheduled"]);self.assertFalse(result["payment_performed"])
        self.assertEqual(result,self.recurring())
        self.assertNotIn("private-fixture-marker",str(result))
        self.assertEqual(before,self.store.db_path.read_bytes())
    def test_recurring_invalid_or_ambiguous_input_held(self):
        for dates in ([],["2027-01-15","2027-01-15"],["2027-02-15","2027-01-15"],["2027-01-15","2029-01-15"]):
            with self.subTest(dates=dates),self.assertRaises(ValueError):self.recurring(dates=dates)
        self.assertEqual(self.recurring(dates=["2027-02-15"])["status"],"held")
        self.assertEqual(self.recurring(person_id="foreign")["status"],"held")
        self.assertEqual(self.recurring(currency="EUR")["status"],"held")
    def test_revision_or_retirement_invalidates_recurring_preview(self):
        self.store.retire_reviewed_obligation(person_id="fixture",obligation_id=self.ob["obligation_id"],
              expected_updated_at=self.ob["updated_at"],review_ref="fixture-retire")
        self.assertEqual(self.recurring()["status"],"held")

    def test_changed_category_revision_requires_new_review_digest(self):
        previous=self.classification()["review_sha256"]
        with self.store.connect() as c:
            c.execute("UPDATE categories SET updated_at='2027-01-01T00:00:00Z' WHERE category_id=?",(self.category["category_id"],))
        self.assertNotEqual(self.classification()["review_sha256"],previous)
    def test_historical_duplicate_source_holds_recurring_proposal(self):
        with self.store.connect() as c:
            c.execute("""INSERT INTO obligations SELECT 'duplicate',person_id,account_id,payee,
                       obligation_type,amount_minor,currency,cadence,next_due_at,status,source_kind,
                       source_ref,metadata_json,created_at,updated_at FROM obligations WHERE obligation_id=?""",
                       (self.ob["obligation_id"],))
        self.assertEqual(self.recurring()["status"],"held")

    def apply(self,**changes):
        preview=self.classification()
        args=dict(person_id="fixture",transaction_id=self.tx["transaction_id"],expected_updated_at=self.tx["updated_at"],
                  rules=[self.rule],expected_review_sha256=preview["review_sha256"],confirm=True,actor="fixture-owner")
        return self.store.apply_reviewed_classification(**dict(args,**changes))
    def test_reviewed_classification_creates_only_category_correction(self):
        receipt=self.apply()
        self.assertEqual(receipt["status"],"applied")
        self.assertFalse(receipt["payment_performed"])
        with self.store.connect() as c:
            prior=c.execute("SELECT * FROM transactions WHERE transaction_id=?",(self.tx["transaction_id"],)).fetchone()
            new=c.execute("SELECT * FROM transactions WHERE transaction_id=?",(receipt["replacement_transaction_id"],)).fetchone()
            self.assertEqual(prior["status"],"superseded")
            self.assertEqual(new["category_id"],self.category["category_id"])
            self.assertEqual(new["supersedes_id"],prior["transaction_id"])
            for field in ("account_id","amount_minor","currency","occurred_at","posted_at","description","merchant_id"):
                self.assertEqual(new[field],prior[field],field)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions WHERE status!='superseded'").fetchone()[0],1)
        with self.assertRaises(ValueError):self.apply()
    def test_classification_apply_requires_exact_current_review_and_confirmation(self):
        pin=self.classification()["review_sha256"]
        with self.assertRaises(ValueError):self.apply(confirm=False)
        with self.assertRaises(ValueError):self.apply(expected_review_sha256="0"*64)
        with self.store.connect() as c:
            c.execute("UPDATE categories SET updated_at='2027-01-01T00:01:00Z' WHERE category_id=?",(self.category["category_id"],))
        with self.assertRaises(ValueError):self.apply(expected_review_sha256=pin)
        self.assertEqual(self.store.list_transactions(person_id="fixture")[0]["transaction_id"],self.tx["transaction_id"])
    def test_interrupted_classification_preserves_original(self):
        from unittest.mock import patch
        with patch.object(self.store,"_event",side_effect=RuntimeError("fixture interruption")):
            with self.assertRaises(RuntimeError):self.apply()
        self.assertEqual(self.store.list_transactions(person_id="fixture")[0]["transaction_id"],self.tx["transaction_id"])
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)

    def record_recurring(self,**changes):
        pin=self.recurring()["review_sha256"]
        args=dict(person_id="fixture",obligation_id=self.ob["obligation_id"],expected_updated_at=self.ob["updated_at"],
                  dates=["2027-01-15","2027-02-15"],currency="USD",proposal_id="fixture-recurring-1",
                  expected_review_sha256=pin,confirm=True,actor="fixture-owner")
        return self.store.record_reviewed_recurring_proposal(**dict(args,**changes))
    def test_recurring_draft_persists_and_replays_without_posting(self):
        first=self.record_recurring()
        self.assertEqual(first["status"],"draft")
        self.assertEqual(first,self.record_recurring())
        self.assertFalse(first["scheduled"]);self.assertFalse(first["payment_performed"])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_proposals").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)
    def test_recurring_draft_read_holds_stale_source_after_revision(self):
        first=self.record_recurring()
        successor=self.store.revise_reviewed_obligation(person_id="fixture",obligation_id=self.ob["obligation_id"],
            expected_updated_at=self.ob["updated_at"],review_ref="edit",amount_minor=300,next_due_at="2027-01-16",
            confirm=True,actor="fixture-owner")
        stale=self.store.read_recurring_proposal(person_id="fixture",proposal_id=first["proposal_id"])
        self.assertEqual(stale["source_state"],"held_source_changed")
        self.assertEqual(stale["status"],"draft")
        self.assertEqual(stale["review_sha256"],first["review_sha256"])
        self.assertNotEqual(successor["obligation_id"],self.ob["obligation_id"])
        with self.assertRaises(KeyError):self.store.read_recurring_proposal(person_id="foreign",proposal_id=first["proposal_id"])
    def test_recurring_draft_requires_exact_current_review(self):
        with self.assertRaises(ValueError):self.record_recurring(confirm=False)
        with self.assertRaises(ValueError):self.record_recurring(expected_review_sha256="0"*64)
        self.record_recurring()
        with self.assertRaises(ValueError):self.record_recurring(actor="other")
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_proposals").fetchone()[0],1)
    def test_recurring_draft_interrupt_rolls_back(self):
        from unittest.mock import patch
        with patch.object(self.store,"_event",side_effect=RuntimeError("fixture interruption")):
            with self.assertRaises(RuntimeError):self.record_recurring()
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_proposals").fetchone()[0],0)

    def test_additive_draft_table_reopen_preserves_prior_synthetic_rows(self):
        # Fixture-only historical schema: the new table/index did not exist.
        with self.store.connect() as c:
            c.execute("DROP TABLE recurring_proposals")
            before=[tuple(row) for row in c.execute("SELECT * FROM obligations")]
        reopened=FinancialStore(self.store.db_path)
        with reopened.connect() as c:
            self.assertEqual([tuple(row) for row in c.execute("SELECT * FROM obligations")],before)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_proposals").fetchone()[0],0)
        self.store=reopened
        self.assertEqual(self.record_recurring()["status"],"draft")
    def test_corrupted_draft_is_not_presented_as_current(self):
        draft=self.record_recurring()
        with self.store.connect() as c:
            c.execute("UPDATE recurring_proposals SET occurrences_json='invalid',review_sha256='private-marker' WHERE proposal_id=?",(draft["proposal_id"],))
        result=self.store.read_recurring_proposal(person_id="fixture",proposal_id=draft["proposal_id"])
        self.assertEqual(result["source_state"],"held_source_changed")
        self.assertEqual(result["occurrences"],[])
        self.assertNotIn("private-marker",str(result))
    def test_retirement_holds_existing_draft_without_erasing_it(self):
        first=self.record_recurring()
        self.store.retire_reviewed_obligation(person_id="fixture",obligation_id=self.ob["obligation_id"],
            expected_updated_at=self.ob["updated_at"],review_ref="cancel")
        held=self.store.read_recurring_proposal(person_id="fixture",proposal_id=first["proposal_id"])
        self.assertEqual(held["source_state"],"held_source_changed")
        self.assertEqual(held["review_sha256"],first["review_sha256"])
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_proposals").fetchone()[0],1)
    def test_concurrent_same_recurring_draft_is_one_record(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda _:self.record_recurring(),range(2)))
        self.assertEqual(rows[0],rows[1])
        with self.store.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_proposals").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM financial_events WHERE event_type='RECURRING_DRAFT_RECORDED'").fetchone()[0],1)
    def test_classification_pin_cannot_be_reused_after_source_fact_changes(self):
        previous=self.classification()["review_sha256"]
        with self.store.connect() as c:
            c.execute("UPDATE transactions SET amount_minor=-251 WHERE transaction_id=?",(self.tx["transaction_id"],))
        self.assertNotEqual(self.classification()["review_sha256"],previous)
        with self.assertRaises(ValueError):self.apply(expected_review_sha256=previous)
        self.assertEqual(self.store.list_transactions(person_id="fixture")[0]["transaction_id"],self.tx["transaction_id"])
