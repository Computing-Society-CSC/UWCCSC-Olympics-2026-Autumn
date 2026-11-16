# routes_public.py - public routes, api, and error handlers
from flask import render_template, request, redirect, url_for, jsonify, flash, make_response
from datetime import datetime, timedelta
import os
from sqlalchemy import and_, or_
from . import core
from . import formats
from .time_utils import china_now
from .timetable_details import TIMETABLE_BRACKETS, TIMETABLE_DETAILS
from .timetable_results import resolve_timetable_brackets
from .helpers import (
    is_final_day_released,
    calculate_event_points,
    get_event_dates,
    get_event_start_time,
    event_placements,
    event_placement_map,
)


def _model_to_dict(row):
    if row is None:
        return None
    data = {column.name: getattr(row, column.name) for column in row.__table__.columns}
    data['_id'] = data.get('id')
    extra = data.pop('extra', None)
    if isinstance(extra, dict):
        data.update(extra)
    return data


def _rows_to_dicts(rows):
    return [_model_to_dict(row) for row in rows]


def _parse_event_id(event_id):
    try:
        return int(event_id)
    except (TypeError, ValueError):
        return None


def _day_bounds(day):
    start = datetime.strptime(day, '%Y-%m-%d')
    return start, start + timedelta(days=1)


def _events_on_day(day, include_completed=True):
    start, end = _day_bounds(day)
    starts_today = and_(core.Event.start_time >= start, core.Event.start_time < end)
    dodgeball_final_day = and_(
        core.Event.event_type == 'general',
        core.Event.general_type == 'dodgeball',
        core.Event.start_time < start,
        core.Event.end_time >= start,
        core.Event.end_time < end,
    )
    query = core.Event.query.filter(or_(starts_today, dodgeball_final_day))
    if not include_completed:
        # A completed dodgeball event still belongs on its last day's schedule;
        # the card does not expose its results.
        query = query.filter(or_(core.Event.status != 2, dodgeball_final_day))
    events = []
    for event in _rows_to_dicts(query.all()):
        if event['event_type'] == 'general' and event.get('general_type') == 'dodgeball' and event['start_time'] < start:
            if day == get_event_dates()['day6']:
                # Both stages take place on Day 6; their times come from the
                # same match schedule shown on the full timetable.
                for round_name, matches in TIMETABLE_DETAILS['Dodgeball Round 2']['groups']:
                    if matches:
                        events.append({
                            **event,
                            'schedule_name': f"{event['name']} — {round_name}",
                            'schedule_time': datetime.strptime(matches[0][1], '%I:%M %p').strftime('%H:%M'),
                        })
                continue
            # The event's start_time belongs to Day 1, not its final day.
            event['schedule_time'] = 'TBD'
        else:
            event['schedule_time'] = event['start_time'].strftime('%H:%M') if event.get('start_time') else 'TBD'
        events.append(event)
    return sorted(events, key=lambda event: event['schedule_time'])


def _scored_events_through(day):
    _, end = _day_bounds(day)
    return _rows_to_dicts(
        core.Event.query
        .filter(
            core.Event.start_time < end,
            or_(
                core.Event.manual_1st_player_id.isnot(None),
                core.Event.manual_2nd_player_id.isnot(None),
                core.Event.manual_3rd_player_id.isnot(None),
            ),
        )
        .order_by(core.Event.start_time)
        .all()
    )


def _event_by_id(event_id):
    parsed_id = _parse_event_id(event_id)
    if parsed_id is None:
        return None
    return _model_to_dict(core.db.session.get(core.Event, parsed_id))


def _house_by_id(house_id):
    return _model_to_dict(core.db.session.get(core.House, house_id))


def _player_by_id(player_id):
    return _model_to_dict(core.db.session.get(core.Player, player_id))


def _player_by_house(house_id):
    return _model_to_dict(core.Player.query.filter_by(house_id1=house_id).first())


def _all_houses(order_by=None):
    query = core.House.query
    if order_by is not None:
        query = query.order_by(order_by)
    return _rows_to_dicts(query.all())


def _normalize_house_name(name):
    return ''.join(ch.lower() for ch in name if ch.isalnum())


def _get_house_logo_lookup():
    logo_dir = os.path.join(core.app.static_folder, 'house_logos', 'house-flags-3x2')
    logo_lookup = {}
    if os.path.isdir(logo_dir):
        extension_priority = {'.jpg': 0, '.jpeg': 1, '.png': 2}
        filenames = sorted(
            os.listdir(logo_dir),
            key=lambda filename: (
                _normalize_house_name(os.path.splitext(filename)[0]),
                extension_priority.get(os.path.splitext(filename)[1].lower(), 3),
                filename.casefold(),
            ),
        )
        for filename in filenames:
            stem, _ = os.path.splitext(filename)
            logo_lookup.setdefault(_normalize_house_name(stem), filename)
    return logo_lookup


def _get_public_points_context():
    today = china_now().strftime('%Y-%m-%d')
    schedule = get_event_dates()
    final_day = schedule['day6']
    is_final_day = today == final_day
    final_day_released = is_final_day_released()
    event_dates = list(schedule.values())

    if final_day_released:
        dates = event_dates
        show_participation = True
        flash_message = None
    elif today >= final_day:
        dates = event_dates[:-1]
        show_participation = False
        flash_message = "Results currently shown are based on Day 1–5 only. Day 6 totals will be released at the closing ceremony."
    else:
        dates = event_dates[:-1]
        show_participation = False
        flash_message = None

    return {
        'today': today,
        'dates': dates,
        'is_final_day': is_final_day,
        'final_day_released': final_day_released,
        'show_participation': show_participation,
        'flash_message': flash_message
    }


def _final_ranking_map_from_event(event):
    """House-level view of the final ranking (draw placements win over the map)."""
    if not isinstance(event, dict):
        return {}
    return {
        house_id: position
        for house_id, position in event_placement_map(event).items()
        if position in ('1st', '2nd', '3rd')
    }


def _public_podium(rows, event, key='house_id'):
    """Order podium rows by a saved manual final ranking, allowing equal ranks."""
    rows = [row for row in rows if row]
    saved = _final_ranking_map_from_event(event)
    if saved:
        by_house = {row.get(key): row for row in rows}
        ordered = []
        for position in ('1st', '2nd', '3rd'):
            for house_id, rank in saved.items():
                if rank == position and house_id in by_house:
                    ordered.append({**by_house[house_id], 'position': position})
        if ordered:
            return ordered
    return [
        {**row, 'position': position}
        for position, row in zip(('1st', '2nd', '3rd'), rows[:3])
    ]


def _order_rows_by_final_ranking(rows, event, key='house_id'):
    """Stable-sort rows into the saved manual final ranking, if one exists."""
    saved = _final_ranking_map_from_event(event)
    if not saved:
        return rows
    order = {'1st': 0, '2nd': 1, '3rd': 2}
    return sorted(
        rows,
        key=lambda row: order.get(saved.get(row.get(key)), 9)
    )


def _event_entrants(event_id):
    return _rows_to_dicts(
        core.EventEntrant.query
        .filter_by(event_id=event_id)
        .order_by(core.EventEntrant.slot_no)
        .all()
    )


