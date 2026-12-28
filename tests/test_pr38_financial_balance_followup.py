import test_pr38_financial_money_integrity as base

class FinancialBalanceFollowupTests(base.MoneyIntegrityTests):
    def dated_balance(self,amount,ref,date,account=None):
        return self.store.add_balance_snapshot(account_id=(account or self.a)["account_id"],balance_minor=amount,
            currency="USD",observed_at=date,source_kind="fixture",source_ref=ref)
    def selected(self,account=None):
        return next(x for x in self.store.state(person_id="fixture")["accounts"]
                    if x["account_id"]==(account or self.a)["account_id"])

    def test_latest_balance_uses_explicit_instant_not_local_string_order(self):
        later=self.dated_balance(10,"a","2027-01-01T09:00-06:00")
        self.dated_balance(20,"b","2027-01-01T14:00Z")
        self.assertEqual(self.selected()["latest_balance"]["snapshot_id"],later["snapshot_id"])

    def test_unknown_historical_timestamp_holds_only_selected_account(self):
        self.dated_balance(10,"a","2027-01-01T09:00Z")
        self.dated_balance(20,"b","2027-01-02")
        other=self.dated_balance(30,"c","2027-01-01T10:00Z",self.b)
        before=self.store.db_path.read_bytes()
        self.assertIsNone(self.selected()["latest_balance"])
        self.assertEqual(self.selected()["latest_balance_status"],"held_observation_time")
        self.assertEqual(self.selected(self.b)["latest_balance"]["snapshot_id"],other["snapshot_id"])
        self.assertEqual(self.store.db_path.read_bytes(),before)

    def test_conflicting_same_instant_balances_are_not_arbitrarily_selected(self):
        self.dated_balance(10,"a","2027-01-01T09:00-06:00")
        self.dated_balance(20,"b","2027-01-01T15:00Z")
        self.assertIsNone(self.selected()["latest_balance"])
        self.assertEqual(self.selected()["latest_balance_status"],"held_conflicting_observation")

    def test_corrupt_currency_or_numeric_storage_is_not_a_known_balance(self):
        record=self.dated_balance(10,"a","2027-01-01T09:00Z")
        with self.store.connect() as c:
            c.execute("UPDATE balance_snapshots SET balance_minor=1.25 WHERE snapshot_id=?",(record["snapshot_id"],))
        self.assertIsNone(self.selected()["latest_balance"])
        self.assertEqual(self.selected()["latest_balance_status"],"held_invalid_observation")

    def test_invalid_offset_is_not_normalized(self):
        self.dated_balance(10,"a","2027-01-01T09:00+05:99")
        self.assertIsNone(self.selected()["latest_balance"])
        self.assertEqual(self.selected()["latest_balance_status"],"held_observation_time")

    def test_equal_observed_facts_have_stable_source_selection(self):
        a=self.dated_balance(10,"a","2027-01-01T09:00-06:00")
        b=self.dated_balance(10,"b","2027-01-01T15:00Z")
        result=self.selected()
        self.assertEqual(result["latest_balance_status"],"recorded_observation")
        self.assertEqual(result["latest_balance"]["snapshot_id"],min(a["snapshot_id"],b["snapshot_id"]))

    def test_bounded_history_never_reports_a_truncated_latest(self):
        from services.financial.msc_financial_balance_review import MAX_BALANCE_OBSERVATIONS
        first=self.dated_balance(10,"a","2027-01-01T09:00Z")
        with self.store.connect() as c:
            c.executemany("""INSERT INTO balance_snapshots SELECT ?,account_id,balance_minor,
                          available_minor,currency,observed_at,source_kind,?,source_sha256,
                          metadata_json,created_at FROM balance_snapshots WHERE snapshot_id=?""",
                          [(f"synthetic-{i}",f"synthetic-{i}",first["snapshot_id"]) for i in range(MAX_BALANCE_OBSERVATIONS)])
        self.assertIsNone(self.selected()["latest_balance"])
        self.assertEqual(self.selected()["latest_balance_status"],"held_observation_limit")
