"""Individual start times from the Olympic 2026 Match Ups 3 schedule.

Only times given in the schedule are included; an event's overview time is
kept separately in routes_public.py.
"""


def games(times, *, start=1, locations=None):
    """Build labelled game rows, optionally including a field, court or table."""
    return [
        (f"Game {number}" + (f" · {locations[index]}" if locations else ''), time)
        for index, (number, time) in enumerate(zip(range(start, start + len(times)), times))
    ]


def rounds(first, second, final, *, first_locations=None, second_locations=None, final_locations=None):
    return [
        ('Round 1', games(first, locations=first_locations)),
        ('Round 2', games(second, start=7, locations=second_locations)),
        ('Final round', games(final, start=10, locations=final_locations)),
    ]


TIMETABLE_DETAILS = {
    'Tug of War': {
        'groups': [('Round 1', [('Pull 1', '3:30 PM')])],
        'note': 'The match-up schedule does not specify start times for the remaining pulls.',
    },
    'Dodgeball Round 1': {
        'groups': [('Round 1', games(['7:00 PM', '7:15 PM', '7:30 PM', '7:45 PM', '8:00 PM', '8:15 PM']))],
    },
    'Ultimate Frisbee': {
        'groups': rounds(
            ['4:30 PM', '4:30 PM', '4:45 PM', '4:45 PM', '5:00 PM', '5:00 PM'],
            ['7:00 PM', '7:00 PM', '7:15 PM'], ['7:30 PM', '8:00 PM', '8:30 PM'],
            first_locations=['Field 1', 'Field 2', 'Field 1', 'Field 2', 'Field 1', 'Field 2'],
            second_locations=['Field 1', 'Field 2', 'Field 1'],
        ),
    },
    'Badminton': {
        'groups': [
            ('Female · Round 1', games(['4:30 PM', '4:30 PM', '4:45 PM', '4:45 PM', '5:00 PM', '5:00 PM'], locations=['Court 3', 'Court 4', 'Court 3', 'Court 4', 'Court 3', 'Court 4'])),
            ('Female · Round 2', games(['7:00 PM', '7:00 PM', '7:20 PM'], start=7, locations=['Court 3', 'Court 4', 'Court 3'])),
            ('Female · Final round', games(['7:40 PM', '8:00 PM', '8:20 PM'], start=10, locations=['Court 3'] * 3)),
            ('Male · Round 1', games(['4:30 PM', '4:30 PM', '4:45 PM', '4:45 PM', '5:00 PM', '5:00 PM'], locations=['Court 1', 'Court 2', 'Court 1', 'Court 2', 'Court 1', 'Court 2'])),
            ('Male · Round 2', games(['7:00 PM', '7:00 PM', '7:20 PM'], start=7, locations=['Court 1', 'Court 2', 'Court 1'])),
            ('Male · Final round', games(['7:40 PM', '8:00 PM', '8:20 PM'], start=10, locations=['Court 2'] * 3)),
        ],
    },
    'Darts': {
        'groups': [('Competition', [('Qualifying', '4:30–5:30 PM'), ('Semi-finals', '7:00 PM'), ('Finals', '7:30 PM')])],
    },
    'Football': {
        'groups': rounds(
            ['2:30 PM', '2:45 PM', '3:00 PM', '3:15 PM', '3:30 PM', '4:00 PM'],
            ['4:15 PM', '4:30 PM', '4:45 PM'], ['5:00 PM', '7:00 PM', '7:30 PM'],
        ),
    },
    'Tennis Rounds 1 and 2': {
        'groups': [
            ('Female · Round 1', games(['2:30 PM', '2:40 PM', '2:50 PM', '3:00 PM', '3:10 PM', '3:20 PM'])),
            ('Female · Round 2', games(['3:30 PM', '3:40 PM', '3:50 PM'], start=7)),
            ('Male · Round 1', games(['4:00 PM', '4:10 PM', '4:20 PM', '4:30 PM', '4:40 PM', '4:50 PM'])),
            ('Male · Round 2', games(['5:00 PM', '5:10 PM', '5:20 PM'], start=7)),
        ],
        'note': 'The match-up schedule does not state dates for male tennis or the second rounds; these are shown with the female first round.',
    },
    'Tennis Finals': {
        'groups': [
            ('Female · Final round', games(['4:30 PM', '5:00 PM', '7:00 PM'], start=10)),
            ('Male · Final round', games(['7:30 PM', '8:00 PM', '8:30 PM'], start=10)),
        ],
        'note': 'The match-up schedule does not state dates for male tennis; its final round is shown with the female final round.',
    },
    'Table Tennis': {
        'groups': [
            ('Female · Round 1', games(['2:30 PM', '2:30 PM', '2:40 PM', '2:40 PM', '2:50 PM', '2:50 PM'], locations=['Table 1', 'Table 2', 'Table 1', 'Table 2', 'Table 1', 'Table 2'])),
            ('Female · Round 2', games(['3:00 PM', '3:00 PM', '3:10 PM'], start=7, locations=['Table 1', 'Table 2', 'Table 1'])),
            ('Female · Final round', games(['3:20 PM', '3:30 PM', '3:40 PM'], start=10, locations=['Table 2'] * 3)),
            ('Male · Round 1', games(['2:30 PM', '2:30 PM', '2:40 PM', '2:40 PM', '2:50 PM', '2:50 PM'], locations=['Table 3', 'Table 4', 'Table 3', 'Table 4', 'Table 3', 'Table 4'])),
            ('Male · Round 2', games(['3:00 PM', '3:00 PM', '3:10 PM'], start=7, locations=['Table 3', 'Table 4', 'Table 3'])),
            ('Male · Final round', games(['3:20 PM', '3:30 PM', '3:40 PM'], start=10, locations=['Table 3'] * 3)),
        ],
    },
    'Basketball': {
        'groups': rounds(
            ['4:30 PM', '4:40 PM', '4:50 PM', '5:00 PM', '5:10 PM', '5:20 PM'],
            ['7:00 PM', '7:10 PM', '7:20 PM'], ['7:30 PM', '7:40 PM', '7:50 PM'],
        ),
    },
    'Archery': {
        'groups': [('Competition', [('Qualifying', '4:30–5:30 PM'), ('Semi-finals', '7:00 PM'), ('Finals', '7:30 PM')])],
    },
    'Volleyball': {
        'groups': rounds(
            ['4:00 PM', '4:15 PM', '4:30 PM', '4:45 PM', '5:00 PM', '5:15 PM'],
            ['7:00 PM', '7:15 PM', '7:30 PM'], ['7:45 PM', '8:00 PM', '8:15 PM'],
        ),
    },
    'Arm Wrestling': {
        'groups': [('Round 1', [('Match-up 1', '5:30 PM')])],
        'note': 'The match-up schedule does not specify start times for the remaining match-ups.',
    },
    'Speed Chess': {
        'groups': rounds(
            ['7:00 PM', '7:00 PM', '7:10 PM', '7:10 PM', '7:20 PM', '7:20 PM'],
            ['7:30 PM', '7:30 PM', '7:40 PM'], ['7:50 PM', '8:00 PM', '8:10 PM'],
            first_locations=['Table 1', 'Table 2', 'Table 1', 'Table 2', 'Table 1', 'Table 2'],
            second_locations=['Table 1', 'Table 2', 'Table 1'], final_locations=['Table 1', 'Table 2', 'Table 1'],
        ),
    },
    'Track and Field': {
        'groups': [
            ('Preliminaries', [
                ('Female 60 m', '8:30 AM'), ('Male 60 m', '8:45 AM'),
                ('Female 200 m', '9:00 AM'), ('Male 200 m', '9:15 AM'),
                ('Female 400 m', '9:30 AM'), ('Male 400 m', '9:45 AM'),
            ]),
            ('Finals', [
                ('Female 800 m', '10:05 AM'), ('Male 800 m', '10:10 AM'),
                ('Female 60 m', '10:15 AM'), ('Male 60 m', '10:20 AM'),
                ('Female 200 m', '10:25 AM'), ('Male 200 m', '10:30 AM'),
                ('Female 400 m', '10:35 AM'), ('Male 400 m', '10:40 AM'),
            ]),
            ('100 m relay', [
                ('Female preliminaries', '10:45 AM'), ('Male preliminaries', '11:00 AM'),
                ('Female finals', '11:15 AM'), ('Male finals', '11:30 AM'),
            ]),
            ('Mixed event', [('Long jump', '8:30–10:45 AM')]),
        ],
    },
    'Swimming': {
        'groups': [('Events', [
            ('Male 50 m freestyle preliminaries', '2:00 PM'),
            ('Female 50 m freestyle preliminaries', '2:10 PM'),
            ('Male 50 m freestyle finals', '2:20 PM'),
            ('Female 50 m freestyle finals', '2:25 PM'),
            ('Male 50 m breaststroke preliminaries', '2:30 PM'),
            ('Female 50 m breaststroke preliminaries', '2:40 PM'),
            ('Male 50 m breaststroke finals', '2:45 PM'),
            ('Female 50 m breaststroke finals', '2:50 PM'),
            ('Mixed 4 × 50 m freestyle relay preliminaries', '2:55 PM'),
            ('Mixed 4 × 50 m freestyle relay finals', '3:10 PM'),
        ])],
    },
    'Dodgeball Round 2': {
        'groups': [
            ('Round 2', games(['7:00 PM', '7:15 PM', '7:30 PM'], start=7)),
            ('Final round', games(['8:00 PM', '8:15 PM', '8:30 PM'], start=10)),
        ],
    },
}

