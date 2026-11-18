from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from meal_agent.retrieval import (build_index, canonical, check_index, load_aliases,
                                 open_index, parse_ingredients, search)


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow as pa
        import pyarrow.parquet as pq
        cls.directory = tempfile.TemporaryDirectory()
        root = Path(cls.directory.name)
        cls.source, cls.index = root / "recipes.parquet", root / "index.sqlite"
        project = Path(__file__).resolve().parents[1]
        cls.aliases = load_aliases(project / "config/ingredient_aliases.json", project / "config/retrieval_aliases.json")
        records = []
        for identifier, ingredients, minutes in [
            ("a", ["chicken breasts", "broccoli", "salt", "salt"], 20.0),
            ("b", ["chicken broth", "broccoli"], 10.0),
            ("c", ["boneless skinless chicken breasts", "broccoli"], None),
            ("d", ["chicken breast", "broccoli", "salt", "olive oil"], 15.0),
            ("e", ["egg substitute", "cooked rice"], 5.0),
        ]:
            records.append(dict(recipe_id=identifier, title=identifier, ingredient_names=ingredients,
                                instructions=["Original source step"], total_minutes=minutes,
                                servings=2, source_url="https://example.com", source_url_status="unverified",
                                quality_flags=["quantity_units_not_available"], precise_calculation_ready=False))
        pq.write_table(pa.Table.from_pylist(records), cls.source)
        cls.stats = build_index(cls.source, cls.index, cls.aliases)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_search(self, text, **kwargs):
        connection = open_index(self.index)
        try:
            return search(connection, parse_ingredients(text, self.aliases), self.aliases, **kwargs)
        finally:
            connection.close()

    def test_rank_matches_then_missing_and_preserve_source(self):
        result = self.run_search("chicken breast, broccoli")["results"]
        self.assertEqual([r["recipe_id"] for r in result], ["c", "a", "d", "b"])
        self.assertEqual(result[1]["missing_ingredients"], ["salt"])
        self.assertEqual(result[1]["instructions"], ["Original source step"])
        self.assertFalse(result[1]["precise_calculation_ready"])

    def test_time_filter_excludes_unknown(self):
        result = self.run_search("chicken breast, broccoli", max_minutes=20)["results"]
        self.assertEqual([r["recipe_id"] for r in result], ["a", "d", "b"])
        self.assertTrue(all(r["total_minutes"] <= 20 for r in result))

    def test_aliases_deduplicate_and_translate(self):
        self.assertEqual(parse_ingredients("鸡胸肉，chicken breasts、 西兰花; broccoli", self.aliases),
                         ["chicken breast", "broccoli"])
        self.assertEqual(self.run_search("鸡胸肉，西兰花"), self.run_search("chicken breast,broccoli"))

    def test_no_substring_broth_or_cooked_equivalence(self):
        self.assertEqual(self.run_search("egg, rice")["results"], [])
        self.assertNotEqual(canonical("chicken broth", self.aliases), canonical("chicken breast", self.aliases))
        self.assertNotEqual(canonical("cooked chicken breast", self.aliases), canonical("chicken breast", self.aliases))
        result = self.run_search("chicken breast")["results"]
        self.assertNotIn("b", [r["recipe_id"] for r in result])

    def test_unrecognized_and_no_results(self):
        result = self.run_search("not-a-food")
        self.assertEqual(result["unrecognized_ingredients"], ["not-a-food"])
        self.assertEqual(result["results"], [])
        self.assertEqual(self.run_search("broccoli, mystery")["results"][0]["unused_query_ingredients"], ["mystery"])

    def test_parameters_are_validated(self):
        for kwargs in ({"limit": 0}, {"limit": 51}, {"max_minutes": float("nan")}, {"max_minutes": -1}):
            with self.assertRaises(ValueError):
                self.run_search("egg", **kwargs)
        with self.assertRaises(ValueError):
            self.run_search(" , ")
        self.assertEqual(self.run_search("broccoli'); DROP TABLE recipes;--")["results"], [])

    def test_stale_aliases_and_source_rejected(self):
        connection = open_index(self.index)
        try:
            check_index(connection, self.source, self.aliases)
            with self.assertRaises(ValueError):
                check_index(connection, self.source, {**self.aliases, "new": "alias"})
        finally:
            connection.close()
        other = Path(self.directory.name) / "other.parquet"
        other.write_bytes(self.source.read_bytes())
        connection = open_index(self.index)
        try:
            with self.assertRaises(ValueError):
                check_index(connection, other, self.aliases)
        finally:
            connection.close()

    def test_overwrite_requires_explicit_flag(self):
        before = self.index.read_bytes()
        with self.assertRaises(FileExistsError):
            build_index(self.source, self.index, self.aliases)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(self.stats["recipe_count"], 5)

    def test_failed_rebuild_preserves_old_index(self):
        broken = Path(self.directory.name) / "broken.parquet"
        broken.write_bytes(b"not parquet")
        before = self.index.read_bytes()
        with self.assertRaises(Exception):
            build_index(broken, self.index, self.aliases, overwrite=True)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(list(self.index.parent.glob("recipe-index-*")), [])


if __name__ == "__main__":
    unittest.main()
