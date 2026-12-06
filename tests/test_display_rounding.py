import copy
from decimal import Decimal
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.quantified import display_amounts, display_number, display_row, plan_quantified, render_quantified
from quantified_fixture import catalog_fixture


class DisplayRoundingTests(unittest.TestCase):
    def test_two_decimal_places_half_up(self):
        cases = {"133.3333333": "133.33", "2.675": "2.68", "0.125": "0.13", "0.005": "0.01", "0.004": "0.00",
                 "500": "500.00", "1.5": "1.50", "0": "0.00", "-12.345": "-12.35", "-0.001": "0.00", "1E+3": "1000.00"}
        for raw, shown in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(display_number(raw), shown)
        self.assertEqual(display_number(Decimal("7.777")), "7.78")
        self.assertEqual(display_number(2.675), "2.68")  # float goes through str(), so no binary-float surprise

    def test_non_numeric_values_are_left_as_text(self):
        for value in [None, True, "", "n/a", "Infinity", "NaN"]:
            with self.subTest(value=value):
                self.assertEqual(display_number(value), str(value))

    def test_helpers_only_round_numbers_and_do_not_mutate_input(self):
        row = {"label": "Chicken", "ingredient": "chicken", "required_g": "123.456", "purchase_g": "0", "needed_on_days": [1]}
        self.assertEqual(display_row(row), {"label": "Chicken", "ingredient": "chicken", "required_g": "123.46",
                                            "purchase_g": "0.00", "needed_on_days": [1]})
        self.assertEqual(row["required_g"], "123.456")
        self.assertEqual(display_amounts({"fat_g": "5.333"}), {"fat_g": "5.33"})

    def test_markdown_export_rounds_but_saved_plan_keeps_full_precision(self):
        catalog = catalog_fixture()
        plan = plan_quantified(catalog, {"days": 3, "allow_portion_adjustment": True})
        self.assertEqual(plan["status"], "estimated")
        before = copy.deepcopy(plan)
        text = render_quantified(plan, catalog)
        self.assertEqual(plan, before)
        numbers = re.findall(r"(?<![\w.])\d+\.\d+(?![\w.])", text.split("## 数据来源")[0])
        self.assertTrue(numbers)
        self.assertTrue(all(len(n.split(".")[1]) == 2 for n in numbers), numbers)
        self.assertIn(display_number(plan["meals"][0]["nutrition"]["fat_g"]), text)


if __name__ == "__main__":
    unittest.main()