# The first-round pairings are transcribed from the printed match-up brackets.
# Later slots reference the winner of the preceding numbered match.
FIRST_ROUND_PAIRINGS = {
    ('Tug of War', ''): [('Bari', 'Bayt'), ('Ruka', 'Domus'), ('Baile', 'Meraki'), ('Heimat', 'Ohana'), ('Ikhaya', 'Bandele'), ('Efie', 'Hogan')],
    ('Dodgeball Round 1', ''): [('Efie', 'Baile'), ('Hogan', 'Ohana'), ('Ruka', 'Domus'), ('Ikhaya', 'Bayt'), ('Bari', 'Meraki'), ('Heimat', 'Bandele')],
    ('Ultimate Frisbee', ''): [('Hogan', 'Bandele'), ('Ruka', 'Baile'), ('Efie', 'Bari'), ('Domus', 'Ohana'), ('Ikhaya', 'Heimat'), ('Bayt', 'Meraki')],
    ('Badminton', 'Female'): [('Bandele', 'Hogan'), ('Ikhaya', 'Domus'), ('Efie', 'Bari'), ('Meraki', 'Ohana'), ('Baile', 'Heimat'), ('Bayt', 'Ruka')],
    ('Badminton', 'Male'): [('Ohana', 'Ikhaya'), ('Heimat', 'Bari'), ('Domus', 'Bandele'), ('Hogan', 'Meraki'), ('Baile', 'Ruka'), ('Efie', 'Bayt')],
    ('Football', ''): [('Ruka', 'Bandele'), ('Heimat', 'Domus'), ('Bayt', 'Ikhaya'), ('Efie', 'Ohana'), ('Bari', 'Meraki'), ('Hogan', 'Baile')],
    ('Tennis Rounds 1 and 2', 'Female'): [('Hogan', 'Ruka'), ('Ikhaya', 'Meraki'), ('Domus', 'Bandele'), ('Baile', 'Bari'), ('Bayt', 'Heimat'), ('Ohana', 'Efie')],
    ('Tennis Rounds 1 and 2', 'Male'): [('Domus', 'Bayt'), ('Efie', 'Meraki'), ('Bandele', 'Ikhaya'), ('Heimat', 'Ohana'), ('Bari', 'Hogan'), ('Ruka', 'Baile')],
    ('Table Tennis', 'Female'): [('Bayt', 'Efie'), ('Hogan', 'Meraki'), ('Baile', 'Bari'), ('Domus', 'Bandele'), ('Ruka', 'Heimat'), ('Ohana', 'Ikhaya')],
    ('Table Tennis', 'Male'): [('Bayt', 'Domus'), ('Ruka', 'Meraki'), ('Baile', 'Heimat'), ('Efie', 'Ohana'), ('Bari', 'Hogan'), ('Bandele', 'Ikhaya')],
    ('Basketball', ''): [('Ikhaya', 'Ohana'), ('Ruka', 'Hogan'), ('Meraki', 'Baile'), ('Domus', 'Efie'), ('Bari', 'Heimat'), ('Bayt', 'Bandele')],
    ('Volleyball', ''): [('Efie', 'Heimat'), ('Ruka', 'Bandele'), ('Meraki', 'Hogan'), ('Domus', 'Bayt'), ('Ikhaya', 'Ohana'), ('Baile', 'Bari')],
    ('Arm Wrestling', ''): [('Domus', 'Heimat'), ('Ohana', 'Bandele'), ('Meraki', 'Hogan'), ('Efie', 'Bayt'), ('Ikhaya', 'Bari'), ('Baile', 'Ruka')],
    ('Speed Chess', ''): [('Heimat', 'Domus'), ('Ruka', 'Meraki'), ('Bari', 'Ikhaya'), ('Bayt', 'Ohana'), ('Baile', 'Hogan'), ('Bandele', 'Efie')],
}

