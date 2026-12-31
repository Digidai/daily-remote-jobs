import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from jobboard.model import Job
from jobboard.store import Store


def job(key, posted, added=None, company="Acme"):
    return Job(
        key=key,
        title=f"Role {key}",
        company=company,
        location="Remote",
        category="c",
        posted=posted,
        added=added or posted,
        url=f"https://a.example/{key}",
    )


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_empty_repository(self):
        store = Store.load(self.root)
        self.assertEqual(store.jobs, [])
        self.assertEqual(store.seen, {})

    def test_save_and_load_round_trip(self):
        store = Store(root=self.root)
        store.jobs = [job("a", "2026-03-08"), job("b", "2026-03-09")]
        store.seen = {"a": "2026-03-08", "b": "2026-03-09", "rejected": "2026-03-09"}
        store.throttled = {"BulkCo": "2026-03-09"}
        store.market, store.market_days = {"c": 120}, 2
        store.save("Test Jobs", date(2026, 3, 10))

        payload = json.loads((self.root / "data" / "jobs.json").read_text())
        self.assertEqual(payload["count"], 2)
        self.assertEqual([j["key"] for j in payload["jobs"]], ["b", "a"])

        again = Store.load(self.root)
        self.assertEqual(again.jobs, store.jobs)
        self.assertEqual(again.seen, store.seen)
        self.assertEqual(again.throttled, {"BulkCo": "2026-03-09"})
        self.assertEqual(again.market, {"c": 120})
        self.assertEqual(again.market_days, 2)
        self.assertEqual(again.last_run, "2026-03-10")

    def test_prune_drops_expired_roles_and_old_bookkeeping(self):
        store = Store(root=self.root)
        store.jobs = [job("old", "2026-02-01"), job("new", "2026-03-09")]
        store.seen = {
            "old": "2026-02-01",
            "new": "2026-03-09",
            "ancient": "2026-01-01",
            "recent": "2026-03-05",
        }
        store.throttled = {"Old Bulk": "2026-02-01", "New Bulk": "2026-03-08"}
        expired = store.prune(date(2026, 3, 10), retention_days=14, throttle_days=7)
        self.assertEqual(expired, 1)
        self.assertEqual([j.key for j in store.jobs], ["new"])
        self.assertEqual(set(store.seen), {"new", "recent"})
        self.assertEqual(set(store.throttled), {"New Bulk"})

    def test_throttled_companies_window(self):
        store = Store(root=self.root)
        store.throttled = {"A": "2026-03-01", "B": "2026-03-09"}
        self.assertEqual(store.throttled_companies(date(2026, 3, 10), 7), ["B"])

    def test_listed_jobs_count_as_seen(self):
        store = Store(root=self.root)
        store.jobs = [job("a", "2026-03-08")]
        store.save("Test Jobs", date(2026, 3, 10))
        (self.root / "data" / "state.json").unlink()
        self.assertIn("a", Store.load(self.root).seen)


if __name__ == "__main__":
    unittest.main()