def _entrant_labels(event_id):
    """Map entrant id -> ``Name (House)`` / ``House 1`` for timed events."""
    entrants = _event_entrants(event_id)
    totals = {}
    for entrant in entrants:
        house_id = entrant.get('house_id')
        totals[house_id] = totals.get(house_id, 0) + 1
    seen = {}
    labels = {}
    for entrant in entrants:
        house_id = entrant.get('house_id')
        house = _house_by_id(house_id)
        house_name = house['name'] if house else (house_id or 'N/A')
        seen[house_id] = seen.get(house_id, 0) + 1
        player_name = (entrant.get('player_name') or '').strip()
        if player_name:
            labels[entrant['_id']] = f'{player_name} ({house_name})'
        elif totals.get(house_id, 0) > 1:
            labels[entrant['_id']] = f'{house_name} {seen[house_id]}'
        else:
            labels[entrant['_id']] = house_name
    return labels


def _placement_rows(event):
    """Return placements with draw-slot keys, falling back to house keys."""
    return [
        {
            **row,
            'key': (
                f"e{row['entrant_id']}" if row.get('entrant_id')
                else row.get('house_id')
            ),
        }
        for row in event_placements(event)
    ]


def _row_placement_key(row):
    if row.get('entrant_id'):
        return f"e{row['entrant_id']}"
    return row.get('house_id')


def _public_timed_podium(rows, event):
    """Order timed-result rows by entrant-aware placements, else top three."""
    rows = [row for row in rows if row]
    placements = _placement_rows(event)
    if placements:
        ordered = []
        used = set()
        for position in ('1st', '2nd', '3rd'):
            for placement in placements:
                if placement['position'] != position:
                    continue
                key = placement['key']
                row = next(
                    (candidate for candidate in rows
                     if _row_placement_key(candidate) == key
                     and id(candidate) not in used),
                    None,
                )
                if row is not None:
                    used.add(id(row))
                    ordered.append({**row, 'position': position})
        if ordered:
            return ordered
    return [
        {**row, 'position': position}
        for position, row in zip(('1st', '2nd', '3rd'), rows[:3])
    ]


def _order_rows_by_placements(rows, event):
    placements = _placement_rows(event)
    if not placements:
        return rows
    by_key = {placement['key']: placement['position'] for placement in placements}
    order = {'1st': 0, '2nd': 1, '3rd': 2}
    return sorted(
        rows,
        key=lambda row: order.get(by_key.get(_row_placement_key(row)), 9),
    )


def _build_public_house_points_breakdown():
    houses = _all_houses(core.House.id)
    context = _get_public_points_context()
    logo_lookup = _get_house_logo_lookup()

    house_rows = {
        house['_id']: {
            'house_id': house['_id'],
            'name': house.get('name', ''),
            'color': house.get('color', '#133a55'),
            'color_name': house.get('color_name', 'House'),
            'logo_file': logo_lookup.get(_normalize_house_name(house.get('name', ''))),
            'points': 0,
            'participation_points': house.get('participation_points', 0) if context['show_participation'] else 0,
            'total_points': 0,
            'entries': []
        }
        for house in houses
    }

    events = _scored_events_through(max(context['dates']))

    player_cache = {}
    for event in events:
        category = event.get('category', 'Individual')

        # Draw events store entrant-level placements; a house may hold two
        # podium places and each one scores separately.
        positions = event_placements(event)
        if positions:
            for row in positions:
                house_id = row.get('house_id')
                pos = row.get('position')
                if house_id not in house_rows or pos not in ('1st', '2nd', '3rd'):
                    continue
                player = _player_by_house(house_id)
                if not player:
                    continue
                points = calculate_event_points(event, pos, house_id)
                house_rows[house_id]['points'] += points
                house_rows[house_id]['entries'].append({
                    'type': 'event',
                    'event_id': event.get('_id'),
                    'event_name': event.get('name', 'Unnamed Event'),
                    'event_type': event.get('event_type', 'general'),
                    'category': category,
                    'position': pos,
                    'player_name': row.get('label') or player.get('name', 'Unknown Player'),
                    'points': points,
                    'start_time': event.get('start_time'),
                    'location': event.get('location', 'TBD')
                })
            continue

        # Manual final ranking maps may contain equal ranks; they take
        # precedence over the legacy 1st/2nd/3rd podium columns.
        ranking_map = _final_ranking_map_from_event(event)
        if ranking_map:
            for house_id, pos in ranking_map.items():
                if house_id not in house_rows:
                    continue
                player = _player_by_house(house_id)
                if not player:
                    continue
                points = calculate_event_points(event, pos, house_id)
                house_rows[house_id]['points'] += points
                house_rows[house_id]['entries'].append({
                    'type': 'event',
                    'event_id': event.get('_id'),
                    'event_name': event.get('name', 'Unnamed Event'),
                    'event_type': event.get('event_type', 'general'),
                    'category': category,
                    'position': pos,
                    'player_name': player.get('name', 'Unknown Player'),
                    'points': points,
                    'start_time': event.get('start_time'),
                    'location': event.get('location', 'TBD')
                })
            continue

        for pos_key, pos in [('manual_1st_player_id', '1st'),
                             ('manual_2nd_player_id', '2nd'),
                             ('manual_3rd_player_id', '3rd')]:
            player_id = event.get(pos_key)
            if not player_id:
                continue
            if player_id in player_cache:
                player = player_cache[player_id]
            else:
                player = _player_by_id(player_id)
                player_cache[player_id] = player
            if not player:
                continue

            house_id = player.get('house_id1')
            if not house_id or house_id not in house_rows:
                continue

            points = calculate_event_points(event, pos, house_id)
            house_rows[house_id]['points'] += points
            house_rows[house_id]['entries'].append({
                'type': 'event',
                'event_id': event.get('_id'),
                'event_name': event.get('name', 'Unnamed Event'),
                'event_type': event.get('event_type', 'general'),
                'category': category,
                'position': pos,
                'player_name': player.get('name', 'Unknown Player'),
                'points': points,
                'start_time': event.get('start_time'),
                'location': event.get('location', 'TBD')
            })

    ranked = []
    for house in houses:
        row = house_rows[house['_id']]
        if context['show_participation'] and row['participation_points']:
            row['entries'].append({
                'type': 'participation',
                'event_name': 'Participation Points',
                'event_type': 'management',
                'category': 'Manual',
                'position': 'Added',
                'player_name': '',
                'points': row['participation_points'],
                'start_time': None,
                'location': 'Management'
            })
        row['entries'].sort(key=lambda entry: (
            entry['type'] != 'event',
            entry.get('start_time') or '',
            entry.get('event_name') or ''
        ))

        event_entries = [entry for entry in row['entries'] if entry['type'] == 'event']
        if event_entries:
            latest_entry = max(event_entries, key=lambda entry: (
                str(entry.get('start_time') or ''),
                str(entry.get('event_id') or '')
            ))
            latest_event_entries = [
                entry for entry in event_entries
                if entry.get('event_id') == latest_entry.get('event_id')
            ]
            row['latest_result'] = {
                'event_name': latest_entry['event_name'],
                'event_type': latest_entry['event_type'],
                'category': latest_entry['category'],
                'start_time': latest_entry['start_time'],
                'location': latest_entry['location'],
                'points': sum(entry['points'] for entry in latest_event_entries),
                'awards': [
                    {
                        'player_name': entry['player_name'],
                        'position': entry['position']
                    }
                    for entry in latest_event_entries
                ]
            }
        else:
            row['latest_result'] = None

        row['total_points'] = row['points'] + row['participation_points']
        ranked.append(row)

    ranked.sort(key=lambda x: (-x['total_points'], x['house_id']))
    return ranked, context


