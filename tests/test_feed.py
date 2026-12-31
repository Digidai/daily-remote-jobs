import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from jobboard.feed import feed_url, render_feed
from jobboard.model import Job
from jobboard.render import render_all
from jobboard.store import Store

from .helpers import make_topic
from .test_render import README

ATOM = "{http://www.w3.org/2005/Atom}"
TODAY = date(2026, 3, 10)


def job(key, title, added="2026-03-10", **extra):
    return Job(
        key=key,
        title=title,
        company=extra.pop("company", "Acme"),
        location=extra.pop("location", "Berlin, Germany"),
        category=extra.pop("category", "engineering"),
        posted="2026-03-09",
        added=added,
        url=f"https://a.example/{key}?a=1&b=2",
        **extra,
    )


class FeedTest(unittest.TestCase):
    def setUp(self):
        self.topic = make_topic()

    def parse(self, jobs, **kwargs):
        return ET.fromstring(render_feed(self.topic, jobs, TODAY, **kwargs))

    def test_feed_is_valid_atom_with_one_entry_per_role(self):
        feed = self.parse([job("a1", "Remote Engineer", salary="$100k-$120k/yr")])
        self.assertEqual(feed.findtext(f"{ATOM}title"), "Test Jobs")
        self.assertEqual(feed.findtext(f"{ATOM}updated"), "2026-03-10T00:00:00Z")
        links = {link.get("rel"): link.get("href") for link in feed.findall(f"{ATOM}link")}
        self.assertEqual(links["self"], feed_url(self.topic))
        self.assertEqual(links["alternate"], "https://github.com/example/test-jobs")
        (entry,) = feed.findall(f"{ATOM}entry")
        self.assertEqual(
            entry.findtext(f"{ATOM}title"), "Remote Engineer at Acme (Berlin, Germany)"
        )
        self.assertEqual(entry.find(f"{ATOM}link").get("href"), "https://a.example/a1?a=1&b=2")
        self.assertEqual(entry.find(f"{ATOM}category").get("label"), "Engineering")
        content = entry.findtext(f"{ATOM}content")
        self.assertIn("$100k-$120k/yr", content)
        self.assertIn("utm_medium=feed&amp;utm_campaign=test-jobs", content)
        self.assertIn(">Metix AI</a>", content)

    def test_hostile_text_cannot_break_the_document(self):
        nasty = job("a1", "Dev <script>x</script> & \x07 ]]>", company='A "quoted" <b>Co</b>')
        feed = self.parse([nasty])
        entry = feed.find(f"{ATOM}entry")
        self.assertIn("<script>", entry.findtext(f"{ATOM}title"))
        self.assertNotIn("<script>", entry.findtext(f"{ATOM}content"))
        self.assertNotIn("\x07", entry.findtext(f"{ATOM}title"))

    def test_limit_keeps_the_first_roles(self):
        jobs = [job(f"k{i}", f"Remote Engineer {i}") for i in range(5)]
        feed = self.parse(jobs, limit=2)
        self.assertEqual(len(feed.findall(f"{ATOM}entry")), 2)

    def test_empty_list_still_gives_a_feed(self):
        feed = self.parse([])
        self.assertEqual(feed.findall(f"{ATOM}entry"), [])
        self.assertEqual(feed.findtext(f"{ATOM}updated"), "2026-03-10T00:00:00Z")

    def test_render_all_writes_the_feed_newest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(README, encoding="utf-8")
            store = Store(root=root)
            store.jobs = [
                job("old", "Remote Engineer", added="2026-03-08"),
                job("new", "Remote Developer", added="2026-03-10"),
            ]
            render_all(self.topic, store, TODAY)
            feed = ET.fromstring((root / "feed.xml").read_text(encoding="utf-8"))
            ids = [entry.findtext(f"{ATOM}id") for entry in feed.findall(f"{ATOM}entry")]
            self.assertEqual(
                ids, ["urn:jobboard:example/test-jobs:new", "urn:jobboard:example/test-jobs:old"]
            )