# These events specify only the first match time, but show all twelve pairings.
for event_name, match_name in [('Tug of War', 'Pull'), ('Arm Wrestling', 'Match-up')]:
    first_time = TIMETABLE_DETAILS[event_name]['groups'][0][1][0][1]
    TIMETABLE_DETAILS[event_name]['groups'] = [
        ('Round 1', [(f'{match_name} {n}', first_time if n == 1 else 'Time not specified') for n in range(1, 7)]),
        ('Round 2', [(f'{match_name} {n}', 'Time not specified') for n in range(7, 10)]),
        ('Final round', [(f'{match_name} {n}', 'Time not specified') for n in range(10, 13)]),
    ]


def _match_pair(event_name, category, match_number):
    """Return the printed participants or placeholders that identify advancement."""
    match_type = 'Pull' if event_name == 'Tug of War' else 'Match-up' if event_name == 'Arm Wrestling' else 'Game'
    if match_number <= 6:
        return FIRST_ROUND_PAIRINGS[(event_name, category)][match_number - 1]
    if match_number <= 9:
        first = (match_number - 7) * 2 + 1
        return (f'Winner of {match_type} {first}', f'Winner of {match_type} {first + 1}')
    round_robin = [(7, 8), (8, 9), (9, 7)]
    first, second = round_robin[match_number - 10]
    return (f'Winner of {match_type} {first}', f'Winner of {match_type} {second}')