# ============= Public routes =============
@core.app.route('/')
@core.app.route('/home')
def home():
    houses, public_context = _build_public_house_points_breakdown()
    olympics_start_date = get_event_dates()['day1']
    china_today = china_now().date()
    olympics_day = (china_today - datetime.strptime(olympics_start_date, '%Y-%m-%d').date()).days + 1
    today = public_context['today']
    is_final_day = public_context['is_final_day']
    final_day_released = public_context['final_day_released']
    flash_message = public_context['flash_message']

    top_3_houses = []
    for idx, house in enumerate(houses[:3]):
        top_3_houses.append({
            'house_id': house['house_id'],
            'rank': idx + 1,
            'name': house['name'],
            'points': house['total_points'],
            'competition_points': house['points'],
            'participation_points': house['participation_points'],
            'color_name': house.get('color_name', 'House'),
            'color': house.get('color', '#133a55'),
            'logo_file': house.get('logo_file')
        })

    remaining_houses = []
    for idx, house in enumerate(houses[3:], start=4):
        remaining_houses.append({
            'house_id': house['house_id'],
            'rank': idx,
            'name': house['name'],
            'points': house['total_points'],
            'color': house.get('color', '#133a55'),
            'logo_file': house.get('logo_file')
        })

    today_display = datetime.strptime(today, '%Y-%m-%d').strftime('%A, %B %d')

    if is_final_day and not final_day_released:
        today_events = _events_on_day(today, include_completed=False)
    else:
        today_events = _events_on_day(today)
    return render_template('home.html',
                         top_3_houses=top_3_houses,
                         remaining_houses=remaining_houses,
                         today_date=today_display,
                         today_iso=today,
                         today_events=today_events,
                         olympics_start_date=olympics_start_date,
                         olympics_day=olympics_day,
                         flash_message=flash_message,
                         is_final_day=is_final_day,
                         final_day_released=final_day_released)


@core.app.route('/about/')
def about():
    return render_template('about.html', route='about')

# Fixed poster schedule, one entry per day in Day 1..Day 6 order.
# A day is a flat list of events, one per table column. Wednesday runs four
# events while every other day runs three, so the table carries four event
# columns and the other days leave the last one blank.
# Only the order of the days is fixed here: the printed dates come from the
# configured Day 1 date, so moving the event does not touch this table.
TIMETABLE_EVENTS = [
    [   # Day 1
        {'name': 'Tug of War', 'time': '3:30 PM', 'venue': 'Field'},
        {'name': 'Food Eating Contest', 'time': '5:30 PM', 'venue': 'Canteen'},
        {'name': 'Dodgeball Round 1', 'time': '7:00 PM', 'venue': 'Level 3 Sports Center'},
    ],
    [   # Day 2
        {'name': 'Ultimate Frisbee', 'time': '4:30 PM', 'venue': 'Field'},
        {'name': 'Badminton', 'time': '4:30 PM', 'venue': 'Level 3 Sports Center'},
        {'name': 'Darts', 'time': '4:30 PM', 'venue': 'Glasshouse'},
    ],
    [   # Day 3
        {'name': 'Football', 'time': '2:30 PM', 'venue': 'Field'},
        {'name': 'Kayaking', 'time': '2:30 PM', 'venue': 'Dock'},
        {'name': 'Female Tennis', 'time': '2:30 PM', 'venue': 'Tennis Court'},
        {'name': 'Table Tennis', 'time': '2:30 PM', 'venue': 'Level 3 Sports Center'},
    ],
    [   # Day 4
        {'name': 'Basketball', 'time': '4:30 PM', 'venue': 'Level 3 Sports Center'},
        {'name': 'Archery', 'time': '4:30 PM', 'venue': 'Level 4 Sports Center'},
        {'name': 'Male Tennis', 'time': '4:30 PM', 'venue': 'Tennis Court'},
    ],
    [   # Day 5
        {'name': 'Volleyball', 'time': '4:00 PM', 'venue': 'Level 3 Sports Center'},
        {'name': 'Arm Wrestling', 'time': '5:30 PM', 'venue': 'Canteen'},
        {'name': 'Speed Chess', 'time': '7:00 PM', 'venue': 'Glasshouse'},
    ],
    [   # Day 6
        {'name': 'Track and Field', 'time': '8:30 AM', 'venue': 'Field'},
        {'name': 'Swimming', 'time': '2:00 PM', 'venue': 'Level 1 Sports Center'},
        {'name': 'Dodgeball Round 2', 'time': '7:00 PM', 'venue': 'Level 3 Sports Center'},
    ],
]

# Day accent colours, taken from the printed schedule.
TIMETABLE_ACCENTS = ['#e2647c', '#7cc4bf', '#b5a0ce', '#8298dc', '#ef5f83', '#7cc4bf']


