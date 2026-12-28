import sqlite3
import unittest
from datetime import datetime, timezone
from services.ingest.msc_ingest_backlog_detail import (
    age_distribution, domain_breakdown, hourly_flow, install_transition_journal,
)

AS_OF = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)

class BacklogDetailTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.addCleanup(self.c.close)
        self.c.execute('CREATE TABLE artifacts(id TEXT PRIMARY KEY,status TEXT,disposition TEXT,created_at TEXT,domain TEXT)')

    def add(self, id, lane='REVIEW_REQUIRED', created='2026-12-15T10:00:00Z', domain='knowledge', status='STAGED'):
        self.c.execute('INSERT INTO artifacts VALUES(?,?,?,?,?)',(id,status,lane,created,domain))

    def install(self):
        install_transition_journal(self.c)
        self.c.execute("UPDATE ingest_queue_coverage SET started_at='2026-12-15T09:30:00.000Z'")
        self.c.commit()

    def test_legacy_age_is_separate_proxy_and_bad_dates_counted(self):
        for i,minute in enumerate((0,15,30,45)):
            self.add(str(i),created=f'2026-12-15T10:{minute:02}:00Z')
        self.add('bad',created='bad')
        self.add('future',created='2026-12-16T00:00:00Z')
        self.add('retired',status='REJECTED')
        r=age_distribution(self.c,as_of=AS_OF)['lanes']['REVIEW_REQUIRED']
        self.assertEqual(r['legacy_artifact_age_proxy'],{'samples':4,'oldest_seconds':7200,'p50_seconds':5400,'p95_seconds':7200})
        self.assertEqual(r['observed_queue_age']['samples'],0)
        self.assertEqual(r['invalid_or_missing'],2)

    def test_observed_age_after_entry_and_lane_change(self):
        self.install()
        self.add('a')
        self.c.execute("UPDATE artifacts SET disposition='QUARANTINE' WHERE id='a'")
        self.c.execute("UPDATE ingest_queue_transitions SET occurred_at='2026-12-15T11:30:00.000Z' WHERE to_lane='QUARANTINE'")
        r=age_distribution(self.c,as_of=AS_OF)['lanes']
        self.assertEqual(r['QUARANTINE']['observed_queue_age']['oldest_seconds'],1800)
        self.assertEqual(r['REVIEW_REQUIRED']['observed_queue_age']['samples'],0)

    def test_transition_receipts_atomic_and_noop_free(self):
        self.install()
        self.add('a')
        self.c.commit()
        self.c.execute("UPDATE artifacts SET status='APPROVED' WHERE id='a'")
        self.c.rollback()
        self.assertEqual(self.c.execute('SELECT count(*) FROM ingest_queue_transitions').fetchone()[0],1)
        self.c.execute("UPDATE artifacts SET status='STAGED' WHERE id='a'")
        self.assertEqual(self.c.execute('SELECT count(*) FROM ingest_queue_transitions').fetchone()[0],1)
        self.c.commit()
        install_transition_journal(self.c)
        self.assertEqual(self.c.execute('SELECT count(*) FROM ingest_queue_transitions').fetchone()[0],1)
        self.assertEqual(self.c.execute('SELECT started_at FROM ingest_queue_coverage').fetchone()[0],'2026-12-15T09:30:00.000Z')

    def test_hourly_rates_reconcile_and_unknown_hours_not_zero(self):
        self.install()
        self.add('a')
        self.c.execute("UPDATE artifacts SET disposition='QUARANTINE' WHERE id='a'")
        self.c.execute("UPDATE artifacts SET status='APPROVED' WHERE id='a'")
        self.add('b')
        self.c.execute("DELETE FROM artifacts WHERE id='b'")
        self.c.execute("UPDATE ingest_queue_transitions SET occurred_at='2026-12-15T10:30:00.000Z'")
        r=hourly_flow(self.c,as_of=AS_OF,hours=4)['buckets']
        self.assertEqual([b['coverage'] for b in r],['unavailable','partial','complete','complete'])
        self.assertIsNone(r[0]['arrivals'])
        self.assertEqual([r[2][k] for k in ('arrivals','clearances','removals','lane_transfers')],[2,1,1,1])
        self.assertEqual(r[3]['arrivals'],0)
        self.assertEqual(self.c.execute('SELECT count(*) FROM ingest_queue_transitions').fetchone()[0],5)

    def test_legacy_no_fabricated_history_and_domain_reconciliation(self):
        self.add('a',domain='knowledge')
        self.add('b',lane='QUARANTINE',domain='SECRET_UNKNOWN_LABEL')
        self.add('c',domain=None)
        self.add('d',status='REJECTED')
        self.assertFalse(hourly_flow(self.c,as_of=AS_OF)['available'])
        report=domain_breakdown(self.c)
        self.assertEqual(sum(x['artifacts'] for x in report['counts']),3)
        self.assertNotIn('SECRET_UNKNOWN_LABEL',str(report))
        self.assertEqual(sum(x['artifacts'] for x in report['counts'] if x['domain']=='unknown'),2)
        self.c.commit()
        self.install()
        self.assertEqual(self.c.execute('SELECT count(*) FROM ingest_queue_transitions').fetchone()[0],0)

if __name__ == '__main__':
    unittest.main()
