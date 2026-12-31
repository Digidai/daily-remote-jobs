import unittest
from pathlib import Path

from jobboard.collect import build_where
from jobboard.config import ConfigError, check_node, load_topic, parse_topic

from .helpers import RAW_TOPIC, make_topic

ROOT = Path(__file__).resolve().parent.parent


class RepositoryTopicTest(unittest.TestCase):
    def test_shipped_topic_is_valid(self):
        topic = load_topic(ROOT / "config" / "topic.toml")
        self.assertTrue(topic.categories)
        slugs = [c.slug for c in topic.categories]
        self.assertEqual(len(slugs), len(set(slugs)))

    def test_every_shipped_search_fits_the_api_limits(self):
        topic = load_topic(ROOT / "config" / "topic.toml")
        companies = [f"Company {i}" for i in range(40)]
        for category in topic.categories:
            where = build_where(topic, category, companies, topic.lookback_days)
            self.assertLessEqual(check_node(where, category.slug), 64)


class ParseTopicTest(unittest.TestCase):
    def test_defaults_and_categories(self):
        topic = make_topic()
        self.assertEqual(topic.name, "Test Jobs")
        self.assertEqual([c.slug for c in topic.categories], ["engineering", "design"])
        self.assertEqual(topic.budget.page_size, 10)
        self.assertIsNotNone(topic.category("design"))
        self.assertIsNone(topic.category("missing"))

    def test_missing_topic_table(self):
        with self.assertRaises(ConfigError):
            parse_topic({"category": RAW_TOPIC["category"]})

    def test_duplicate_slug(self):
        categories = [RAW_TOPIC["category"][0], RAW_TOPIC["category"][0]]
        with self.assertRaisesRegex(ConfigError, "duplicate"):
            make_topic(category=categories)

    def test_bad_slug(self):
        with self.assertRaisesRegex(ConfigError, "slug"):
            make_topic(category=[{"name": "X", "slug": "Not A Slug", "title_any": ["x"]}])

    def test_bad_regular_expression(self):
        with self.assertRaisesRegex(ConfigError, "regular expression"):
            make_topic(quality={"title_require": "("})

    def test_budget_must_be_positive(self):
        with self.assertRaisesRegex(ConfigError, "positive integer"):
            make_topic(budget={"page_size": 0})

    def test_two_operators_in_one_condition(self):
        with self.assertRaisesRegex(ConfigError, "exactly one operator"):
            make_topic(base=[{"field": "salary.annual_min", "gte": 1, "lte": 2}])

    def test_category_needs_something_to_search_on(self):
        with self.assertRaisesRegex(ConfigError, "needs a"):
            make_topic(base=[], category=[{"name": "Any", "slug": "any"}])

    def test_nesting_depth_is_limited(self):
        node = {"field": "title", "match": "x"}
        for _ in range(7):
            node = {"all": [node]}
        with self.assertRaisesRegex(ConfigError, "nests deeper"):
            check_node(node, "node")

    def test_missing_file(self):
        with self.assertRaisesRegex(ConfigError, "does not exist"):
            load_topic(ROOT / "config" / "nope.toml")


class BuildWhereTest(unittest.TestCase):
    def test_tree_shape(self):
        topic = make_topic()
        where = build_where(topic, topic.categories[0], ["Acme"], 2)
        self.assertEqual(
            where,
            {
                "all": [
                    {"field": "title", "match": "remote"},
                    {
                        "any": [
                            {"field": "title", "match": "engineer"},
                            {"field": "title", "match": "developer"},
                        ]
                    },
                    {"field": "posted_date", "gte": "now-2d"},
                    {"not": {"field": "company.name", "in": ["Acme"]}},
                ]
            },
        )

    def test_single_title_and_no_exclusions(self):
        topic = make_topic()
        where = build_where(topic, topic.categories[1], [], 5)
        self.assertEqual(
            where["all"],
            [
                {"field": "title", "match": "remote"},
                {"field": "title", "match": "designer"},
                {"field": "posted_date", "gte": "now-5d"},
            ],
        )

    def test_too_many_conditions(self):
        topic = make_topic(
            category=[{"name": "Big", "slug": "big", "title_any": [f"word{i}" for i in range(70)]}]
        )
        with self.assertRaisesRegex(ValueError, "conditions"):
            build_where(topic, topic.categories[0], [], 2)


if __name__ == "__main__":
    unittest.main()
