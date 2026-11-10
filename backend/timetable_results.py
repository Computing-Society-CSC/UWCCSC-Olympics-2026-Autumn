"""Resolve timetable bracket placeholders from recorded management results."""

from copy import deepcopy
import re


# Timetable day (zero-based), event type and sport subtype. Multi-day brackets
# point back to the day on which their single management event starts.
TIMETABLE_SOURCES = {
    'Tug of War': (0, 'general', 'tug_of_war'),
    'Dodgeball Round 1': (0, 'general', 'dodgeball'),
    'Dodgeball Round 2': (0, 'general', 'dodgeball'),
    'Ultimate Frisbee': (1, 'general', 'frisbee'),
    'Badminton': (1, 'general', 'badminton'),
    'Darts': (1, 'archery_darts', 'darts'),
    'Football': (2, 'football', None),
    'Female Tennis': (2, 'general', 'tennis'),
    'Male Tennis': (3, 'general', 'tennis'),
    'Table Tennis': (2, 'general', 'table_tennis'),
    'Basketball': (3, 'general', 'basketball'),
    'Archery': (3, 'archery_darts', 'archery'),
    'Volleyball': (4, 'general', 'volleyball'),
    'Arm Wrestling': (4, 'general', 'armwrestling'),
    'Speed Chess': (4, 'chess', None),
}


def _gender(event):
    """Use the event's gender; older mixed entries may specify it in the name."""
    gender = (event.get('gender') or '').strip().lower()
    if gender in ('female', 'male'):
        return gender
    matches = re.findall(r'\b(female|male)\b', event.get('name') or '', re.IGNORECASE)
    return matches[0].lower() if len(matches) == 1 else 'mixed'


def _source_event(events, source, category, dates):
    day, event_type, subtype = source
    expected_date = dates[day]
    candidates = []
    for event in events:
        start = event.get('start_time')
        if not start or str(start)[:10] != expected_date or event.get('event_type') != event_type:
            continue
        field = 'general_type' if event_type == 'general' else 'archery_darts_type'
        if subtype is not None and event.get(field) != subtype:
            continue
        if _gender(event) != (category.lower() if category else 'mixed'):
            continue
        candidates.append(event)
    # Never guess which event's winners belong to the poster when ambiguous.
    return candidates[0] if len(candidates) == 1 else None


def _match_index(matches):
    """Index the unique management match in each round, ignoring duplicates."""
    indexed = {}
    for match in matches:
        try:
            key = (str(match.get('round')), int(match.get('match_number')))
        except (TypeError, ValueError):
            continue
        if key in indexed:
            indexed[key] = None
        else:
            indexed[key] = match
    return indexed


def _winner(match, house_names):
    if not match or match.get('status') != 'completed':
        return None
    winner = match.get('winner_id')
    if not winner or winner not in (match.get('house1_id'), match.get('house2_id')):
        return None
    return house_names.get(winner)


def _apply_elimination(bracket, matches, house_names, hide_round2_results, require_matching_pairings=False):
    indexed = _match_index(matches)
    winners = {}
    published_first = {
        int(match['label'].split(' · ', 1)[0].rsplit(' ', 1)[1]): match['participants']
        for round_data in bracket['rounds'] if round_data['title'] == 'Round 1'
        for match in round_data['matches']
    }

    def current_first_round(number):
        row = indexed.get(('1', number))
        if require_matching_pairings and row and number in published_first:
            actual = tuple(house_names.get(row.get(f'house{side}_id')) for side in (1, 2))
            if sorted(actual, key=lambda name: name or '') != sorted(published_first[number]):
                return None
        return row

    for number in range(1, 7):
        winner = _winner(current_first_round(number), house_names)
        if winner:
            winners[number] = winner
    if not hide_round2_results:
        for number in range(1, 4):
            row = indexed.get(('2', number))
            first, second = 2 * number - 1, 2 * number
            if not row or first not in winners or second not in winners:
                continue
            actual = {house_names.get(row.get('house1_id')), house_names.get(row.get('house2_id'))}
            if actual != {winners[first], winners[second]}:
                continue  # An earlier result changed without rebuilding this round.
            winner = _winner(row, house_names)
            if winner:
                winners[number + 6] = winner

    for round_data in bracket['rounds']:
        for match in round_data['matches']:
            label = match['label'].split(' · ', 1)[0]
            kind, _, number_text = label.rpartition(' ')
            if not number_text.isdigit():
                continue
            number = int(number_text)
            if number <= 6:
                row = current_first_round(number)
                if row and (row.get('house1_id') or row.get('house2_id')):
                    participants = tuple(
                        house_names.get(row.get(f'house{side}_id'), 'Bye')
                        if not row.get(f'house{side}_id') or row.get(f'house{side}_id') in house_names
                        else None
                        for side in (1, 2)
                    )
                    if all(participants):
                        match['participants'] = participants
            else:
                match['participants'] = tuple(
                    winners.get(int(found.group(1)), participant) if found else participant
                    for participant in match['participants']
                    for found in [re.fullmatch(r'Winner of (?:Game|Pull|Match-up) (\d+)', participant)]
                )


