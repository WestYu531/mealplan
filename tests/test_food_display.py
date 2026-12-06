import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from meal_agent.food_display import emoji_name, food_emoji, short_food_name  # noqa: E402


class FoodDisplayTests(unittest.TestCase):
    def test_every_food_word_gets_an_emoji_and_descriptors_do_not(self):
        self.assertEqual(emoji_name("Sausage, pork, chorizo, link or ground, raw"),
                         "🌭 Sausage, 🐷 pork, 🌭 chorizo, link or ground, raw")
        self.assertEqual(emoji_name("Rice, white, medium-grain, raw, enriched"), "🍚 Rice, white, medium-grain, raw, enriched")
        self.assertEqual(emoji_name("Beans, great northern, mature seeds, cooked, boiled, without salt"),
                         "🫘 Beans, great northern, mature seeds, cooked, boiled, without salt")
        self.assertEqual(emoji_name("Fish, tuna, light, canned in oil, drained solids"),
                         "🐟 Fish, 🐟 tuna, light, canned in oil, drained solids")

    def test_first_part_falls_back_to_the_food_group(self):
        self.assertEqual(emoji_name("Horseradish, prepared", "vegetable"), "🥬 Horseradish, prepared")
        self.assertEqual(food_emoji("Something unknown"), "🍽️")

    def test_specific_words_win_over_the_general_ones_they_contain(self):
        self.assertEqual(food_emoji("Soup, chicken broth, ready-to-serve"), "🥣")
        self.assertEqual(food_emoji("Sweet potato, raw"), "🍠")
        self.assertEqual(food_emoji("Eggplant, raw"), "🍆")
        self.assertEqual(short_food_name("Spices, saffron"), "saffron")


if __name__ == "__main__":
    unittest.main()
