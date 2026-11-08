"""Regression tests for linking management results to poster brackets."""
import importlib.util
from datetime import datetime
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'backend' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


details = load_module('timetable_details')
results = load_module('timetable_results')
DATES = [f'2026-11-{day:02}' for day in range(9, 15)]
HOUSES = {'B4': 'Hogan', 'C3': 'Bandele', 'A5': 'Ruka', 'B3': 'Baile'}


def event(event_id=1, sport='frisbee', day=10, gender='Mixed', name='Frisbee', event_type='general'):
    return {'id': event_id, 'name': name, 'start_time': datetime(2026, 11, day, 16),
            'event_type': event_type, 'general_type': sport, 'archery_darts_type': None, 'gender': gender}


def row(number, house1, house2, winner=None, round_='1', status='completed'):
    return {'match_number': number, 'round': round_, 'house1_id': house1, 'house2_id': house2,
            'winner_id': winner, 'status': status}


def resolve(events, matches, released=True, source='general'):
    return results.resolve_timetable_brackets(details.TIMETABLE_BRACKETS, events,
                                             {source: matches}, HOUSES, DATES, released)


class TimetableResultTests(unittest.TestCase):
    def test_partial_winner_updates_only_matching_slot_without_mutating_template(self):
        live = resolve([event()], {1: [row(1, 'B4', 'C3', 'B4')]})
        round2 = live['Ultimate Frisbee'][0]['rounds'][1]['matches'][0]
        self.assertEqual(round2['participants'], ('Hogan', 'Winner of Game 2'))
        original = details.TIMETABLE_BRACKETS['Ultimate Frisbee'][0]['rounds'][1]['matches'][0]
        self.assertEqual(original['participants'], ('Winner of Game 1', 'Winner of Game 2'))

    def test_initial_participants_follow_management_if_draw_was_changed(self):
        live = resolve([event()], {1: [row(1, 'A5', 'B3', 'A5')]})
        bracket = live['Ultimate Frisbee'][0]['rounds']
        self.assertEqual(bracket[0]['matches'][0]['participants'], ('Ruka', 'Baile'))
        self.assertEqual(bracket[1]['matches'][0]['participants'][0], 'Ruka')

    def test_missing_pending_and_invalid_winners_stay_placeholders(self):
        for result in (row(1, 'B4', 'C3', None), row(1, 'B4', 'C3', 'B4', status='scheduled'),
                       row(1, 'B4', 'C3', 'A5')):
            live = resolve([event()], {1: [result]})
            self.assertEqual(live['Ultimate Frisbee'][0]['rounds'][1]['matches'][0]['participants'][0], 'Winner of Game 1')

    def test_final_round_updates_only_when_round_two_follows_current_winners(self):
        rows = [row(1, 'B4', 'C3', 'B4'), row(2, 'A5', 'B3', 'A5'), row(1, 'B4', 'A5', 'B4', round_='2')]
        live = resolve([event()], {1: rows})
        self.assertEqual(live['Ultimate Frisbee'][0]['rounds'][2]['matches'][0]['participants'][0], 'Hogan')
        rows[0]['winner_id'] = 'C3'
        corrected = resolve([event()], {1: rows})
        self.assertEqual(corrected['Ultimate Frisbee'][0]['rounds'][2]['matches'][0]['participants'][0], 'Winner of Game 7')

    def test_gender_date_and_ambiguous_events_are_not_mixed(self):
        female = event(1, 'badminton', 10, 'Female', 'Badminton')
        male = event(2, 'badminton', 10, 'Mixed', 'Badminton Male')
        data = {1: [row(1, 'B4', 'C3', 'B4')], 2: [row(1, 'A5', 'B3', 'A5')]}
        live = resolve([female, male, event(3, 'badminton', 11, 'Female')], data)
        self.assertEqual(live['Badminton'][0]['rounds'][1]['matches'][0]['participants'][0], 'Hogan')
        self.assertEqual(live['Badminton'][1]['rounds'][1]['matches'][0]['participants'][0], 'Ruka')
        duplicate = resolve([female, male, event(4, 'badminton', 10, 'Female')], data)
        self.assertEqual(duplicate['Badminton'][0]['rounds'][1]['matches'][0]['participants'][0], 'Winner of Game 1')
        self.assertEqual(duplicate['Badminton'][1]['rounds'][1]['matches'][0]['participants'][0], 'Ruka')

    def test_dodgeball_day_six_results_are_hidden_until_release(self):
        dodgeball = event(1, 'dodgeball', 9)
        rows = [row(1, 'B4', 'C3', 'B4'), row(2, 'A5', 'B3', 'A5'), row(1, 'B4', 'A5', 'B4', round_='2')]
        locked = resolve([dodgeball], {1: rows}, released=False)
        rounds = locked['Dodgeball Round 2'][0]['rounds']
        self.assertEqual(rounds[0]['matches'][0]['participants'][0], 'Hogan')
        self.assertEqual(rounds[1]['matches'][0]['participants'][0], 'Winner of Game 7')
        unlocked = resolve([dodgeball], {1: rows}, released=True)
        self.assertEqual(unlocked['Dodgeball Round 2'][0]['rounds'][1]['matches'][0]['participants'][0], 'Hogan')

    def test_football_and_chess_use_their_own_match_tables(self):
        football = event(1, None, 11, event_type='football')
        chess = event(2, None, 13, event_type='chess')
        scores = {'football': {1: [row(1, 'B4', 'C3', 'B4')]},
                  'chess': {2: [row(1, 'A5', 'B3', 'A5')]}}
        live = results.resolve_timetable_brackets(details.TIMETABLE_BRACKETS, [football, chess],
                                                  scores, HOUSES, DATES, True)
        self.assertEqual(live['Football'][0]['rounds'][1]['matches'][0]['participants'][0], 'Hogan')
        self.assertEqual(live['Speed Chess'][0]['rounds'][1]['matches'][0]['participants'][0], 'Ruka')

    def test_archery_qualifiers_and_semifinal_winners_and_losers(self):
        darts = event(1, None, 10, event_type='archery_darts')
        darts['archery_darts_type'] = 'darts'
        rows = [row(1, 'B4', 'C3', 'B4', round_='semi1'), row(2, 'A5', 'B3', 'B3', round_='semi2')]
        live = resolve([darts], {1: rows}, source='archery_darts')
        rounds = live['Darts'][0]['rounds']
        self.assertEqual(rounds[1]['matches'][0]['participants'], ('Hogan', 'Bandele'))
        self.assertEqual(rounds[2]['matches'][0]['participants'], ('Hogan', 'Baile'))
        self.assertEqual(rounds[2]['matches'][1]['participants'], ('Bandele', 'Ruka'))


if __name__ == '__main__':
    unittest.main()
