"""The Portions form inventory table converts to the same entries as the text format."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from western_fixture import catalog_fixture
from meal_agent.quantified import parse_inventory_lines
from meal_agent.western_ui import inventory_entries, inventory_options, inventory_rows


class InventoryTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=catalog_fixture()

    def test_rows_round_trip_to_text_format_entries(self):
        text='chicken breast 500 g\nbroccoli 0.5 kg'
        entries=parse_inventory_lines(text,self.catalog)
        rows=inventory_rows(entries,self.catalog)
        self.assertEqual(rows[1],{'Ingredient':'broccoli','Amount':0.5,'Unit':'kg'})
        self.assertEqual(inventory_entries(rows,self.catalog),entries)

    def test_blank_rows_are_ignored_and_nan_counts_as_blank(self):
        rows=[{'Ingredient':None,'Amount':float('nan'),'Unit':None},{'Ingredient':'chicken breast','Amount':250.0,'Unit':'g'}]
        self.assertEqual(inventory_entries(rows,self.catalog),[{'ingredient':inventory_options(self.catalog)['chicken breast'],'quantity':'250','unit':'g'}])

    def test_incomplete_rows_name_the_row(self):
        with self.assertRaisesRegex(ValueError,'row 1.*amount'):
            inventory_entries([{'Ingredient':'chicken breast','Amount':None,'Unit':'g'}],self.catalog)
        with self.assertRaisesRegex(ValueError,'row 2.*ingredient'):
            inventory_entries([{'Ingredient':'chicken breast','Amount':1,'Unit':'g'},{'Ingredient':None,'Amount':5,'Unit':'g'}],self.catalog)
        with self.assertRaisesRegex(ValueError,'above zero'):
            inventory_entries([{'Ingredient':'chicken breast','Amount':0,'Unit':'g'}],self.catalog)

    def test_every_food_has_one_unique_option(self):
        options=inventory_options(self.catalog)
        self.assertEqual(sorted(options.values()),sorted(self.catalog['foods']))


if __name__=='__main__': unittest.main()