def _build_brackets():
    """Convert timed match groups to rounds while preserving their displayed day."""
    brackets = {}
    for event_name, details in TIMETABLE_DETAILS.items():
        if event_name in {'Track and Field', 'Swimming', 'Darts', 'Archery'}:
            continue
        categories = {}
        for title, rows in details['groups']:
            category, separator, round_name = title.partition(' · ')
            if not separator:
                category, round_name = '', category
            matches = []
            for label, time in rows:
                number = int(label.split(' · ')[0].rsplit(' ', 1)[1])
                matches.append({
                    'label': label,
                    'time': time,
                    'participants': _match_pair(event_name, category, number),
                })
            categories.setdefault(category, []).append({'title': round_name, 'matches': matches})
        brackets[event_name] = [
            {'category': category, 'rounds': event_rounds}
            for category, event_rounds in categories.items()
        ]
    for event_name in ('Darts', 'Archery'):
        brackets[event_name] = [{'category': '', 'rounds': [
            {'title': 'Qualifying', 'matches': [
                {'label': 'Qualification', 'time': '4:30–5:30 PM', 'participants': ('All houses',)},
            ]},
            {'title': 'Semi-finals', 'matches': [
                {'label': 'Semi-final 1', 'time': '7:00 PM', 'participants': ('1st qualifier', '4th qualifier')},
                {'label': 'Semi-final 2', 'time': '7:00 PM', 'participants': ('2nd qualifier', '3rd qualifier')},
            ]},
            {'title': 'Finals', 'matches': [
                {'label': '1st / 2nd place', 'time': '7:30 PM', 'participants': ('Winner of semi-final 1', 'Winner of semi-final 2')},
                {'label': '3rd / 4th place', 'time': '7:30 PM', 'participants': ('Loser of semi-final 1', 'Loser of semi-final 2')},
            ]},
        ]}]
    return brackets


TIMETABLE_BRACKETS = _build_brackets()