def _ordinal_suffix(day):
    """Return the suffix that turns 9 into '9th' and 22 into '22nd'."""
    if 11 <= day % 100 <= 13:
        return 'th'
    return {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')


def _timetable_brackets_with_results(event_dates):
    """Load management results without modifying the published timetable."""
    dates = list(event_dates.values())
    start = datetime.strptime(dates[0], '%Y-%m-%d')
    end = datetime.strptime(dates[-1], '%Y-%m-%d') + timedelta(days=1)
    event_rows = core.Event.query.filter(
        core.Event.start_time >= start,
        core.Event.start_time < end,
        core.Event.event_type.in_(['general', 'football', 'chess', 'archery_darts']),
    ).all()
    events = [{
        'id': row.id, 'name': row.name, 'start_time': row.start_time,
        'event_type': row.event_type, 'general_type': row.general_type,
        'archery_darts_type': row.archery_darts_type, 'gender': row.gender,
    } for row in event_rows]
    matches_by_type = {}
    for event_type, models in (
        ('general', (core.GeneralMatch,)),
        ('football', (core.FootballRound1Match, core.FootballRound2Match)),
        ('chess', (core.ChessMatch,)),
        ('archery_darts', (core.ArcheryDartsFinal,)),
    ):
        event_ids = [event['id'] for event in events if event['event_type'] == event_type]
        if not event_ids:
            continue
        results = matches_by_type.setdefault(event_type, {})
        for model in models:
            for row in model.query.filter(model.event_id.in_(event_ids)).all():
                results.setdefault(row.event_id, []).append({
                    'round': row.round, 'match_number': row.match_number,
                    'house1_id': row.house1_id, 'house2_id': row.house2_id,
                    'winner_id': row.winner_id, 'status': row.status,
                })
    houses = {house.id: house.name for house in core.House.query.all()}
    return resolve_timetable_brackets(
        TIMETABLE_BRACKETS, events, matches_by_type, houses, dates,
        final_day_released=is_final_day_released(),
    )


@core.app.route('/timetable/brackets.json')
def timetable_brackets_data():
    """Provide fresh bracket participants without refreshing the timetable."""
    response = jsonify(_timetable_brackets_with_results(get_event_dates()))
    response.cache_control.no_store = True
    return response


@core.app.route('/timetable/')
def timetable():
    """Display the whole six-day timetable as one table, with days as rows.

    Swapping the axes of the printed grid (days down the side instead of
    across the top) keeps the page readable on a phone: it scrolls
    top-to-bottom rather than sideways.
    """
    event_dates = get_event_dates()
    parsed_dates = [
        datetime.strptime(date, '%Y-%m-%d')
        for date in event_dates.values()
    ]
    column_count = max((len(day) for day in TIMETABLE_EVENTS), default=0)
    timetable_days = []
    for index, date in enumerate(parsed_dates):
        events = TIMETABLE_EVENTS[index] if index < len(TIMETABLE_EVENTS) else []
        timetable_days.append({
            'weekday': date.strftime('%A'),
            'date': f'{date.day}{_ordinal_suffix(date.day)} {date.strftime("%b")}',
            'iso_date': date.strftime('%Y-%m-%d'),
            'accent': TIMETABLE_ACCENTS[index % len(TIMETABLE_ACCENTS)],
            'events': events,
            'empty_columns': max(column_count - len(events), 0),
        })
    response = make_response(render_template(
        'timetable.html',
        route='timetable',
        timetable_days=timetable_days,
        column_count=column_count,
        timetable_details=TIMETABLE_DETAILS,
        timetable_brackets=_timetable_brackets_with_results(event_dates),
        today_iso=china_now().strftime('%Y-%m-%d'),
    ))
    response.cache_control.no_store = True
    return response


@core.app.route('/breakdown/')
@core.app.route('/house-points-breakdown/')
def house_points_breakdown():
    houses, context = _build_public_house_points_breakdown()
    competition_total = sum(h['points'] for h in houses)
    participation_total = sum(h['participation_points'] for h in houses)
    grand_total = sum(h['total_points'] for h in houses)

    return render_template(
        'house_points_breakdown.html',
        houses=houses,
        competition_total=competition_total,
        participation_total=participation_total,
        grand_total=grand_total,
        flash_message=context['flash_message'],
        show_participation=context['show_participation'],
        is_final_day=context['is_final_day'],
        final_day_released=context['final_day_released']
    )


def _is_event_locked(event):
    """Hide only final-day (Day 6) results until the release time."""
    if not event or is_final_day_released():
        return False
    start_time = event.get('start_time')
    if not start_time:
        return False
    return str(start_time)[:10] == get_event_dates()['day6']


def _format_track_time(total_seconds):
    if total_seconds is None:
        return ''
    minutes = int(total_seconds // 60)
    seconds = total_seconds - (minutes * 60)
    return f"{minutes}:{seconds:05.2f}"


def _compute_track_field_qualifiers(heats):
    return formats.track_qualifiers(heats)


def _track_field_has_finals(track_field_type):
    return track_field_type not in ['800m', 'long_jump']


def _compute_general_standings(round3_matches, general_type):
    """Rank the round-robin finalists.

    Entries are keyed by the draw slot (``e<id>``) when the event has entrants,
    so two players from the same house stay separate; legacy events keep using
    the house id and behave exactly as before.
    """
    standings = {}

    def side(match, index):
        entrant_id = match.get(f'entrant{index}_id')
        house_id = match.get(f'house{index}_id')
        key = f"e{entrant_id}" if entrant_id else house_id
        return key, {
            'key': key,
            'house_id': house_id,
            'entrant_id': entrant_id,
            'house_name': match.get(f'house{index}_name') or 'N/A',
        }

    for match in round3_matches:
        keys = {}
        for index in (1, 2):
            key, info = side(match, index)
            keys[index] = key
            if not key:
                continue
            if key not in standings:
                standings[key] = {
                    **info,
                    'wins': 0,
                    'losses': 0,
                    'points_for': 0,
                    'points_against': 0,
                    'survivors': 0
                }

        if match.get('status') != 'completed':
            continue

        score1 = match.get('score1', 0) or 0
        score2 = match.get('score2', 0) or 0
        if general_type == 'badminton':
            points1 = points2 = 0
            for set_score in match.get('set_scores') or []:
                try:
                    points1 += int(set_score[0] or 0)
                    points2 += int(set_score[1] or 0)
                except (TypeError, ValueError, IndexError):
                    continue
        else:
            points1, points2 = score1, score2

        if keys[1]:
            standings[keys[1]]['points_for'] += points1
            standings[keys[1]]['points_against'] += points2
        if keys[2]:
            standings[keys[2]]['points_for'] += points2
            standings[keys[2]]['points_against'] += points1

        winner_entrant = match.get('winner_entrant_id')
        if not winner_entrant and isinstance(match.get('extra'), dict):
            winner_entrant = match['extra'].get('winner_entrant_id')
        if winner_entrant:
            winner_side = 1 if winner_entrant == match.get('entrant1_id') else 2
        else:
            winner_side = 1 if match.get('winner_id') == match.get('house1_id') else 2

        winner_key = keys.get(winner_side)
        loser_key = keys.get(2 if winner_side == 1 else 1)
        if winner_key:
            standings[winner_key]['wins'] += 1
            if general_type == 'dodgeball':
                standings[winner_key]['survivors'] += (
                    match.get('left1', 0) if winner_side == 1 else match.get('left2', 0)
                ) or 0
        if loser_key:
            standings[loser_key]['losses'] += 1

    ranked = list(standings.values())
    for row in ranked:
        row['diff'] = row['points_for'] - row['points_against']
        house = _house_by_id(row['house_id'])
        if not row.get('house_name') or row['house_name'] == 'N/A':
            row['house_name'] = house['name'] if house else row['house_id']

    if general_type == 'dodgeball':
        ranked.sort(key=lambda x: (x['wins'], x['survivors'], x['house_name']), reverse=True)
    elif general_type == 'badminton':
        ranked.sort(key=lambda x: (x['wins'], x['points_for'], x['house_name']), reverse=True)
    else:
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    return ranked

@core.app.route('/results/')
def results_index():
    archery_darts_events = _rows_to_dicts(
        core.Event.query.filter_by(event_type='archery_darts').order_by(core.Event.start_time).all()
    )

    archery_events = []
    for event in archery_darts_events:
        archery_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'Archery & Darts'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'event_type': event.get('event_type'),
            'archery_darts_type': event.get('archery_darts_type', 'archery'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    track_field_events_raw = _rows_to_dicts(
        core.Event.query.filter_by(event_type='track_field').order_by(core.Event.start_time).all()
    )

    track_field_events = []
    long_jump_events = []
    for event in track_field_events_raw:
        if event.get('track_field_type') in ['long_jump']:
            if event.get('track_field_type') == 'long_jump':
                long_jump_events.append({
                    '_id': event['_id'],
                    'name': event.get('name', 'Long Jump'),
                    'start_time': event.get('start_time'),
                    'end_time': event.get('end_time'),
                    'location': event.get('location', 'TBD'),
                    'track_field_type': event.get('track_field_type', 'long_jump'),
                    'status': event.get('status', 0),
                    'locked': _is_event_locked(event)
                })
            continue
        track_field_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'Track & Field'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'track_field_type': event.get('track_field_type', 'track'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    swimming_events_raw = _rows_to_dicts(
        core.Event.query
        .filter(core.Event.event_type.in_(['swimming', 'swimming_relay']))
        .order_by(core.Event.start_time)
        .all()
    )

    swimming_events = []
    swimming_relay_events = []
    for event in swimming_events_raw:
        is_relay = (
            event.get('event_type') == 'swimming_relay'
            or event.get('swimming_type') == 'relay'
        )
        row = {
            '_id': event['_id'],
            'name': event.get('name', 'Swimming Relay' if is_relay else 'Swimming'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        }
        if is_relay:
            swimming_relay_events.append(row)
        else:
            swimming_events.append(row)

    kayaking_events_raw = _rows_to_dicts(
        core.Event.query.filter_by(event_type='kayaking').order_by(core.Event.start_time).all()
    )

    kayaking_events = []
    for event in kayaking_events_raw:
        kayaking_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'Kayaking'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    football_events_raw = _rows_to_dicts(
        core.Event.query.filter_by(event_type='football').order_by(core.Event.start_time).all()
    )

    football_events = []
    for event in football_events_raw:
        football_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'Football'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    general_team_types = {'basketball', 'frisbee', 'volleyball', 'table_tennis', 'armwrestling', 'dodgeball', 'tug_of_war', 'badminton', 'tennis'}
    general_type_labels = {
        'basketball': 'Basketball',
        'frisbee': 'Frisbee',
        'volleyball': 'Volleyball',
        'table_tennis': 'Table Tennis',
        'badminton': 'Badminton',
        'tennis': 'Tennis',
        'armwrestling': 'Arm Wrestling',
        'dodgeball': 'Dodgeball',
        'tug_of_war': 'Tug of War'
    }
    general_events_raw = _rows_to_dicts(
        core.Event.query.filter_by(event_type='general').order_by(core.Event.start_time).all()
    )
    general_team_events = []
    for event in general_events_raw:
        gtype = event.get('general_type')
        if gtype not in general_team_types:
            continue
        general_team_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'General Team Game'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'general_type': gtype,
            'general_type_label': general_type_labels.get(gtype, gtype),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    eating_events_raw = _rows_to_dicts(
        core.Event.query.filter_by(event_type='eating').order_by(core.Event.start_time).all()
    )
    eating_events = []
    for event in eating_events_raw:
        eating_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'Food Eating'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    chess_events_raw = _rows_to_dicts(
        core.Event.query.filter_by(event_type='chess').order_by(core.Event.start_time).all()
    )
    chess_events = []
    for event in chess_events_raw:
        chess_events.append({
            '_id': event['_id'],
            'name': event.get('name', 'Chess'),
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location', 'TBD'),
            'status': event.get('status', 0),
            'locked': _is_event_locked(event)
        })

    all_events = []
    for event in archery_events:
        all_events.append({
            'name': event['name'],
            'type_label': f"Archery & Darts ({'Darts' if event.get('archery_darts_type') == 'darts' else 'Archery'})",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/archery-darts/{event['_id']}/"
        })

    for event in track_field_events:
        all_events.append({
            'name': event['name'],
            'type_label': f"Track & Field ({event.get('track_field_type')})",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/track-field/{event['_id']}/"
        })

    for event in long_jump_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Track & Field (Long Jump)",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/track-field/long-jump/{event['_id']}/"
        })

    for event in swimming_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Swimming",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/swimming/{event['_id']}/"
        })

    for event in swimming_relay_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Swimming Relay",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/swimming/{event['_id']}/"
        })

    for event in kayaking_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Kayaking",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/kayaking/{event['_id']}/"
        })

    for event in football_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Football",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/football/{event['_id']}/"
        })

    for event in general_team_events:
        all_events.append({
            'name': event['name'],
            'type_label': f"General ({event.get('general_type_label')})",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/general-team/{event['_id']}/"
        })

    for event in eating_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Food Eating",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/eating/{event['_id']}/"
        })

    for event in chess_events:
        all_events.append({
            'name': event['name'],
            'type_label': "Chess (3 boards)",
            'start_time': event.get('start_time'),
            'end_time': event.get('end_time'),
            'location': event.get('location'),
            'status': event.get('status', 0),
            'locked': event.get('locked', False),
            'href': f"/results/chess/{event['_id']}/"
        })

    all_events.sort(key=lambda x: (x.get('name') or '').lower())

    return render_template(
        'results_index.html',
        all_events=all_events
    )


