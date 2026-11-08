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
HOUSES = {'B4': 'Hogan', 'C3': 'Bandele', 'A5': 'Ruka', 'B3': 'Baile',
          'C6': 'Ohana', 'A4': 'Ikhaya', 'A6': 'Meraki', 'B5': 'Heimat', 'A3': 'Bari'}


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
        data = {1: [row(1, 'B4', 'C3', 'B4')], 2: [row(1, 'C6', 'A4', 'C6')]}
        live = resolve([female, male, event(3, 'badminton', 11, 'Female')], data)
        self.assertEqual(live['Badminton'][0]['rounds'][1]['matches'][0]['participants'][0], 'Hogan')
        self.assertEqual(live['Badminton'][1]['rounds'][1]['matches'][0]['participants'][0], 'Ohana')
        duplicate = resolve([female, male, event(4, 'badminton', 10, 'Female')], data)
        self.assertEqual(duplicate['Badminton'][0]['rounds'][1]['matches'][0]['participants'][0], 'Winner of Game 1')
        self.assertEqual(duplicate['Badminton'][1]['rounds'][1]['matches'][0]['participants'][0], 'Ohana')

    def test_new_gender_draws_have_printed_match_counts_and_times(self):
        for sport in ('Badminton', 'Table Tennis', 'Arm Wrestling'):
            female, male = details.TIMETABLE_BRACKETS[sport]
            self.assertEqual([len(r['matches']) for r in female['rounds']], [7, 3, 2, 2])
            self.assertEqual([len(r['matches']) for r in male['rounds']], [5, 2, 3])
            self.assertEqual(female['rounds'][-1]['matches'][0]['participants'], ('Loser of ' + ('Match-up' if sport == 'Arm Wrestling' else 'Game') + ' 11', 'Loser of ' + ('Match-up' if sport == 'Arm Wrestling' else 'Game') + ' 12'))
            self.assertIn('bye', male['rounds'][-1]['matches'][1]['participants'][1])
        self.assertEqual(details.TIMETABLE_BRACKETS['Badminton'][1]['rounds'][1]['matches'][0]['time'], '5:00 PM')
        self.assertEqual(details.TIMETABLE_BRACKETS['Table Tennis'][0]['rounds'][3]['matches'][1]['time'], '3:40 PM')

    def test_tennis_days_and_updated_basketball_pairings(self):
        self.assertEqual(results.TIMETABLE_SOURCES['Female Tennis'][0], 2)
        self.assertEqual(results.TIMETABLE_SOURCES['Male Tennis'][0], 3)
        female = details.TIMETABLE_BRACKETS['Female Tennis'][0]['rounds']
        male = details.TIMETABLE_BRACKETS['Male Tennis'][0]['rounds']
        self.assertEqual(female[0]['matches'][6]['participants'], ('Baile', 'Efie'))
        self.assertEqual(female[3]['matches'][1]['time'], '4:40 PM')
        self.assertEqual(male[0]['matches'][1]['participants'], ('Bandele', 'Ikhaya'))
        self.assertEqual(male[2]['matches'][2]['time'], '8:00 PM')
        basketball = details.TIMETABLE_BRACKETS['Basketball'][0]['rounds'][0]['matches']
        self.assertEqual(basketball[1]['participants'], ('Ruka', 'Baile'))
        self.assertEqual(basketball[2]['participants'], ('Meraki', 'Hogan'))

    def test_stale_draw_results_do_not_replace_updated_pairings(self):
        badminton = event(1, 'badminton', 10, 'Male')
        old = row(1, 'A5', 'B3', 'A5')
        live = resolve([badminton], {1: [old]})['Badminton'][1]['rounds']
        self.assertEqual(live[0]['matches'][0]['participants'], ('Ohana', 'Ikhaya'))
        self.assertEqual(live[1]['matches'][0]['participants'][0], 'Winner of Game 1')
        basketball = event(2, 'basketball', 12)
        stale = row(2, 'A5', 'B4', 'A5')
        draw = resolve([basketball], {2: [stale]})['Basketball'][0]['rounds']
        self.assertEqual(draw[0]['matches'][1]['participants'], ('Ruka', 'Baile'))
        self.assertEqual(draw[1]['matches'][0]['participants'][1], 'Winner of Game 2')

    def test_bye_is_not_guessed_from_incomplete_scores(self):
        badminton = event(1, 'badminton', 10, 'Male')
        first = row(1, 'C6', 'A4', 'C6')
        rounds = resolve([badminton], {1: [first]})['Badminton'][1]['rounds']
        self.assertEqual(rounds[1]['matches'][0]['participants'][0], 'Ohana')
        self.assertEqual(rounds[2]['matches'][1]['participants'][1], 'Round 1 bye qualifier')

    def test_new_round_two_winner_requires_current_first_round_results(self):
        badminton = event(1, 'badminton', 10, 'Male')
        rows = [row(1, 'C6', 'A4', 'C6'), row(2, 'B5', 'A3', 'B5'),
                row(1, 'C6', 'B5', 'C6', round_='2')]
        rounds = resolve([badminton], {1: rows})['Badminton'][1]['rounds']
        self.assertEqual(rounds[2]['matches'][0]['participants'][0], 'Ohana')
        rows[1]['winner_id'] = 'A3'
        updated = resolve([badminton], {1: rows})['Badminton'][1]['rounds']
        self.assertEqual(updated[2]['matches'][0]['participants'][0], 'Winner of Game 6')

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