def _apply_precision(bracket, matches, house_names):
    # The finals rows are created only after qualifying has been recorded.
    rows = {}
    for row in matches:
        key = row.get('round')
        if key in ('semi1', 'semi2'):
            if key in rows:
                rows[key] = None
            else:
                rows[key] = row
    replacements = {}
    for number, positions in [(1, ('1st qualifier', '4th qualifier')), (2, ('2nd qualifier', '3rd qualifier'))]:
        row = rows.get(f'semi{number}')
        if not row:
            continue
        for side, position in enumerate(positions, 1):
            name = house_names.get(row.get(f'house{side}_id'))
            if name:
                replacements[position] = name
        winner = _winner(row, house_names)
        if winner:
            replacements[f'Winner of semi-final {number}'] = winner
            loser_id = row.get('house2_id') if row.get('winner_id') == row.get('house1_id') else row.get('house1_id')
            loser = house_names.get(loser_id)
            if loser:
                replacements[f'Loser of semi-final {number}'] = loser
    for round_data in bracket['rounds']:
        for match in round_data['matches']:
            match['participants'] = tuple(replacements.get(p, p) for p in match['participants'])


def _apply_variable_bracket(bracket, matches, house_names):
    """Resolve recorded matches without guessing the points-difference bye."""
    indexed = _match_index(matches)
    winners = {}
    first_round = bracket['rounds'][0]['matches']
    second_round = bracket['rounds'][1]['matches']
    for number, match in enumerate(first_round, 1):
        row = indexed.get(('1', number))
        if not row:
            continue
        participants = tuple(house_names.get(row.get(f'house{side}_id')) for side in (1, 2))
        if not all(participants) or sorted(participants) != sorted(match['participants']):
            continue  # Ignore results from a previous draw or an incomplete match.
        winner = _winner(row, house_names)
        if winner:
            winners[number] = winner

    first_round_winners = set(winners.values())
    for number, match in enumerate(second_round, 1):
        row = indexed.get(('2', number))
        if row:
            actual = tuple(house_names.get(row.get(f'house{side}_id')) for side in (1, 2))
            if all(actual) and len(set(actual)) == 2 and set(actual) <= first_round_winners:
                match['participants'] = actual
                winner = _winner(row, house_names)
                if winner:
                    printed_number = int(match['label'].split(' · ', 1)[0].rsplit(' ', 1)[1])
                    winners[printed_number] = winner
                continue
        match['participants'] = tuple(
            winners.get(int(found.group(1)), participant) if found else participant
            for participant in match['participants']
            for found in [re.fullmatch(r'Winner of (?:Game|Match-up) (\d+)', participant)]
        )

    for round_data in bracket['rounds'][2:]:
        for match in round_data['matches']:
            match['participants'] = tuple(
                winners.get(int(found.group(1)), participant) if found else participant
                for participant in match['participants']
                for found in [re.fullmatch(r'Winner of (?:Game|Match-up) (\d+)', participant)]
            )


def resolve_timetable_brackets(brackets, events, matches_by_type, house_names, dates, final_day_released):
    """Return a request-local bracket copy populated with safe, recorded results."""
    resolved = deepcopy(brackets)
    for event_name, event_brackets in resolved.items():
        source = TIMETABLE_SOURCES.get(event_name)
        if not source:
            continue
        for bracket in event_brackets:
            event = _source_event(events, source, bracket['category'], dates)
            if not event:
                continue
            # A final-day event's results remain hidden until the public release.
            if str(event['start_time'])[:10] == dates[5] and not final_day_released:
                continue
            matches = matches_by_type.get(source[1], {}).get(event['id'], [])
            if source[1] == 'archery_darts':
                _apply_precision(bracket, matches, house_names)
            elif bracket.get('format') in ('14-player-knockout', '10-player-round-robin'):
                _apply_variable_bracket(bracket, matches, house_names)
            else:
                hide_round2 = event_name.startswith('Dodgeball') and not final_day_released
                _apply_elimination(bracket, matches, house_names, hide_round2,
                                   require_matching_pairings=(event_name == 'Basketball'))
    return resolved
