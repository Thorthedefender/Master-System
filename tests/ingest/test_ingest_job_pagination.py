import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_store import IngestStore


class IngestJobPaginationTests(unittest.TestCase):
    def test_job_inventory_pages_are_stable_and_non_overlapping(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-page-") as td:
            store = IngestStore(Path(td) / "ingest.sqlite3")
            with store.connect() as c:
                rows = []
                for i in range(505):
                    job_id = f"ing_page_{i:04d}"
                    rows.append(
                        (
                            job_id,
                            f"{job_id}.zip",
                            f"/drop/{job_id}.zip",
                            f"{i + 1:064x}"[-64:],
                            1,
                            None,
                            "STAGED",
                            "AUTO_STAGE",
                            "{}",
                            None,
                            "2026-09-27T00:00:00+00:00",
                            "2026-09-27T00:00:00+00:00",
                        )
                    )
                c.executemany(
                    """
                    INSERT INTO jobs(
                        id,source_name,source_path,source_sha256,size_bytes,
                        source_project,status,disposition,summary_json,error,
                        created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    rows,
                )

            first = store.list_jobs(limit=500, offset=0)
            second = store.list_jobs(limit=500, offset=500)
            self.assertEqual(len(first), 500)
            self.assertEqual(len(second), 5)
            first_ids = {job["id"] for job in first}
            second_ids = {job["id"] for job in second}
            self.assertTrue(first_ids.isdisjoint(second_ids))
            self.assertEqual(len(first_ids | second_ids), 505)
            self.assertEqual(first[0]["id"], "ing_page_0504")
            self.assertEqual(second[-1]["id"], "ing_page_0000")


if __name__ == "__main__":
    unittest.main()
