from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src')]

from meal_agent.grounded_answers import source_passage_url
from meal_agent.provenance import component_sources
from meal_agent.source_links import browsable_url


class SourceLinkTests(unittest.TestCase):
    def test_cookbooks_www_is_rewritten_to_reachable_host(self):
        self.assertEqual(browsable_url('https://www.cookbooks.com/Recipe-Details.aspx?id=293819'),
                         'https://cookbooks.com/Recipe-Details.aspx?id=293819')
        self.assertEqual(browsable_url('http://www.cookbooks.com/Recipe-Details.aspx?id=1#x'),
                         'https://cookbooks.com/Recipe-Details.aspx?id=1#x')

    def test_other_hosts_and_bad_values_are_untouched(self):
        for url in ['https://www.food.com/recipe/x-1', 'https://cookbooks.com/a', 'https://www.cookbooks.com.evil.test/a',
                    'https://www.cookbooks.com:8443/a', '', None]:
            self.assertEqual(browsable_url(url), url)

    def test_passage_fragment_uses_reachable_host(self):
        url = source_passage_url({'source_url': 'https://www.cookbooks.com/Recipe-Details.aspx?id=293819', 'text': '2 c. tuna fish'})
        self.assertEqual(url, 'https://cookbooks.com/Recipe-Details.aspx?id=293819#:~:text=2%20c.%20tuna%20fish')

    def test_recipenlg_provenance_link_uses_reachable_host(self):
        ref = dict(publisher='RecipeNLG', title='Tuna Salad', url='https://www.cookbooks.com/Recipe-Details.aspx?id=293819',
                   corpus_record=1, license_url='https://recipenlg.cs.put.poznan.pl/', source_text_sha256='0' * 64)
        lines = component_sources(dict(reference=ref, adaptation_notes=[]))
        self.assertIn('(https://cookbooks.com/Recipe-Details.aspx?id=293819)', lines[0])
        self.assertEqual(ref['url'], 'https://www.cookbooks.com/Recipe-Details.aspx?id=293819')


if __name__ == '__main__':
    unittest.main()
