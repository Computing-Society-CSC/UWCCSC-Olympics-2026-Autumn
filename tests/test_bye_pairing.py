"""Regression tests for the 10/14-player Round 2 bye pairing.

Confirmed 2026-11-12: the bye entrant moves to the last slot and the last
qualifier fills the vacated slot; the other pairs keep their bracket order.
The old behaviour (remove the bye, then pair the rest) shifted every qualifier
after the bye up one position.
"""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'backend' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


formats = load_module('formats')


class PairRoundWithByeTests(unittest.TestCase):
    def test_14_player_bye_in_the_middle_swaps_only_the_last_qualifier(self):
        winners = ['A', 'B', 'C', 'D', 'E', 'F', 'G']
        pairs, bye = formats.pair_round_with_bye(winners, 3)
        self.assertEqual(bye, 'D')
        self.assertEqual(pairs, [('A', 'B'), ('C', 'G'), ('E', 'F')])

    def test_14_player_bye_at_the_front_swaps_with_the_last_qualifier(self):
        winners = ['A', 'B', 'C', 'D', 'E', 'F', 'G']
        pairs, bye = formats.pair_round_with_bye(winners, 0)
        self.assertEqual(bye, 'A')
        self.assertEqual(pairs, [('G', 'B'), ('C', 'D'), ('E', 'F')])

    def test_14_player_bye_already_last_needs_no_move(self):
        winners = ['A', 'B', 'C', 'D', 'E', 'F', 'G']
        pairs, bye = formats.pair_round_with_bye(winners, 6)
        self.assertEqual(bye, 'G')
        self.assertEqual(pairs, [('A', 'B'), ('C', 'D'), ('E', 'F')])

    def test_10_player_bye_in_the_middle_swaps_only_the_last_qualifier(self):
        winners = ['A', 'B', 'C', 'D', 'E']
        pairs, bye = formats.pair_round_with_bye(winners, 0)
        self.assertEqual(bye, 'A')
        self.assertEqual(pairs, [('E', 'B'), ('C', 'D')])

    def test_10_player_bye_already_last_needs_no_move(self):
        winners = ['A', 'B', 'C', 'D', 'E']
        pairs, bye = formats.pair_round_with_bye(winners, 4)
        self.assertEqual(bye, 'E')
        self.assertEqual(pairs, [('A', 'B'), ('C', 'D')])

    def test_12_house_bracket_without_bye_is_unchanged(self):
        winners = ['A', 'B', 'C', 'D', 'E', 'F']
        pairs, bye = formats.pair_round_with_bye(winners, None)
        self.assertIsNone(bye)
        self.assertEqual(pairs, [('A', 'B'), ('C', 'D'), ('E', 'F')])

    def test_without_bye_an_odd_last_entrant_is_left_unpaired(self):
        winners = ['A', 'B', 'C', 'D', 'E', 'F', 'G']
        pairs, bye = formats.pair_round_with_bye(winners, None)
        self.assertIsNone(bye)
        self.assertEqual(pairs, [('A', 'B'), ('C', 'D'), ('E', 'F'), ('G', None)])

    def test_empty_list_is_safe(self):
        self.assertEqual(formats.pair_round_with_bye([], 0), ([], None))

    def test_out_of_range_bye_index_falls_back_to_no_bye(self):
        winners = ['A', 'B', 'C', 'D', 'E']
        pairs, bye = formats.pair_round_with_bye(winners, 99)
        self.assertIsNone(bye)
        self.assertEqual(pairs, [('A', 'B'), ('C', 'D'), ('E', None)])

    def test_input_list_is_not_mutated(self):
        winners = ['A', 'B', 'C', 'D', 'E']
        formats.pair_round_with_bye(winners, 0)
        self.assertEqual(winners, ['A', 'B', 'C', 'D', 'E'])


class RealDrawExampleTests(unittest.TestCase):
    """Table Tennis (Female), event 350, as generated before the fix."""

    WINNERS = ['Bayt', 'Hogan', 'Bari', 'Domus', 'Heimat', 'Ohana', 'Efie2']

    def test_domus_bye_no_longer_shifts_heimat_ohana_efie(self):
        pairs, bye = formats.pair_round_with_bye(self.WINNERS, 3)
        self.assertEqual(bye, 'Domus')
        self.assertEqual(
            pairs,
            [('Bayt', 'Hogan'), ('Bari', 'Efie2'), ('Heimat', 'Ohana')],
        )


if __name__ == '__main__':
    unittest.main()
