"""Non-regression: jobs are stored in memory only, never in SQLite."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import db
from app.services import jobs as job_service


class JobsMemoryStoreTests(unittest.TestCase):
    def test_db_has_no_job_table_api(self) -> None:
        self.assertFalse(hasattr(db, "create_job"))
        self.assertFalse(hasattr(db, "get_job"))
        self.assertFalse(hasattr(db, "list_jobs"))
        self.assertFalse(hasattr(db, "update_job"))
        self.assertFalse(hasattr(db, "reset_interrupted_jobs"))

    def test_memory_store_round_trip(self) -> None:
        created = job_service.create_job_record(
            "video.mp4", "auto", {"count": 5, "mode": "auto"}
        )
        self.assertEqual(created["status"], "queued")
        fetched = job_service.get_job_record(created["id"])
        self.assertIsNotNone(fetched)
        assert fetched is not None
        self.assertEqual(fetched["filename"], "video.mp4")
        self.assertIsNone(fetched["result"])

        job_service.update_job_record(
            created["id"], status="completed", result={"shorts": [{"id": "1"}]}
        )
        updated = job_service.get_job_record(created["id"])
        assert updated is not None
        self.assertEqual(updated["status"], "completed")
        self.assertEqual(updated["result"]["shorts"][0]["id"], "1")

        listed = job_service.list_job_records(10)
        self.assertTrue(any(item["id"] == created["id"] for item in listed))


if __name__ == "__main__":
    unittest.main()