@core.app.route('/results/archery-darts/<string:event_id>/')
def results_archery_darts_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'archery_darts':
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)
    is_darts = event.get('archery_darts_type') == 'darts'

    houses = _all_houses()
    house_map = {h['_id']: h for h in houses}
    color_map = {h['_id']: h.get('color', '#ccc') for h in houses}

    qualifiers = _rows_to_dicts(
        core.ArcheryDartsQualifying.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.ArcheryDartsQualifying.rank)
        .all()
    )
    for q in qualifiers:
        if q.get('status') is None:
            q['status'] = 'completed' if q.get('score') is not None else 'pending'
    qualifiers.sort(key=lambda x: x.get('rank') or 999)

    finals = _rows_to_dicts(
        core.ArcheryDartsFinal.query
        .filter_by(event_id=event_obj_id)
        .all()
    )
    finals_by_round = {m.get('round'): m for m in finals}

    medalists = {}
    gold = finals_by_round.get('gold')
    bronze = finals_by_round.get('bronze')
    if gold and bronze and gold.get('winner_id') and bronze.get('winner_id'):
        first_house = gold['winner_id']
        second_house = gold['house2_id'] if first_house == gold.get('house1_id') else gold.get('house1_id')
        third_house = bronze['winner_id']
        medalists = {
            'gold': house_map.get(first_house),
            'silver': house_map.get(second_house),
            'bronze': house_map.get(third_house)
        }

    if _final_ranking_map_from_event(event):
        podium = _public_podium(list(house_map.values()), event, key='_id')
    else:
        podium = _public_podium(
            [medalists.get('gold'), medalists.get('silver'), medalists.get('bronze')],
            event,
            key='_id'
        )

    return render_template(
        'results_archery_darts_detail.html',
        event=event,
        locked=locked,
        is_darts=is_darts,
        qualifiers=qualifiers,
        finals=finals_by_round,
        medalists=medalists,
        podium=podium,
        color_map=color_map
    )


