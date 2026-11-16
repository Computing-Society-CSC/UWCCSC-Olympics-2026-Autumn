"""Unit tests for the 2026-11-16 track & field / swimming draw plans."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_formats():
    spec = importlib.util.spec_from_file_location('formats', ROOT / 'backend' / 'formats.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


formats = load_formats()


def lane(heat, seconds, house='A3', lane_id=None):
    return {
        '_id': lane_id if lane_id is not None else f'{heat}-{seconds}',
        'heat_number': heat,
        'lane_number': 1,
        'house_id': house,
        'entrant_id': None,
        'time_total': seconds,
    }


class TimedDrawTests(unittest.TestCase):
    def test_track_and_swimming_draw_sizes(self):
        self.assertEqual(
            formats.timed_draw_size({'event_type': 'track_field', 'gender': 'Male'}), 10
        )
        self.assertEqual(
            formats.timed_draw_size({'event_type': 'track_field', 'gender': 'Female'}), 14
        )
        self.assertEqual(
            formats.timed_draw_size({'event_type': 'track_field', 'gender': 'Mixed'}), None
        )
        self.assertEqual(
            formats.timed_draw_size({
                'event_type': 'swimming', 'gender': 'Male', 'swimming_type': 'individual'
            }), 10
        )
        self.assertEqual(
            formats.timed_draw_size({
                'event_type': 'swimming', 'gender': 'Female', 'swimming_type': 'individual'
            }), 14
        )
        self.assertEqual(
            formats.timed_draw_size({
                'event_type': 'swimming', 'gender': 'Male', 'swimming_type': 'relay'
            }), None
        )

    def test_heat_layouts(self):
        self.assertEqual(formats.heat_lane_counts(10), (5, 5))
        self.assertEqual(formats.heat_lane_counts(14), (5, 5, 5))
        self.assertEqual(formats.heat_lane_counts(12), (4, 4, 4))
        self.assertEqual(formats.heat_lane_counts(10, single_race=True), (10,))
        self.assertEqual(len(formats.heat_slots(14)), 15)
        self.assertEqual(formats.heat_slots(10)[:2], [(1, 1), (1, 2)])
        self.assertEqual(formats.heat_slots(14)[-1], (3, 5))

    def test_track_takes_heat_winners_then_fastest(self):
        heats = [
            lane(1, 10.0, 'A3', 1), lane(1, 10.4, 'A4', 2),
            lane(2, 10.1, 'A5', 3), lane(2, 10.2, 'A6', 4),
            lane(2, 10.3, 'B4', 5), lane(2, 10.5, 'B5', 6),
            lane(2, 10.6, 'P3', 7), lane(2, 10.7, 'C3', 8),
        ]
        winners, fastest, qualifiers = formats.track_qualifiers(heats)
        self.assertEqual([row['_id'] for row in winners], [1, 3])
        # 2 heat winners, then the next four fastest overall.
        self.assertEqual([row['_id'] for row in fastest], [4, 5, 2, 6])
        self.assertEqual(len(qualifiers), 6)

    def test_swimming_takes_fastest_six_overall(self):
        heats = [lane(1, 10.0 + index / 10, lane_id=index) for index in range(1, 9)]
        qualifiers = formats.fastest_qualifiers(heats)
        self.assertEqual([row['_id'] for row in qualifiers], [1, 2, 3, 4, 5, 6])

    def test_final_lanes_are_seeded_by_place(self):
        qualifiers = [lane(1, 10.0 + index / 10, lane_id=index) for index in range(1, 7)]
        seeded = formats.seed_final_lanes(qualifiers)
        self.assertEqual([lane_no for lane_no, _ in seeded], [3, 4, 2, 5, 1, 6])
        self.assertEqual(seeded[0][1]['_id'], 1)
        self.assertEqual(seeded[-1][1]['_id'], 6)


if __name__ == '__main__':
    unittest.main()
