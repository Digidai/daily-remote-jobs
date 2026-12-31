import csv
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from jobboard.model import Job
from jobboard.render import (
    RenderError,
    count,
    escape,
    job_row,
    render_all,
    render_csv,
    replace_block,
    short_date,
)
from jobboard.store import Store

from .helpers import make_topic

TODAY = date(2026, 3, 10)
README = """# Test Jobs

Intro that must survive.

<!-- BEGIN:summary -->
old summary
<!-- END:summary -->

<!-- BEGIN:categories -->
<!-- END:categories -->

<!-- BEGIN:latest -->
<!-- END:latest -->

Footer that must survive.
"""


def job(key, title, category, posted="2026-03-09", added="2026-03-10", **extra):
    return Job(
        key=key,
        title=title,
        company=extra.pop("company", "Acme"),
        location=extra.pop("location", "Berlin, Germany"),
        category=category,
        posted=posted,
        added=added,
        url=f"https://a.example/{key}",
        **extra,
    )


class EscapeTest(unittest.TestCase):
    def test_markdown_and_html_are_neutralised(self):
        text = escape("Dev | <script>x</script> [link](u) *b* _i_ `c` & more")
        self.assertNotIn("<script>", text)
        self.assertIn("\\|", text)
        self.assertIn("\\[link\\]", text)
        self.assertIn("\\*b\\*", text)
        self.assertIn("&amp;", text)

    def test_row_keeps_the_table_shape(self):
        row = job_row(
            job(
                "k",
                "Engineer | Remote",
                "engineering",
                salary="$1k-$2k/yr",
                more_locations=["Lima, Peru"],
            )
        )
        self.assertEqual(row.count(" | "), 4)
        self.assertIn("<sub>$1k-$2k/yr</sub>", row)
        self.assertIn("+1 more", row)

    def test_small_formatters(self):
        self.assertEqual(short_date("2026-03-09"), "Mar 9")
        self.assertEqual(short_date("soon"), "soon")
        self.assertEqual(count(1234), "1,234")
        self.assertEqual(count("100000+"), "100,000+")
        self.assertEqual(count(None), "")


class ReplaceBlockTest(unittest.TestCase):
    def test_replaces_only_the_block(self):
        text = replace_block(README, "summary", "new summary")
        self.assertIn("new summary", text)
        self.assertNotIn("old summary", text)
        self.assertIn("Intro that must survive.", text)
        self.assertIn("Footer that must survive.", text)

    def test_is_idempotent(self):
        once = replace_block(README, "summary", "new")
        self.assertEqual(replace_block(once, "summary", "new"), once)

    def test_backslashes_in_the_body_are_kept(self):
        self.assertIn(r"a \| b \1", replace_block(README, "latest", r"a \| b \1"))

    def test_missing_markers(self):
        with self.assertRaises(RenderError):
            replace_block("# nothing here", "summary", "x")


class RenderAllTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "README.md").write_text(README, encoding="utf-8")
        (self.root / "data").mkdir()
        self.topic = make_topic()
        self.store = Store(root=self.root)
        self.store.jobs = [
            job("e1", "Remote Engineer A", "engineering", posted="2026-03-09"),
            job("e2", "Remote Engineer B", "engineering", posted="2026-03-08"),
            job("e3", "Remote Engineer C", "engineering", posted="2026-03-07", added="2026-03-08"),
            job("d1", "Remote Designer", "design", company="Globex", country="Germany"),
        ]
        self.store.market, self.store.market_days = {"engineering": 2570, "design": "100000+"}, 2

    def test_writes_every_generated_file(self):
        render_all(self.topic, self.store, TODAY, archive_day="2026-03-10")
        readme = (self.root / "README.md").read_text()
        self.assertIn("**4** open roles", readme)
        self.assertIn("**3** added in the latest update", readme)
        self.assertIn("[Engineering](jobs/engineering.md) | 3 | 2 | 2,570 |", readme)
        self.assertIn("100,000+", readme)
        self.assertIn("### Engineering", readme)
        self.assertIn("Remote Engineer A", readme)
        self.assertNotIn("Remote Engineer C", readme)  # only two rows per category
        self.assertIn("[See all 3 roles in Engineering](jobs/engineering.md)", readme)
        self.assertIn("[See all 1 role in Design](jobs/design.md)", readme)
        self.assertIn("Footer that must survive.", readme)

        page = (self.root / "jobs" / "engineering.md").read_text()
        self.assertIn("Remote Engineer C", page)
        self.assertIn("\n\n| Role | Company |", page)

        archive = (self.root / "archive" / "2026" / "2026-03-10.md").read_text()
        self.assertIn("3 roles added on this day", archive)
        self.assertNotIn("Remote Engineer C", archive)

        stats = json.loads((self.root / "data" / "stats.json").read_text())
        self.assertEqual(stats["open_roles"], 4)
        self.assertEqual(stats["companies"], 2)
        self.assertEqual(stats["categories"][0]["market_postings"], 2570)

        rows = list(csv.DictReader(io.StringIO((self.root / "data" / "jobs.csv").read_text())))
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            {row["url"] for row in rows},
            {f"https://a.example/{key}" for key in ("e1", "e2", "e3", "d1")},
        )

    def test_rendering_twice_changes_nothing(self):
        render_all(self.topic, self.store, TODAY)
        first = (self.root / "README.md").read_text()
        render_all(self.topic, self.store, TODAY)
        self.assertEqual((self.root / "README.md").read_text(), first)

    def test_removes_pages_of_deleted_categories(self):
        (self.root / "jobs").mkdir()
        (self.root / "jobs" / "retired.md").write_text("old")
        render_all(self.topic, self.store, TODAY)
        self.assertFalse((self.root / "jobs" / "retired.md").exists())

    def test_empty_list(self):
        self.store.jobs = []
        render_all(self.topic, self.store, TODAY)
        readme = (self.root / "README.md").read_text()
        self.assertIn("No roles are listed yet", readme)
        self.assertIn("**0** open roles", readme)

    def test_csv_neutralises_formulas(self):
        text = render_csv([job("k", "=HYPERLINK(1)", "engineering")])
        self.assertIn("'=HYPERLINK(1)", text)


if __name__ == "__main__":
    unittest.main()
