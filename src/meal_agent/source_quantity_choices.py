"""Explicit, reproducible project choices from quantities present in source text.

This does not invent a missing main-ingredient amount. Parsed interpretations
are kept apart from the original evidence and must not be called author facts.
"""
import re
from fractions import Fraction
from .allrecipes_audit import NUMBER
from .calculability_audit import fraction_text
from .recipe_recovery import fraction

RANGE = re.compile(r'^('+NUMBER+r')\s*(?:[-–]|to\s+)('+NUMBER+r')(?=\s|[a-z.(]|$)\s*(.*)$')
WORDS = {'one':'1', 'two':'2', 'three':'3', 'four':'4', 'five':'5', 'six':'6', 'a':'1', 'an':'1'}


def interpretation(raw, parser):
    original = parser.line(raw)
    text = fraction_text(raw); choices = []; interval = None
    approximate = re.match(r'^(?:about|approximately|approx\.?|roughly)\s+', text)
    if approximate:
        text = text[approximate.end():]; choices.append('source_approximation_retained')
    word = re.match(r'^(one|two|three|four|five|six|a|an)\s+', text)
    if word:
        # "a little" and "a few" are not numerical source amounts.
        rest = text[word.end():]
        if word[1] not in {'a','an'} or re.match(r'(?:cup|tablespoon|teaspoon|can|package|packet|pound|ounce|clove|head|bunch|slice|piece|jar|box|bag|egg)\b', rest):
            text = WORDS[word[1]]+' '+rest; choices.append('source_number_word_normalized')
    m = RANGE.fullmatch(text)
    if m:
        low, high = fraction(m[1]), fraction(m[2])
        if low and high and 0<low<=high:
            interval = dict(minimum_rational=str(low), maximum_rational=str(high), chosen_rational=str((low+high)/2))
            # Prefix parser accepts mixed fractions, not improper slash fractions
            # with an adjacent count. Fraction text remains an exact rational.
            text = str((low+high)/2)+' '+m[3]
            choices.append('source_range_midpoint_project_estimate')
    # Keep quantified optional inputs included, including oil and butter.
    if re.search(r'\boptional\b',text):
        text = re.sub(r'\(\s*optional\s*\)|\boptional\b','',text)
        choices.append('quantified_optional_input_included')
    # Only a preparation note, never "chicken or beef" or "butter or oil".
    if re.search(r'\(\s*or (?:thinner|thicker)\s*\)',text):
        text = re.sub(r'\(\s*or (?:thinner|thicker)\s*\)','',text)
        choices.append('thickness_alternative_note_preserved_in_original')
    text = ' '.join(text.split()).strip(' ,')
    parsed = parser.line(text) if choices else original
    # No guessed amount is emitted for genuinely unquantified inputs.
    recovered = not original['quantity_clue'] and parsed['quantity_clue']
    return dict(schema_version='source-quantity-choice-1', original_raw_line=raw,
                original_parsed_evidence=original,
                interpreted_text=text, interpreted_quantity=parsed,
                project_choices=choices, source_range=interval,
                recovered_quantity_clue=recovered,
                quantity_is_project_estimate=interval is not None,
                source_quantity_is_approximate=bool(approximate),
                source_author_text_replaced=False,
                interpretation_is_not_a_source_fact=bool(choices),
                final_planning_qualified=False)