@core.app.route('/results/track-field/<string:event_id>/')
def results_track_field_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'track_field':
        return redirect(url_for('results_index'))

    if event.get('track_field_type') in ['long_jump']:
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    houses = _all_houses()
    house_map = {h['_id']: h for h in houses}
    color_map = {h['_id']: h.get('color', '#ccc') for h in houses}
    entrant_labels = _entrant_labels(event_obj_id)

    heats = _rows_to_dicts(
        core.TrackFieldHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.TrackFieldHeat.heat_number, core.TrackFieldHeat.lane_number)
        .all()
    )
    heats_by = {}
    for index, lane in enumerate(heats, start=1):
        house = house_map.get(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        lane['display_lane_number'] = index
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        heats_by.setdefault(lane.get('heat_number') or 1, []).append(lane)
    race_entries = heats if event.get('track_field_type') == '800m' else []

    heat_winners, fastest_next, qualifiers = _compute_track_field_qualifiers(heats)

    finals = []
    finals_ranked = []
    if _track_field_has_finals(event.get('track_field_type')):
        finals = _rows_to_dicts(
            core.TrackFieldFinal.query
            .filter_by(event_id=event_obj_id)
            .order_by(core.TrackFieldFinal.lane_number)
            .all()
        )
        for lane in finals:
            house = house_map.get(lane.get('house_id')) if lane.get('house_id') else None
            lane['house_name'] = house['name'] if house else 'N/A'
            lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
            lane['display_name'] = lane['label']
            if lane.get('status') == 'dnf':
                lane['time_display'] = 'N/A'
            else:
                lane['time_display'] = _format_track_time(lane.get('time_total'))
            if lane.get('time_total') is not None:
                finals_ranked.append(lane)
        finals_ranked.sort(key=lambda x: x.get('time_total') or 999999)

    heats_ranked = [l for l in heats if l.get('time_total') is not None]
    heats_ranked.sort(key=lambda x: x.get('time_total'))
    podium = _public_timed_podium(
        finals_ranked if event.get('track_field_type') != '800m' else heats_ranked,
        event,
    )

    return render_template(
        'results_track_field_detail.html',
        event=event,
        locked=locked,
        heats_by=heats_by,
        heat_winners=heat_winners,
        fastest_next=fastest_next,
        qualifiers=qualifiers,
        finals=finals,
        finals_ranked=finals_ranked,
        heats_ranked=heats_ranked,
        race_entries=race_entries,
        podium=podium,
        color_map=color_map
    )


@core.app.route('/results/track-field/long-jump/<string:event_id>/')
def results_track_field_long_jump(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'track_field':
        return redirect(url_for('results_index'))

    if event.get('track_field_type') != 'long_jump':
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    results = _rows_to_dicts(
        core.TrackFieldLongJump.query
        .filter_by(event_id=event_obj_id)
        .order_by(
            core.TrackFieldLongJump.entrant_id,
            core.TrackFieldLongJump.id,
            core.TrackFieldLongJump.house_id,
        )
        .all()
    )
    entrant_labels = _entrant_labels(event_obj_id)
    for row in results:
        house = _house_by_id(row.get('house_id'))
        house_name = house['name'] if house else row.get('house_id')
        row['house_name'] = entrant_labels.get(row.get('entrant_id'), house_name)
        row['label'] = row['house_name']

    ranked = [r for r in results if r.get('best') is not None]
    ranked.sort(key=lambda x: x.get('best', 0), reverse=True)
    ranked = _order_rows_by_placements(ranked, event)
    for idx, row in enumerate(ranked, start=1):
        row['rank'] = idx
    podium = _public_timed_podium(ranked, event)

    return render_template(
        'results_track_field_long_jump.html',
        event=event,
        locked=locked,
        results=results,
        ranked=ranked,
        podium=podium
    )


@core.app.route('/results/swimming/<string:event_id>/')
def results_swimming_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') not in ('swimming', 'swimming_relay'):
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    houses = _all_houses()
    house_map = {h['_id']: h for h in houses}
    color_map = {h['_id']: h.get('color', '#ccc') for h in houses}
    entrant_labels = _entrant_labels(event_obj_id)

    heats = _rows_to_dicts(
        core.SwimmingHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.SwimmingHeat.heat_number, core.SwimmingHeat.lane_number)
        .all()
    )
    for lane in heats:
        house = house_map.get(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))

    qualifiers = formats.fastest_qualifiers(heats)

    finals = _rows_to_dicts(
        core.SwimmingFinal.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.SwimmingFinal.lane_number)
        .all()
    )
    finals_ranked = []
    for lane in finals:
        house = house_map.get(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            finals_ranked.append(lane)
    finals_ranked.sort(key=lambda x: x.get('time_total') or 999999)
    podium = _public_timed_podium(finals_ranked, event)

    return render_template(
        'results_swimming_detail.html',
        event=event,
        locked=locked,
        heats=heats,
        qualifiers=qualifiers,
        finals=finals,
        finals_ranked=finals_ranked,
        podium=podium,
        color_map=color_map,
        is_relay=formats.is_swimming_relay(event)
    )


@core.app.route('/results/kayaking/<string:event_id>/')
def results_kayaking_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'kayaking':
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    houses = _all_houses()
    house_map = {h['_id']: h for h in houses}
    color_map = {h['_id']: h.get('color', '#ccc') for h in houses}

    results = _rows_to_dicts(
        core.KayakingResult.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.KayakingResult.lane_number)
        .all()
    )
    entrants = _rows_to_dicts(
        core.EventEntrant.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.EventEntrant.slot_no)
        .all()
    )
    draw_size = formats.plan_for_event(event)['draw_size'] if entrants else None
    if draw_size:
        entrants = [
            entrant for entrant in entrants
            if (entrant.get('slot_no') or 0) <= draw_size
        ]
    # A house can enter two kayaking participants. Show the player name when it
    # was recorded, and number repeated houses otherwise.
    house_counts = {}
    for entrant in entrants:
        house_id = entrant.get('house_id')
        house_counts[house_id] = house_counts.get(house_id, 0) + 1
    house_seen = {}
    entrant_labels = {}
    for entrant in entrants:
        house_id = entrant.get('house_id')
        house = house_map.get(house_id)
        house_name = house['name'] if house else (house_id or 'N/A')
        player_name = (entrant.get('player_name') or '').strip()
        if draw_size == 10:
            # Male kayaking has exactly one participant per house, so names are
            # not used and the house label is enough.
            player_name = ''
        if player_name:
            entrant_labels[entrant['_id']] = f'{player_name} ({house_name})'
        elif house_counts.get(house_id, 0) > 1:
            house_seen[house_id] = house_seen.get(house_id, 0) + 1
            entrant_labels[entrant['_id']] = f'{house_name} {house_seen[house_id]}'
        else:
            entrant_labels[entrant['_id']] = house_name

    ranked = []
    non_ranked = []
    for lane in results:
        if entrants and (
            not lane.get('entrant_id')
            or (draw_size and (lane.get('lane_number') or 0) > draw_size)
        ):
            # Empty legacy placeholder rows must not appear in a 10/14 page.
            continue
        house = house_map.get(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        lane['participant_name'] = entrant_labels.get(lane.get('entrant_id'))
        lane['display_name'] = lane.get('participant_name') or lane['house_name']
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            ranked.append(lane)
        else:
            non_ranked.append(lane)

    ranked.sort(key=lambda x: x.get('time_total') or 999999)
    for idx, lane in enumerate(ranked, start=1):
        lane['rank'] = idx
    non_ranked.sort(key=lambda x: x.get('lane_number') or 999999)
    rankings_all = ranked + non_ranked

    return render_template(
        'results_kayaking_detail.html',
        event=event,
        locked=locked,
        results=results,
        rankings=ranked,
        rankings_all=rankings_all,
        color_map=color_map
    )


@core.app.route('/results/football/<string:event_id>/')
def results_football_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'football':
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    houses = _all_houses()
    house_map = {h['_id']: h for h in houses}
    color_map = {h['_id']: h.get('color', '#ccc') for h in houses}

    round1_matches = _rows_to_dicts(
        core.FootballRound1Match.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound1Match.match_number)
        .all()
    )
    round2_matches = _rows_to_dicts(
        core.FootballRound2Match.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound2Match.match_number)
        .all()
    )
    round3_matches = _rows_to_dicts(
        core.FootballRound3Match.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound3Match.match_number)
        .all()
    )

    for m in round1_matches:
        h1 = house_map.get(m.get('house1_id')) if m.get('house1_id') else None
        h2 = house_map.get(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = h1['name'] if h1 else 'N/A'
        m['house2_name'] = h2['name'] if h2 else 'N/A'

    for m in round2_matches:
        h1 = house_map.get(m.get('house1_id')) if m.get('house1_id') else None
        h2 = house_map.get(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = h1['name'] if h1 else 'N/A'
        m['house2_name'] = h2['name'] if h2 else 'N/A'

    for m in round3_matches:
        h1 = house_map.get(m.get('house1_id')) if m.get('house1_id') else None
        h2 = house_map.get(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = h1['name'] if h1 else 'N/A'
        m['house2_name'] = h2['name'] if h2 else 'N/A'

    standings = {}
    for m in round3_matches:
        h1 = m.get('house1_id')
        h2 = m.get('house2_id')
        if not h1 or not h2:
            continue
        for h in [h1, h2]:
            if h not in standings:
                standings[h] = {
                    'house_id': h,
                    'points': 0,
                    'wins': 0,
                    'draws': 0,
                    'losses': 0,
                    'diff': 0,
                    'points_for': 0
                }

        if m.get('score1') is None or m.get('score2') is None:
            continue
        s1 = int(m.get('score1'))
        s2 = int(m.get('score2'))
        standings[h1]['points_for'] += s1
        standings[h2]['points_for'] += s2
        standings[h1]['diff'] += s1 - s2
        standings[h2]['diff'] += s2 - s1
        # Rulebook Round 3: win 3, draw 1, loss 0.
        if s1 > s2:
            standings[h1]['points'] += 3
            standings[h1]['wins'] += 1
            standings[h2]['losses'] += 1
        elif s2 > s1:
            standings[h2]['points'] += 3
            standings[h2]['wins'] += 1
            standings[h1]['losses'] += 1
        else:
            standings[h1]['points'] += 1
            standings[h2]['points'] += 1
            standings[h1]['draws'] += 1
            standings[h2]['draws'] += 1

    standings_list = list(standings.values())
    for row in standings_list:
        house = house_map.get(row['house_id'])
        row['house_name'] = house['name'] if house else row['house_id']
    standings_list.sort(key=lambda x: (-x['points'], -x['diff'], -x['points_for'], x['house_name']))
    standings_list = _order_rows_by_final_ranking(standings_list, event)
    podium = _public_podium(standings_list, event)

    return render_template(
        'results_football_detail.html',
        event=event,
        locked=locked,
        round1_matches=round1_matches,
        round2_matches=round2_matches,
        round3_matches=round3_matches,
        standings=standings_list,
        podium=podium,
        color_map=color_map
    )


@core.app.route('/results/general-team/<string:event_id>/')
def results_general_team_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'general':
        return redirect(url_for('results_index'))

    general_team_types = {'basketball', 'frisbee', 'volleyball', 'table_tennis', 'armwrestling', 'dodgeball', 'tug_of_war', 'badminton', 'tennis'}
    if event.get('general_type') not in general_team_types:
        return redirect(url_for('results_index'))

    is_badminton = event.get('general_type') == 'badminton'
    is_tennis = event.get('general_type') == 'tennis'
    is_dodgeball = event.get('general_type') == 'dodgeball'
    winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']

    locked = _is_event_locked(event)

    houses = _all_houses()
    house_map = {h['_id']: h for h in houses}
    has_matches = core.GeneralMatch.query.filter_by(event_id=event_obj_id).count() > 0
    plan = formats.plan_for_event(event, has_matches=has_matches)

    def load_stage(round_key):
        rows = _rows_to_dicts(
            core.GeneralMatch.query
            .filter_by(event_id=event_obj_id, round=str(round_key))
            .order_by(core.GeneralMatch.match_number)
            .all()
        )
        for m in rows:
            if m.get('bye'):
                m['house2_name'] = 'BYE'
            for side in (1, 2):
                if m.get(f'house{side}_name'):
                    continue
                house = house_map.get(m.get(f'house{side}_id'))
                m[f'house{side}_name'] = house['name'] if house else 'N/A'
            if winner_only and m.get('winner_id') and not m.get('winner_name'):
                entrant_id = m.get('winner_entrant_id')
                if entrant_id and entrant_id == m.get('entrant1_id'):
                    m['winner_name'] = m['house1_name']
                elif entrant_id and entrant_id == m.get('entrant2_id'):
                    m['winner_name'] = m['house2_name']
                elif m.get('winner_id') == m.get('house1_id'):
                    m['winner_name'] = m['house1_name']
                else:
                    m['winner_name'] = m['house2_name']
        return rows

    stages = []
    for stage in plan['stages']:
        stages.append({
            'key': stage['key'],
            'label': stage['label'],
            'kind': stage['kind'],
            'matches': load_stage(stage['key']),
        })

    round3_matches = next(
        (stage['matches'] for stage in stages if stage['key'] == '3'), []
    )
    standings = _compute_general_standings(round3_matches, event.get('general_type')) \
        if round3_matches else []
    if standings:
        standings = _order_rows_by_final_ranking(standings, event)

    placements = event_placements(event)
    if placements:
        position_order = {'1st': 0, '2nd': 1, '3rd': 2}
        podium = []
        for row in sorted(placements, key=lambda item: position_order.get(item.get('position'), 9)):
            house = _house_by_id(row.get('house_id'))
            player_name = None
            if row.get('entrant_id'):
                entrant = core.db.session.get(core.EventEntrant, row['entrant_id'])
                player_name = (entrant.player_name or '').strip() or None if entrant else None
            podium.append({
                'position': row['position'],
                'house_name': house['name'] if house else row.get('house_id'),
                'player_name': player_name,
                'wins': None,
                'diff': None,
            })
    else:
        podium = _public_podium(standings, event)

    return render_template(
        'results_general_team_detail.html',
        event=event,
        locked=locked,
        is_badminton=is_badminton,
        is_tennis=is_tennis,
        is_dodgeball=is_dodgeball,
        winner_only=winner_only,
        stages=stages,
        standings=standings,
        podium=podium
    )


CHESS_POSITION_ORDER = ('1st', '2nd', '3rd')


def _chess_ranking_map_from_event(event):
    """Normalise chess_final_ranking into {house_id: '1st'|'2nd'|'3rd'}."""
    stored = event.get('chess_final_ranking') if isinstance(event, dict) else None
    if isinstance(stored, dict):
        return {
            house_id: position
            for house_id, position in stored.items()
            if position in CHESS_POSITION_ORDER
        }
    if isinstance(stored, list):
        return {
            house_id: CHESS_POSITION_ORDER[index]
            for index, house_id in enumerate(stored[:3])
            if house_id
        }
    return {}


def _chess_standings(event_obj_id):
    """Round-robin standings for the public chess results page."""
    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3')
        .order_by(core.ChessMatch.match_number).all()
    )
    standings = {}

    for match in matches:
        house1_id = match.get('house1_id')
        house2_id = match.get('house2_id')
        for house_id in (house1_id, house2_id):
            if not house_id:
                continue
            if house_id not in standings:
                standings[house_id] = {
                    'house_id': house_id,
                    'team_wins': 0,
                    'team_losses': 0,
                    'board_points': 0.0,
                    'board_points_against': 0.0,
                    'head_to_head_wins': 0
                }

        if match.get('status') != 'completed':
            continue

        score1 = match.get('score1') or 0
        score2 = match.get('score2') or 0
        if house1_id:
            standings[house1_id]['board_points'] += score1
            standings[house1_id]['board_points_against'] += score2
        if house2_id:
            standings[house2_id]['board_points'] += score2
            standings[house2_id]['board_points_against'] += score1

        if match.get('winner_id') == house1_id:
            standings[house1_id]['team_wins'] += 1
            standings[house1_id]['head_to_head_wins'] += 1
            if house2_id:
                standings[house2_id]['team_losses'] += 1
        elif match.get('winner_id') == house2_id:
            standings[house2_id]['team_wins'] += 1
            standings[house2_id]['head_to_head_wins'] += 1
            if house1_id:
                standings[house1_id]['team_losses'] += 1

    ranked = list(standings.values())
    for row in ranked:
        row['board_diff'] = row['board_points'] - row['board_points_against']
        house = _house_by_id(row['house_id'])
        row['house_name'] = house['name'] if house else row['house_id']

    ranked.sort(key=lambda row: (
        -row['team_wins'],
        -row['head_to_head_wins'],
        -row['board_diff'],
        -row['board_points'],
        row['house_name']
    ))
    for index, row in enumerate(ranked, start=1):
        row['rank'] = index
    return ranked


@core.app.route('/results/chess/<string:event_id>/')
def results_chess_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'chess':
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    rounds = []
    for round_number, label in (
        ('1', 'Round 1'),
        ('2', 'Round 2'),
        ('3', 'Round 3 (Round Robin)')
    ):
        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round=round_number)
            .order_by(core.ChessMatch.match_number).all()
        )
        match_ids = [match['_id'] for match in matches]
        boards = {}
        if match_ids:
            rows = core.ChessBoard.query.filter(
                core.ChessBoard.match_id.in_(match_ids)
            ).order_by(core.ChessBoard.match_id, core.ChessBoard.board_number).all()
            for board in _rows_to_dicts(rows):
                boards.setdefault(board['match_id'], []).append(board)

        for match in matches:
            match['boards'] = boards.get(match['_id'], [])
            winner = _house_by_id(match.get('winner_id')) if match.get('winner_id') else None
            match['winner_name'] = winner['name'] if winner else None

        rounds.append({'label': label, 'matches': matches})

    return render_template(
        'results_chess_detail.html',
        event=event,
        locked=locked,
        rounds=rounds,
        standings=_chess_standings(event_obj_id),
        saved_ranking=_chess_ranking_map_from_event(event)
    )


