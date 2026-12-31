import unittest

from jobboard.model import (
    Job,
    clean_text,
    dedupe_key,
    format_salary,
    job_key,
    location_of,
    safe_url,
)


class TextTest(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(clean_text("  Senior \n\t Engineer\x00 "), "Senior Engineer")
        self.assertEqual(clean_text(None), "")
        self.assertEqual(len(clean_text("x" * 500, 50)), 50)

    def test_job_key_is_stable_and_hides_the_id(self):
        self.assertEqual(job_key("abc"), job_key("abc"))
        self.assertNotEqual(job_key("abc"), job_key("abd"))
        self.assertNotIn("abc", job_key("abc"))
        self.assertEqual(len(job_key("abc")), 16)

    def test_dedupe_key_ignores_reference_numbers_and_punctuation(self):
        first = dedupe_key("Acme, Inc.", "SEO Developer - Remote Work | REF#312526")
        second = dedupe_key("ACME Inc", "SEO Developer – Remote Work | REF#312529")
        self.assertEqual(first, second)
        self.assertNotEqual(first, dedupe_key("Acme Inc", "SEO Manager - Remote Work"))


class UrlTest(unittest.TestCase):
    def test_accepts_http_and_https(self):
        self.assertEqual(safe_url("https://a.example/jobs/1?x=1"), "https://a.example/jobs/1?x=1")
        self.assertTrue(safe_url(" http://a.example/x ").startswith("http://a.example"))

    def test_rejects_other_schemes_and_garbage(self):
        for bad in (
            "javascript:alert(1)",
            "data:text/html,x",
            "ftp://a.example",
            "",
            None,
            3,
            "https://",
            "//a.example/x",
        ):
            self.assertEqual(safe_url(bad), "", bad)

    def test_escapes_characters_that_would_break_a_markdown_link(self):
        url = safe_url("https://a.example/a b)(c?q=[x] y#frag")
        self.assertNotIn(" ", url)
        self.assertNotIn(")", url)
        self.assertNotIn("(", url)
        self.assertNotIn("[", url)
        self.assertNotIn("#", url)


class SalaryTest(unittest.TestCase):
    def test_yearly_range(self):
        salary = {"min": 175000, "max": 200000, "currency": "USD", "period": "year"}
        self.assertEqual(format_salary(salary), "$175k-$200k/yr")

    def test_hourly_range_and_single_value(self):
        self.assertEqual(
            format_salary({"min": 65.0, "max": 120.0, "currency": "USD", "period": "hour"}),
            "$65-$120/hr",
        )
        self.assertEqual(
            format_salary({"min": 150, "max": 150, "currency": "GBP", "period": "hour"}),
            "£150/hr",
        )

    def test_unknown_currency_uses_its_code(self):
        salary = {"min": 3000, "max": 4500, "currency": "pln", "period": "month"}
        self.assertEqual(format_salary(salary), "PLN 3,000-PLN 4,500/mo")

    def test_missing_or_implausible_figures(self):
        blank = {"min": None, "max": None, "currency": None, "period": None}
        self.assertEqual(format_salary(blank), "")
        self.assertEqual(format_salary(None), "")
        self.assertEqual(
            format_salary({"min": 100, "max": 120, "currency": "USD", "period": "year"}), ""
        )
        self.assertEqual(
            format_salary({"min": 1, "max": 2, "currency": "USD", "period": "decade"}), ""
        )


class LocationTest(unittest.TestCase):
    def test_display_and_fallback(self):
        full = {"location": {"display": "Austin, Texas, United States", "country": "United States"}}
        self.assertEqual(location_of(full), ("Austin, Texas, United States", "United States"))
        parts = {"location": {"city": "Lyon", "state": None, "country": "France", "display": None}}
        self.assertEqual(location_of(parts), ("Lyon, France", "France"))
        self.assertEqual(location_of({}), ("", ""))


class JobTest(unittest.TestCase):
    def test_round_trip_ignores_unknown_fields(self):
        job = Job(
            key="k",
            title="T",
            company="C",
            location="L",
            category="c",
            posted="2026-03-09",
            added="2026-03-10",
            url="https://a.example",
        )
        data = {**job.to_dict(), "unknown": 1}
        self.assertEqual(Job.from_dict(data), job)


if __name__ == "__main__":
    unittest.main()
