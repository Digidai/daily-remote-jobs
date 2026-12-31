import tempfile
import unittest
from datetime import date
from pathlib import Path

from jobboard.collect import collect
from jobboard.model import job_key
from jobboard.store import Store

from .helpers import FakeApi, make_topic, record

TODAY = date(2026, 3, 10)


def run(pages, topic=None, store=None, **kwargs):
    topic = topic or make_topic()
    api = FakeApi(pages)
    store = store or Store(root=Path(tempfile.mkdtemp()))
    report = collect(topic, api, store, TODAY, **kwargs)
    return report, store, api


class CollectTest(unittest.TestCase):
    def test_accepts_new_roles_and_assigns_categories(self):
        pages = {
            "engineer": [[record("e1", "Backend Engineer (Remote)", "Acme")]],
            "designer": [[record("d1", "Remote Product Designer", "Globex")]],
        }
        report, store, _ = run(pages)
        self.assertEqual(len(report.added), 2)
        by_title = {j.title: j for j in store.jobs}
        self.assertEqual(by_title["Backend Engineer (Remote)"].category, "engineering")
        self.assertEqual(by_title["Remote Product Designer"].category, "design")
        job = by_title["Backend Engineer (Remote)"]
        self.assertEqual(job.key, job_key("e1"))
        self.assertEqual(job.added, "2026-03-10")
        self.assertEqual(job.posted, "2026-03-09")
        self.assertEqual(job.location, "Berlin, Berlin, Germany")
        self.assertEqual(store.market, {"engineering": 1, "design": 1})

    def test_prefers_the_employer_application_page(self):
        pages = {
            "engineer": [
                [
                    record(
                        "e1", "Remote Engineer", "Acme", apply_url="https://acme.example/careers/1"
                    )
                ]
            ],
            "designer": [[]],
        }
        _, store, _ = run(pages)
        self.assertEqual(store.jobs[0].url, "https://acme.example/careers/1")

    def test_filters_titles_companies_and_incomplete_records(self):
        pages = {
            "engineer": [
                [
                    record("e1", "Platform Engineer", "Acme"),
                    record("e2", "Engineer (not remote)", "Acme"),
                    record("e3", "Remote Engineer", "Blocked Inc"),
                    record("e4", "Remote Engineer", ""),
                    record("e5", "Remote Engineer", "Acme", url="javascript:alert(1)"),
                    record("e6", "Remote Engineer", "Acme", posted_date="2025-01-01"),
                    record("e7", "Remote Engineer", "Initech"),
                ]
            ],
            "designer": [[]],
        }
        report, store, _ = run(pages)
        self.assertEqual([j.company for j in store.jobs], ["Initech"])
        self.assertEqual(report.rejected["off topic"], 1)
        self.assertEqual(report.rejected["title filter"], 1)
        self.assertEqual(report.rejected["excluded company"], 1)
        self.assertEqual(report.rejected["incomplete"], 2)
        self.assertEqual(report.rejected["outside window"], 1)

    def test_same_role_in_several_places_is_listed_once(self):
        def at(job_id, city, country):
            return record(
                job_id,
                "Remote Engineer | REF#1000" + job_id[-1],
                "Acme",
                location={
                    "city": city,
                    "state": None,
                    "country": country,
                    "display": f"{city}, {country}",
                },
            )

        pages = {
            "engineer": [
                [at("e1", "Lima", "Peru"), at("e2", "Quito", "Ecuador"), at("e3", "Lima", "Peru")]
            ],
            "designer": [[]],
        }
        report, store, _ = run(pages)
        self.assertEqual(len(store.jobs), 1)
        self.assertEqual(store.jobs[0].location, "Lima, Peru")
        self.assertEqual(store.jobs[0].more_locations, ["Quito, Ecuador"])
        self.assertEqual(report.rejected["duplicate role"], 2)

    def test_company_caps_and_throttling(self):
        many = [
            record(f"e{i}", f"Remote Engineer {name}", "BulkCo")
            for i, name in enumerate(["Alpha", "Beta", "Gamma", "Delta", "Epsilon"])
        ]
        pages = {"engineer": [many], "designer": [[record("d1", "Remote Designer", "BulkCo")]]}
        report, store, api = run(pages)
        self.assertEqual(report.per_category["engineering"], 2)
        self.assertEqual(report.rejected["company cap"], 4)
        self.assertIn("BulkCo", store.throttled)
        design_query = api.queries[-1]["where"]["all"]
        self.assertIn(
            {"not": {"field": "company.name", "in": ["Blocked Inc", "BulkCo"]}}, design_query
        )

    def test_total_company_cap_counts_roles_already_listed(self):
        topic = make_topic()
        store = Store(root=Path(tempfile.mkdtemp()))
        first = {
            "engineer": [
                [
                    record("a1", "Remote Engineer A", "Acme"),
                    record("a2", "Remote Engineer B", "Acme"),
                ]
            ],
            "designer": [[]],
        }
        collect(topic, FakeApi(first), store, date(2026, 3, 9))
        second = {
            "engineer": [
                [
                    record("b1", "Remote Engineer C", "Acme"),
                    record("b2", "Remote Engineer D", "Acme"),
                ]
            ],
            "designer": [[]],
        }
        report, store, _ = run(second, topic=topic, store=store)
        self.assertEqual(len([j for j in store.jobs if j.company == "Acme"]), 3)
        self.assertEqual(report.rejected["company cap"], 1)

    def test_known_postings_are_not_read_again(self):
        pages = {
            "engineer": [
                [record("e1", "Remote Engineer", "Acme"), record("e2", "Engineer", "Acme")]
            ],
            "designer": [[]],
        }
        _, store, first = run(pages)
        self.assertEqual(first.detail_calls, [["e1", "e2"]])
        report, _, second = run(pages, store=store)
        self.assertEqual(second.detail_calls, [])
        self.assertEqual(report.added, [])
        self.assertEqual(len(store.jobs), 1)

    def test_pages_until_the_target_is_met(self):
        def page(prefix):
            return [
                record(f"{prefix}{i}", f"Remote Engineer {prefix}{i}", f"Co {prefix}{i}")
                for i in range(2)
            ]

        pages = {"engineer": [page("a"), page("b"), page("c")], "designer": [[]]}
        report, _, api = run(pages)
        engineer_queries = [q for q in api.queries if "engineer" in str(q["where"])]
        self.assertEqual([q["after"] for q in engineer_queries], [None, "1"])
        self.assertEqual(report.per_category["engineering"], 4)

    def test_run_budget_stops_reading(self):
        topic = make_topic(budget={"max_details_per_run": 3, "target_per_category": 50})
        rows = [record(f"e{i}", f"Remote Engineer {i}", f"Co {i}") for i in range(8)]
        report, _, api = run({"engineer": [rows], "designer": [rows]}, topic=topic)
        self.assertEqual(report.details_read, 3)
        self.assertEqual(sum(len(c) for c in api.detail_calls), 3)

    def test_location_fixup(self):
        odd = record(
            "e1",
            "Remote Engineer",
            "Acme",
            location={
                "city": "Fully",
                "state": "Valais",
                "country": "Switzerland",
                "display": "Fully, Valais, Switzerland",
            },
        )
        _, store, _ = run({"engineer": [[odd]], "designer": [[]]})
        self.assertEqual(store.jobs[0].location, "")
        self.assertEqual(store.jobs[0].country, "")

    def test_lookback_override_reaches_the_query(self):
        _, store, api = run({"engineer": [[]], "designer": [[]]}, lookback_days=7)
        self.assertIn({"field": "posted_date", "gte": "now-7d"}, api.queries[0]["where"]["all"])
        self.assertEqual(store.market_days, 7)


if __name__ == "__main__":
    unittest.main()
