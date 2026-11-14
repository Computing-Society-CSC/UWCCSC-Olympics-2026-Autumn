"""Regression tests for the all-girls house placement multiplier.

2026-11-14: the 1.5x multiplier was removed for Team events. House events and
individual men's events keep it, so those branches are pinned here as well.
"""
import importlib.util
import sys
from pathlib import Path
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Load helpers.py without importing the ``backend`` package: that package
# creates the Flask app and touches the database at import time.
_PACKAGE = 'scoring_test_backend'
_package = types.ModuleType(_PACKAGE)
_package.__path__ = [str(ROOT / 'backend')]
sys.modules[_PACKAGE] = _package

_core = types.ModuleType(f'{_PACKAGE}.core')
_core.ALL_GIRLS_HOUSE_IDS = ('B3', 'C5')
sys.modules[_core.__name__] = _core

_spec = importlib.util.spec_from_file_location(
    f'{_PACKAGE}.helpers', ROOT / 'backend' / 'helpers.py'
)
helpers = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = helpers
_spec.loader.exec_module(helpers)


class TeamBonusRemovedTests(unittest.TestCase):
    def test_team_first_place_scores_face_value(self):
        self.assertEqual(helpers.calculate_points('Team', '1st', 'B3'), 50)
        self.assertEqual(helpers.calculate_points('Team', '1st', 'C5'), 50)

    def test_team_second_place_scores_face_value(self):
        self.assertEqual(helpers.calculate_points('Team', '2nd', 'B3'), 45)

    def test_team_third_place_scores_face_value(self):
        self.assertEqual(helpers.calculate_points('Team', '3rd', 'C5'), 40)

    def test_team_bonus_is_gone_for_other_girls_house(self):
        self.assertEqual(helpers.calculate_points('Team', '2nd', 'C5'), 45)

    def test_team_non_girls_house_is_unchanged(self):
        self.assertEqual(helpers.calculate_points('Team', '1st', 'A3'), 50)

    def test_event_points_uses_the_event_category(self):
        event = {'category': 'Team', 'gender': 'Mixed', 'name': 'Basketball'}
        self.assertEqual(helpers.calculate_event_points(event, '1st', 'B3'), 50)


class RetainedBonusTests(unittest.TestCase):
    def test_house_events_keep_the_bonus(self):
        self.assertEqual(helpers.calculate_points('House', '1st', 'B3'), 112.5)
        self.assertEqual(helpers.calculate_points('House', '2nd', 'C5'), 97.5)

    def test_individual_mens_events_keep_the_bonus(self):
        self.assertEqual(
            helpers.calculate_points('Individual', '1st', 'B3', gender='Male'),
            37.5,
        )

    def test_individual_womens_events_do_not_get_the_bonus(self):
        self.assertEqual(
            helpers.calculate_points('Individual', '1st', 'B3', gender='Female'),
            25,
        )

    def test_legacy_event_name_fallback_still_works(self):
        self.assertEqual(
            helpers.calculate_points('Individual', '1st', 'B3', event_name='100m Male'),
            37.5,
        )

    def test_unrecognised_category_falls_back_to_individual_points(self):
        self.assertEqual(helpers.calculate_points('Unknown', '1st', 'A3'), 25)


if __name__ == '__main__':
    unittest.main()