@core.app.route('/results/eating/<string:event_id>/')
def results_eating_detail(event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        return redirect(url_for('results_index'))

    event = _event_by_id(event_id)
    if not event or event.get('event_type') != 'eating':
        return redirect(url_for('results_index'))

    locked = _is_event_locked(event)

    final_results = _rows_to_dicts(
        core.EatingRound.query
        .filter_by(event_id=event_obj_id, result_type='final_ranking')
        .order_by(core.EatingRound.rank)
        .all()
    )
    score_results = _rows_to_dicts(
        core.EatingRound.query
        .filter_by(event_id=event_obj_id, result_type='total_score')
        .order_by(core.EatingRound.rank)
        .all()
    )

    rankings = []

    score_map = {row.get('house_id'): row.get('points') or 0 for row in score_results}

    def eating_score_tie(rows):
        if len(rows) < 12:
            return False
        scores = [row.get('points') or 0 for row in rows]
        if len(set(scores[:3])) == 3 and scores[2] != scores[3]:
            return False
        return True

    tie_pending = bool(score_results and not final_results and eating_score_tie(score_results))

    if final_results:
        for row in final_results:
            house = _house_by_id(row.get('house_id'))
            rankings.append({
                'house_id': row.get('house_id'),
                'house_name': house['name'] if house else row.get('house_id'),
                'rank': row.get('rank'),
                'total_points': score_map.get(row.get('house_id'))
            })
    elif score_results:
        for row in score_results:
            house = _house_by_id(row.get('house_id'))
            rankings.append({
                'house_id': row.get('house_id'),
                'house_name': house['name'] if house else row.get('house_id'),
                'rank': row.get('rank'),
                'total_points': row.get('points') or 0
            })
    else:
        house_points = {}
        all_results = _rows_to_dicts(
            core.EatingRound.query
            .filter(core.EatingRound.event_id == event_obj_id)
            .filter(core.EatingRound.round.in_([1, 2, 3]))
            .all()
        )
        for result in all_results:
            house_id = result.get('house_id')
            if not house_id:
                continue
            if house_id not in house_points:
                house_points[house_id] = 0
            house_points[house_id] += result.get('points', 0)

        for house_id, points in house_points.items():
            house = _house_by_id(house_id)
            if house:
                rankings.append({
                    'house_id': house['_id'],
                    'house_name': house['name'],
                    'total_points': points
                })
        rankings.sort(key=lambda x: (-x['total_points'], x['house_id']))
        for index, row in enumerate(rankings, start=1):
            row['rank'] = index

    return render_template(
        'results_eating_detail.html',
        event=event,
        locked=locked,
        rankings=rankings,
        score_mode=bool(score_results),
        tie_pending=tie_pending
    )


# ============= API routes =============
@core.app.route('/autocomplete/players', methods=['GET'])
def autocomplete_players():
    query = request.args.get('q', '')
    players = (
        core.Player.query
        .filter(core.Player.name.ilike(f'%{query}%'))
        .order_by(core.Player.name)
        .limit(5)
        .all()
    )
    return jsonify([p.name for p in players])


# ============= Debug routes (only when DEBUG=true) =============
if core.DEBUG:
    @core.app.route('/debug/check-event/<string:event_id>')
    def debug_check_event(event_id):
        try:
            event = _event_by_id(event_id)
            if event:
                return {
                    'id': str(event['_id']),
                    'name': event.get('name'),
                    'event_type': event.get('event_type'),
                    'status': event.get('status')
                }
            return {'error': 'Event not found'}
        except Exception as e:
            return {'error': str(e)}


# ============= Error handling =============
@core.app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404


@core.app.context_processor
def utility_processor():
    schedule = get_event_dates()
    start_date = datetime.strptime(schedule['day1'], '%Y-%m-%d')
    end_date = datetime.strptime(schedule['day6'], '%Y-%m-%d')
    if start_date.month == end_date.month and start_date.year == end_date.year:
        event_date_range = (
            f"{start_date.strftime('%B')} {start_date.day}-{end_date.day}, "
            f"{end_date.year}"
        )
    else:
        event_date_range = (
            f"{start_date.strftime('%B')} {start_date.day} - "
            f"{end_date.strftime('%B')} {end_date.day}, {end_date.year}"
        )
    return dict(
        now=china_now,
        event_date_range=event_date_range,
    )

@core.app.before_request
def track_client_ip():
    # Prefer X-Forwarded-For when behind a proxy.
    ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    if ip and ',' in ip:
        ip = ip.split(',')[0].strip()

    # Demo only; write production access data to logs or the database.
    print(f"[access] URL={request.path} IP={ip} UA={request.user_agent.string}")
