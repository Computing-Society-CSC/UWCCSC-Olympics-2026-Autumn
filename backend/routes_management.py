# routes_management.py - management and admin routes
from flask import render_template, request, redirect, url_for, jsonify, flash
from datetime import datetime
from . import core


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


def _parse_form_datetime(value):
    return datetime.strptime(value.replace('T', ' '), '%Y-%m-%d %H:%M')


def _format_form_datetime(value):
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%dT%H:%M')
    return str(value).replace(' ', 'T') if value else ''


def _house_by_id(house_id):
    return _model_to_dict(core.db.session.get(core.House, house_id))


def _player_by_id(player_id):
    return _model_to_dict(core.db.session.get(core.Player, player_id))


def _player_by_name(name):
    return _model_to_dict(core.Player.query.filter_by(name=name).first())


def _player_by_house(house_id):
    return _model_to_dict(core.Player.query.filter_by(house_id1=house_id).first())


def _event_by_id(event_id):
    parsed_id = _parse_event_id(event_id)
    if parsed_id is None:
        return None
    return _model_to_dict(core.db.session.get(core.Event, parsed_id))


def _event_model_by_id(event_id):
    parsed_id = _parse_event_id(event_id)
    if parsed_id is None:
        return None
    return core.db.session.get(core.Event, parsed_id)


def _all_houses(order_by=None):
    query = core.House.query
    if order_by is not None:
        query = query.order_by(order_by)
    return _rows_to_dicts(query.all())


def _event_extra_from(data):
    model_fields = set(core.Event.__table__.columns.keys())
    return {key: value for key, value in data.items() if key not in model_fields}


def _create_event_from_data(data):
    extra = _event_extra_from(data)
    event = core.Event(
        name=data['name'],
        start_time=data['start_time'],
        end_time=data['end_time'],
        status=data['status'],
        category=data.get('category', 'Individual'),
        gender=data.get('gender') or 'Mixed',
        location=data.get('location', 'TBD'),
        event_type=data.get('event_type', 'general'),
        archery_darts_type=data.get('archery_darts_type'),
        general_type=data.get('general_type'),
        track_field_type=data.get('track_field_type'),
        qualification=data.get('qualification'),
        manual_1st_player_id=data.get('manual_1st_player_id'),
        manual_2nd_player_id=data.get('manual_2nd_player_id'),
        manual_3rd_player_id=data.get('manual_3rd_player_id'),
        extra=extra or None,
        created_at=data.get('created_at') or datetime.utcnow()
    )
    core.db.session.add(event)
    core.db.session.commit()
    return event


def _apply_fields(row, data):
    """Assign ``data`` onto an ORM row, storing keys without a matching column in the JSON ``extra`` column."""
    columns = set(row.__table__.columns.keys())
    extra = dict(row.extra) if ('extra' in columns and isinstance(row.extra, dict)) else {}
    for key, value in data.items():
        if key in columns and key != 'extra':
            setattr(row, key, value)
        else:
            extra[key] = value
    if 'extra' in columns:
        row.extra = extra or None
    return row


def _get_or_create(model, filters):
    row = model.query.filter_by(**filters).first()
    if row is None:
        row = model(**filters)
        core.db.session.add(row)
    return row


def _default_event_category(event_type, general_type=None, track_field_type=None,
                            swimming_type=None, archery_darts_type=None):
    """Return the rulebook category for a sport.

    The 2026 rulebook colour-codes the events list (p.4-5): orange =
    individual, blue = team, green = house. The management form still submits a
    category and managers may override it; this helper only supplies the default
    so a forgotten dropdown cannot move an event into the wrong point band.
    """
    if event_type == 'general':
        if general_type in ('basketball', 'frisbee', 'volleyball'):
            return 'Team'
        if general_type in ('dodgeball', 'tug_of_war'):
            return 'House'
        return 'Individual'
    if event_type == 'archery_darts':
        return 'House' if archery_darts_type == 'archery' else 'Individual'
    if event_type == 'track_field':
        return 'Team' if track_field_type == '4x100m' else 'Individual'
    if event_type == 'swimming':
        return 'Team' if swimming_type == 'relay' else 'Individual'
    if event_type in ('football', 'chess', 'swimming_relay'):
        return 'Team'
    return 'Individual'


from .helpers import (
    login_required,
    calculate_event_points,
    get_release_time,
    get_event_start_time,
    is_final_day_released,
    get_event_dates,
    get_configured_start_date,
    clear_event_schedule_cache,
)

# ============= Management routes =============
@core.app.route('/<key>/management/')
@login_required
def management_home(key):
    return render_template('management_home.html', key=key)


def _build_house_points_breakdown():
    houses = _all_houses(core.House.id)
    house_lookup = {
        house['_id']: {
            **house,
            'competition_points': 0,
            'participation_points': house.get('participation_points', 0),
            'total_points': house.get('participation_points', 0),
            'entries': []
        }
        for house in houses
    }

    player_cache = {}
    events = _rows_to_dicts(
        core.Event.query
        .filter(
            (core.Event.manual_1st_player_id.isnot(None)) |
            (core.Event.manual_2nd_player_id.isnot(None)) |
            (core.Event.manual_3rd_player_id.isnot(None))
        )
        .order_by(core.Event.start_time)
        .all()
    )

    for event in events:
        category = event.get('category', 'Individual')

        # Manual final ranking maps (general / football / archery / long jump)
        # may contain equal ranks, so they take precedence over the three
        # legacy podium columns.
        ranking_map = _final_ranking_map_from_event(event)
        if ranking_map:
            for house_id, pos in ranking_map.items():
                if house_id not in house_lookup:
                    continue
                player = _player_by_house(house_id)
                if not player:
                    continue
                points = calculate_event_points(event, pos, house_id)
                house_lookup[house_id]['competition_points'] += points
                house_lookup[house_id]['entries'].append({
                    'type': 'event',
                    'event_id': event['_id'],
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
            if not house_id or house_id not in house_lookup:
                continue

            points = calculate_event_points(event, pos, house_id)
            house_lookup[house_id]['competition_points'] += points
            house_lookup[house_id]['entries'].append({
                'type': 'event',
                'event_id': event['_id'],
                'event_name': event.get('name', 'Unnamed Event'),
                'event_type': event.get('event_type', 'general'),
                'category': category,
                'position': pos,
                'player_name': player.get('name', 'Unknown Player'),
                'points': points,
                'start_time': event.get('start_time'),
                'location': event.get('location', 'TBD')
            })

    ranked_houses = []
    for house in houses:
        row = house_lookup[house['_id']]
        participation_points = row.get('participation_points', 0)
        if participation_points:
            row['entries'].append({
                'type': 'participation',
                'event_name': 'Participation Points',
                'position': 'Manual',
                'player_name': '',
                'points': participation_points,
                'start_time': None,
                'location': 'Management'
            })
        row['total_points'] = row['competition_points'] + participation_points
        row['entries'].sort(
            key=lambda entry: (
                entry['type'] != 'event',
                entry.get('start_time') or '',
                entry.get('event_name') or ''
            )
        )
        ranked_houses.append(row)

    ranked_houses.sort(key=lambda x: (-x['total_points'], x['_id']))
    return ranked_houses

# ============= Event list =============
@core.app.route('/<key>/management/events/', methods=['GET'])
@login_required
def management_events_list(key):
    events = _rows_to_dicts(core.Event.query.order_by(core.Event.start_time.desc()).all())
    events_summary = []
    for event in events:
        winner_name = None
        if event.get('manual_1st_player_id'):
            winner = _player_by_id(event['manual_1st_player_id'])
            if winner:
                winner_name = winner['name']

        events_summary.append({
            '_id': event['_id'],
            'name': event['name'],
            'status': event['status'],
            'start_time': event['start_time'],
            'end_time': event['end_time'],
            'location': event.get('location', 'TBD'),
            'event_type': event.get('event_type', 'general'),
            'gender': event.get('gender'),
            'swimming_type': event.get('swimming_type'),
            'archery_darts_type': event.get('archery_darts_type'),
            'general_type': event.get('general_type'),
            'track_field_type': event.get('track_field_type'),
            'winner': winner_name,
            'qualification': event.get('qualification', None)
        })

    return render_template('management_events_list.html', key=key, events=events_summary)

# ============= Create event =============
@core.app.route('/<key>/management/create-event/', methods=['GET', 'POST'])
@login_required
def management_create_event(key):
    if request.method == 'POST':
        name = request.form['name']
        start_time = _parse_form_datetime(request.form['start_time'])
        end_time = _parse_form_datetime(request.form['end_time'])
        status = int(request.form['status'])
        location = request.form.get('location', 'TBD')
        event_type = request.form['event_type']
        gender = (request.form.get('gender') or 'Mixed').strip()
        if gender not in ('Male', 'Female', 'Mixed'):
            gender = 'Mixed'

        new_event = {
            'name': name,
            'start_time': start_time,
            'end_time': end_time,
            'status': status,
            'location': location,
            'event_type': event_type,
            'gender': gender,
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'created_at': datetime.utcnow()
        }

        # Archery & Darts section
        if event_type == 'archery_darts':
            precision_type = request.form.get('archery_darts_type', 'archery')
            new_event.update({
                'archery_darts_type': precision_type
            })

        # General Bracket section
        elif event_type == 'general':
            general_type = request.form.get('general_type', 'basketball')
            new_event.update({
                'general_type': general_type
            })

        # Track & Field section
        elif event_type == 'track_field':
            track_field_type = request.form.get('track_field_type', '60m')
            new_event.update({
                'track_field_type': track_field_type
            })

        # Swimming section: one event type, with individual/relay as a format.
        elif event_type == 'swimming':
            swimming_type = request.form.get('swimming_type', 'individual')
            if swimming_type not in ('individual', 'relay'):
                swimming_type = 'individual'
            new_event.update({
                'swimming_rounds': 2,
                'swimming_type': swimming_type
            })
        # Legacy separate relay type remains readable after the merge.
        elif event_type == 'swimming_relay':
            new_event.update({
                'swimming_rounds': 2,
                'swimming_type': 'relay'
            })
        # Kayaking section
        elif event_type == 'kayaking':
            new_event.update({
                'kayaking_rounds': 1
            })
        # Football section
        elif event_type == 'football':
            new_event.update({
                'football_rounds': 3
            })

        # Chess: 3 boards per fixture, 12 -> 6 -> 3 -> round robin, draws + tiebreak
        elif event_type == 'chess':
            new_event.update({
                'chess_boards_per_match': 3,
                'chess_rounds': 3,
                'scoring_system': 'board_win',
                'points_distribution': 'win_1_loss_0',
                'tiebreak': 'manual'
            })

        # Eating section
        elif event_type == 'eating':
            new_event.update({
                'eating_rounds': 3,
                'scoring_system': 'total_score',
                'points_distribution': 'total_score',  # One total per house; highest total wins.
                'match_format': 'total_score',
                'rules': {
                    'items_not_revealed_until_competition': True
                }
            })

        # Category defaults to the rulebook band for the chosen sport; the
        # management form can still submit a deliberate override.
        category = (request.form.get('category') or '').strip()
        if not category:
            category = _default_event_category(
                event_type,
                new_event.get('general_type'),
                new_event.get('track_field_type'),
                new_event.get('swimming_type'),
                new_event.get('archery_darts_type'),
            )
        new_event['category'] = category

        _create_event_from_data(new_event)
        if core.Event.query.filter_by(name=name).count() > 1:
            flash('Warning: another event with the same name already exists. Check for a duplicate.', 'info')
        flash('Event created successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))

    return render_template('management_create_event.html', key=key)

# ============= Track & Field (House-Based) =============
def _track_field_time_total(minutes_raw, seconds_raw):
    if minutes_raw == '' and seconds_raw == '':
        return None, None, None
    if minutes_raw == '' or seconds_raw == '':
        raise ValueError('Both minutes and seconds are required.')
    minutes = int(minutes_raw)
    seconds = float(seconds_raw)
    if seconds < 0 or seconds >= 60:
        raise ValueError('Seconds must be between 0 and 59.99.')
    total = minutes * 60 + seconds
    return minutes, seconds, total


def _is_na(value):
    v = (value or '').strip().upper()
    return v in {'NA', 'N/A', 'DNF'}


def _parse_time_with_status(minutes_raw, seconds_raw):
    minutes_raw = (minutes_raw or '').strip()
    seconds_raw = (seconds_raw or '').strip()
    if minutes_raw == '' and seconds_raw == '':
        return None, None, None, 'pending'
    if _is_na(minutes_raw) or _is_na(seconds_raw):
        return None, None, None, 'dnf'
    if minutes_raw == '':
        minutes_raw = '0'
    if seconds_raw == '':
        seconds_raw = '0'
    minutes, seconds, total = _track_field_time_total(minutes_raw, seconds_raw)
    return minutes, seconds, total, 'completed'


def _parse_penalty_seconds(raw):
    """Parse the optional relay run-up-zone penalty (seconds)."""
    raw = (raw or '').strip()
    if raw == '':
        return 0.0
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError('Penalty must be a number of seconds.')
    if value < 0 or value > 60:
        raise ValueError('Penalty must be between 0 and 60 seconds.')
    return value


def _parse_badminton_set_value(raw_value):
    raw_value = (raw_value or '').strip()
    if raw_value == '' or _is_na(raw_value):
        return None
    return int(raw_value)


def _process_badminton_match_submission(match_id, request_form, form_errors):
    set_scores = []
    wins1 = 0
    wins2 = 0
    match_finished = False

    for set_index in range(1, 4):
        raw1 = request_form.get(f'set{set_index}_1_{match_id}', '')
        raw2 = request_form.get(f'set{set_index}_2_{match_id}', '')
        error_key = f'set{set_index}_{match_id}'

        try:
            score1 = _parse_badminton_set_value(raw1)
            score2 = _parse_badminton_set_value(raw2)
        except ValueError:
            form_errors[error_key] = 'Use a number or N/A.'
            continue

        if score1 is None and score2 is None:
            continue
        if score1 is None or score2 is None:
            form_errors[error_key] = 'Both sides are required, or set both to N/A.'
            continue
        if match_finished:
            form_errors[error_key] = 'Match already decided. Leave remaining sets as N/A.'
            continue
        if score1 == score2:
            form_errors[error_key] = 'Badminton sets cannot be tied.'
            continue

        set_scores.append((score1, score2))
        if score1 > score2:
            wins1 += 1
        else:
            wins2 += 1

        if wins1 == 2 or wins2 == 2:
            match_finished = True

    if any(key.endswith(f'_{match_id}') for key in form_errors):
        return None

    if not set_scores:
        return {
            'winner_id': None,
            'status': 'pending',
            'score1': None,
            'score2': None,
            'set_scores': []
        }

    winner_id = None
    status = 'pending'
    if wins1 == 2 or wins2 == 2:
        winner_id = 1 if wins1 > wins2 else 2
        status = 'completed'

    return {
        'winner_id': winner_id,
        'status': status,
        'score1': wins1,
        'score2': wins2,
        'set_scores': set_scores
    }


def _format_track_time(total_seconds):
    if total_seconds is None:
        return ''
    minutes = int(total_seconds // 60)
    seconds = total_seconds - (minutes * 60)
    return f"{minutes}:{seconds:05.2f}"


def _ensure_track_field_heats(event_obj_id, track_field_type=None):
    existing = core.TrackFieldHeat.query.filter_by(event_id=event_obj_id).count()
    if existing > 0:
        return
    if track_field_type == '800m':
        heat_lane_pairs = [(1, lane_num) for lane_num in range(1, 13)]
    else:
        heat_lane_pairs = [(heat_num, lane_num) for heat_num in range(1, 4) for lane_num in range(1, 5)]
    for heat_num, lane_num in heat_lane_pairs:
        core.db.session.add(core.TrackFieldHeat(
            event_id=event_obj_id,
            heat_number=heat_num,
            lane_number=lane_num,
            house_id=None,
            minutes=None,
            seconds=None,
            time_total=None,
            status='pending'
        ))
    core.db.session.commit()


def _track_field_all_times_complete(heats):
    for lane in heats:
        if lane.get('house_id') and lane.get('time_total') is None and lane.get('status') != 'dnf':
            return False
    return True


def _compute_track_field_qualifiers(heats):
    heats_by = {1: [], 2: [], 3: []}
    for lane in heats:
        if not lane.get('house_id'):
            continue
        if lane.get('time_total') is None:
            continue
        heats_by[lane['heat_number']].append(lane)

    heat_winners = []
    winner_ids = set()
    for heat_num in [1, 2, 3]:
        lanes = heats_by.get(heat_num, [])
        if not lanes:
            continue
        winner = min(lanes, key=lambda x: x['time_total'])
        heat_winners.append(winner)
        winner_ids.add(str(winner['_id']))

    remaining = []
    for lanes in heats_by.values():
        for lane in lanes:
            if str(lane['_id']) not in winner_ids:
                remaining.append(lane)

    remaining.sort(key=lambda x: x['time_total'])
    fastest_next = remaining[:3]
    qualifiers = heat_winners + fastest_next
    return heat_winners, fastest_next, qualifiers


def _generate_track_field_finals(event_obj_id, qualifiers):
    for lane_num in range(1, 7):
        house_id = qualifiers[lane_num - 1]['house_id'] if lane_num <= len(qualifiers) else None
        row = _get_or_create(core.TrackFieldFinal, {'event_id': event_obj_id, 'lane_number': lane_num})
        _apply_fields(row, {
            'house_id': house_id,
            'minutes': None,
            'seconds': None,
            'time_total': None,
            'rank': None,
            'status': 'pending'
        })
    core.db.session.commit()


def _track_field_has_finals(track_field_type):
    return track_field_type not in ['800m', 'long_jump']


@core.app.route('/<key>/management/track-field/<string:event_id>/heats/', methods=['GET', 'POST'])
@login_required
def management_track_field_heats(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('track_field_type') == 'long_jump':
        return redirect(url_for('management_track_field_long_jump', key=key, event_id=event_id))

    houses = _all_houses(core.House.id)
    _ensure_track_field_heats(event_obj_id, event.get('track_field_type'))
    # Backfill missing status for older records
    for lane in core.TrackFieldHeat.query.filter_by(event_id=event_obj_id).filter(core.TrackFieldHeat.status.is_(None)).all():
        lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()

    if request.method == 'POST':
        if event.get('track_field_type') == '800m':
            heats = core.TrackFieldHeat.query.filter_by(event_id=event_obj_id).order_by(
                core.TrackFieldHeat.heat_number, core.TrackFieldHeat.lane_number).all()
            used_houses = []
            for index, lane in enumerate(heats, start=1):
                house_id = request.form.get(f'race_lane{index}_house', '')
                if house_id and house_id != 'NA':
                    used_houses.append(house_id)

            if len(set(used_houses)) != len(used_houses):
                flash('Each house can only be used once in the 800m race.', 'error')
                return redirect(request.url)

            for index, lane in enumerate(heats, start=1):
                house_id = request.form.get(f'race_lane{index}_house', '')
                minutes_raw = request.form.get(f'race_lane{index}_min', '')
                seconds_raw = request.form.get(f'race_lane{index}_sec', '')
                penalty_raw = request.form.get(f'race_lane{index}_penalty', '')

                if house_id == 'NA' or house_id == '':
                    lane.house_id = None
                    lane.minutes = None
                    lane.seconds = None
                    lane.time_total = None
                    lane.penalty = 0
                    lane.status = 'pending'
                    continue

                try:
                    minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
                    penalty = _parse_penalty_seconds(penalty_raw)
                except ValueError as e:
                    flash(str(e), 'error')
                    return redirect(request.url)

                lane.house_id = house_id
                lane.minutes = minutes
                lane.seconds = seconds
                lane.penalty = penalty
                lane.time_total = (total + penalty) if total is not None else None
                lane.status = status
            core.db.session.commit()
        else:
            used_houses = []
            for heat_num in range(1, 4):
                for lane_num in range(1, 5):
                    house_id = request.form.get(f'heat{heat_num}_lane{lane_num}_house', '')
                    if house_id and house_id != 'NA':
                        used_houses.append(house_id)

            if len(set(used_houses)) != len(used_houses):
                flash('Each house can only be used once in the heats.', 'error')
                return redirect(request.url)

            for heat_num in range(1, 4):
                for lane_num in range(1, 5):
                    house_id = request.form.get(f'heat{heat_num}_lane{lane_num}_house', '')
                    minutes_raw = request.form.get(f'heat{heat_num}_lane{lane_num}_min', '')
                    seconds_raw = request.form.get(f'heat{heat_num}_lane{lane_num}_sec', '')
                    penalty_raw = request.form.get(f'heat{heat_num}_lane{lane_num}_penalty', '')
                    lane = core.TrackFieldHeat.query.filter_by(
                        event_id=event_obj_id, heat_number=heat_num, lane_number=lane_num).first()
                    if lane is None:
                        continue

                    if house_id == 'NA' or house_id == '':
                        lane.house_id = None
                        lane.minutes = None
                        lane.seconds = None
                        lane.time_total = None
                        lane.penalty = 0
                        lane.status = 'pending'
                        continue

                    try:
                        minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
                        penalty = _parse_penalty_seconds(penalty_raw)
                    except ValueError as e:
                        flash(str(e), 'error')
                        return redirect(request.url)

                    lane.house_id = house_id
                    lane.minutes = minutes
                    lane.seconds = seconds
                    lane.penalty = penalty
                    lane.time_total = (total + penalty) if total is not None else None
                    lane.status = status
            core.db.session.commit()
        flash('Results updated!', 'success')

    heats = _rows_to_dicts(
        core.TrackFieldHeat.query.filter_by(event_id=event_obj_id).order_by(
            core.TrackFieldHeat.heat_number, core.TrackFieldHeat.lane_number).all()
    )
    heats_by = {1: [], 2: [], 3: []}
    for lane in heats:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        heats_by[lane['heat_number']].append(lane)
    race_entries = []
    if event.get('track_field_type') == '800m':
        for index, lane in enumerate(heats, start=1):
            race_entries.append({
                **lane,
                'display_lane_number': index
            })

    heat_winners, fastest_next, qualifiers = _compute_track_field_qualifiers(heats)
    rankings = []
    for lane in sorted([l for l in heats if l.get('time_total') is not None], key=lambda x: x['time_total']):
        rankings.append({
            'house_name': lane.get('house_name', 'N/A'),
            'time_display': _format_track_time(lane.get('time_total'))
        })

    if _track_field_all_times_complete(heats):
        if event.get('track_field_type') == '800m':
            if len(rankings) >= 3:
                top3 = sorted([l for l in heats if l.get('time_total') is not None], key=lambda x: x['time_total'])[:3]
                _apply_house_winners(event_obj_id, top3[0]['house_id'], top3[1]['house_id'], top3[2]['house_id'])
        else:
            if qualifiers:
                finals_count = core.TrackFieldFinal.query.filter_by(event_id=event_obj_id).count()
                if finals_count == 0:
                    _generate_track_field_finals(event_obj_id, qualifiers)

    return render_template('management_track_field_heats.html',
                         key=key,
                         event=event,
                         houses=houses,
                         heats_by=heats_by,
                         race_entries=race_entries,
                         heat_winners=heat_winners,
                         fastest_next=fastest_next,
                         qualifiers=qualifiers,
                         rankings=rankings)


@core.app.route('/<key>/management/track-field/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_track_field_finals(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if not _track_field_has_finals(event.get('track_field_type')):
        flash('This event does not have a finals round.', 'info')
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))

    # Backfill missing status for older records
    for lane in core.TrackFieldFinal.query.filter_by(event_id=event_obj_id).filter(core.TrackFieldFinal.status.is_(None)).all():
        lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()

    if request.method == 'POST':
        for lane_num in range(1, 7):
            lane = core.TrackFieldFinal.query.filter_by(event_id=event_obj_id, lane_number=lane_num).first()
            if not lane or not lane.house_id:
                continue
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')
            penalty_raw = request.form.get(f'lane{lane_num}_penalty', '')
            try:
                minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
                penalty = _parse_penalty_seconds(penalty_raw)
            except ValueError as e:
                flash(str(e), 'error')
                return redirect(request.url)

            lane.minutes = minutes
            lane.seconds = seconds
            lane.penalty = penalty
            lane.time_total = (total + penalty) if total is not None else None
            lane.status = status
        core.db.session.commit()

        flash('Finals updated!', 'success')

    finals = _rows_to_dicts(
        core.TrackFieldFinal.query.filter_by(event_id=event_obj_id).order_by(core.TrackFieldFinal.lane_number).all()
    )
    if not finals:
        flash('Finals have not been generated yet. Complete heats first.', 'info')
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))
    rankings = []
    for lane in finals:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    if finals and all((l.get('time_total') is not None or l.get('status') == 'dnf') for l in finals if l.get('house_id')):
        rankings.sort(key=lambda x: x['time_total'])
        for idx, lane in enumerate(rankings, start=1):
            row = core.db.session.get(core.TrackFieldFinal, lane['_id'])
            if row:
                row.rank = idx
        core.db.session.commit()
        if len(rankings) >= 3:
            _apply_house_winners(event_obj_id, rankings[0]['house_id'], rankings[1]['house_id'], rankings[2]['house_id'])

    return render_template('management_track_field_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         rankings=rankings)


@core.app.route('/<key>/management/track-field/<string:event_id>/long-jump/', methods=['GET', 'POST'])
@login_required
def management_track_field_long_jump(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('track_field_type') != 'long_jump':
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))

    houses = _all_houses(core.House.id)
    for house in houses:
        _get_or_create(core.TrackFieldLongJump, {'event_id': event_obj_id, 'house_id': house['_id']})
    core.db.session.commit()

    results, ranked = _long_jump_results_and_ranked(event_obj_id)

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            candidates = _long_jump_candidates(ranked)
            valid_ids = [row['house_id'] for row in candidates]
            ranking_map = _parse_final_ranking_form(request.form, valid_ids)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_track_field_long_jump', key=key, event_id=event_id))

        for house in houses:
            h_id = house['_id']
            a1_raw = request.form.get(f'{h_id}_attempt1', '')
            a2_raw = request.form.get(f'{h_id}_attempt2', '')
            try:
                attempt1 = round(float(a1_raw), 2) if a1_raw != '' else None
                attempt2 = round(float(a2_raw), 2) if a2_raw != '' else None
            except ValueError:
                flash('Long jump distances must be numbers.', 'error')
                return redirect(request.url)
            best = None
            if attempt1 is not None or attempt2 is not None:
                best = max([a for a in [attempt1, attempt2] if a is not None])

            row = core.TrackFieldLongJump.query.filter_by(event_id=event_obj_id, house_id=h_id).first()
            if row:
                row.attempt1 = attempt1
                row.attempt2 = attempt2
                row.best = best
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        flash('Long jump results updated!', 'success')
        event = _event_by_id(event_id)
        results, ranked = _long_jump_results_and_ranked(event_obj_id)

    all_complete = True
    for row in results:
        if row.get('attempt1') is not None or row.get('attempt2') is not None:
            if row.get('attempt1') is None or row.get('attempt2') is None:
                all_complete = False
                break

    has_tie = (
        all_complete
        and len(ranked) >= 3
        and _long_jump_has_ranking_tie(ranked)
    )
    saved_ranking = _final_ranking_map_from_event(event)
    candidates = _long_jump_candidates(ranked)

    # Unique top three are applied automatically; ties wait for a manual choice.
    if all_complete and len(ranked) >= 3 and not has_tie:
        auto_map = {
            ranked[0]['house_id']: '1st',
            ranked[1]['house_id']: '2nd',
            ranked[2]['house_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_track_field_long_jump.html',
                         key=key,
                         event=event,
                         results=results,
                         ranked=ranked,
                         houses=houses,
                         manual_has_tie=has_tie,
                         manual_finalists=candidates,
                         manual_saved_ranking=saved_ranking)

# ============= Swimming (House-Based) =============
def _ensure_swimming_heats(event_obj_id):
    houses = _all_houses(core.House.id)
    existing = core.SwimmingHeat.query.filter_by(event_id=event_obj_id).order_by(core.SwimmingHeat.lane_number).all()
    if not existing:
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            core.db.session.add(core.SwimmingHeat(
                event_id=event_obj_id,
                lane_number=lane_num,
                house_id=house_id,
                minutes=None,
                seconds=None,
                time_total=None,
                status='pending'
            ))
        core.db.session.commit()
        return

    # Backfill missing house_id with ordered houses
    for lane in existing:
        if lane.house_id is None:
            lane_num = lane.lane_number
            lane.house_id = houses[lane_num - 1]['_id'] if lane_num and lane_num <= len(houses) else None
        if lane.status is None:
            lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()


def _generate_swimming_finals(event_obj_id, qualifiers):
    for lane_num in range(1, 7):
        house_id = qualifiers[lane_num - 1]['house_id'] if lane_num <= len(qualifiers) else None
        row = _get_or_create(core.SwimmingFinal, {'event_id': event_obj_id, 'lane_number': lane_num})
        _apply_fields(row, {
            'house_id': house_id,
            'minutes': None,
            'seconds': None,
            'time_total': None,
            'rank': None,
            'status': 'pending'
        })
    core.db.session.commit()


@core.app.route('/<key>/management/swimming/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_swimming_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') not in ('swimming', 'swimming_relay'):
        flash('This page is only for Swimming events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.id)
    _ensure_swimming_heats(event_obj_id)

    if request.method == 'POST':
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')

            try:
                minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
            except ValueError as e:
                flash(str(e), 'error')
                return redirect(request.url)

            lane = core.SwimmingHeat.query.filter_by(event_id=event_obj_id, lane_number=lane_num).first()
            if lane is None:
                continue
            lane.house_id = house_id
            lane.minutes = minutes
            lane.seconds = seconds
            lane.time_total = total
            lane.status = status
        core.db.session.commit()

        flash('Round 1 updated!', 'success')

    heats = _rows_to_dicts(
        core.SwimmingHeat.query.filter_by(event_id=event_obj_id).order_by(core.SwimmingHeat.lane_number).all()
    )
    for lane in heats:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))

    qualifiers = []
    ranked = sorted([l for l in heats if l.get('time_total') is not None], key=lambda x: x['time_total'])
    qualifiers = ranked[:6]
    finals_count = core.SwimmingFinal.query.filter_by(event_id=event_obj_id).count()
    if finals_count == 0 and len(qualifiers) >= 6:
        _generate_swimming_finals(event_obj_id, qualifiers)

    return render_template('management_swimming_round1.html',
                         key=key,
                         event=event,
                         houses=houses,
                         heats=heats,
                         qualifiers=qualifiers,
                         is_relay=event.get('event_type') == 'swimming_relay'
                         or event.get('swimming_type') == 'relay')


@core.app.route('/<key>/management/swimming/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_swimming_finals(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') not in ('swimming', 'swimming_relay'):
        flash('This page is only for Swimming events', 'error')
        return redirect(url_for('management_events_list', key=key))

    for lane in core.SwimmingFinal.query.filter_by(event_id=event_obj_id).filter(core.SwimmingFinal.status.is_(None)).all():
        lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()

    if request.method == 'POST':
        for lane_num in range(1, 7):
            lane = core.SwimmingFinal.query.filter_by(event_id=event_obj_id, lane_number=lane_num).first()
            if not lane or not lane.house_id:
                continue
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')
            try:
                minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
            except ValueError as e:
                flash(str(e), 'error')
                return redirect(request.url)

            lane.minutes = minutes
            lane.seconds = seconds
            lane.time_total = total
            lane.status = status
        core.db.session.commit()

        flash('Finals updated!', 'success')

    finals = _rows_to_dicts(
        core.SwimmingFinal.query.filter_by(event_id=event_obj_id).order_by(core.SwimmingFinal.lane_number).all()
    )
    if not finals:
        flash('Finals have not been generated yet. Complete round 1 first.', 'info')
        return redirect(url_for('management_swimming_round1', key=key, event_id=event_id))

    rankings = []
    for lane in finals:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    if finals and all((l.get('time_total') is not None or l.get('status') == 'dnf') for l in finals if l.get('house_id')):
        rankings.sort(key=lambda x: x['time_total'])
        for idx, lane in enumerate(rankings, start=1):
            row = core.db.session.get(core.SwimmingFinal, lane['_id'])
            if row:
                row.rank = idx
        core.db.session.commit()
        if len(rankings) >= 3:
            _apply_house_winners(event_obj_id, rankings[0]['house_id'], rankings[1]['house_id'], rankings[2]['house_id'])

    return render_template('management_swimming_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         rankings=rankings,
                         is_relay=event.get('event_type') == 'swimming_relay'
                         or event.get('swimming_type') == 'relay')

# ============= Kayaking (House-Based) =============
def _ensure_kayaking_results(event_obj_id):
    houses = _all_houses(core.House.id)
    existing = core.KayakingResult.query.filter_by(event_id=event_obj_id).order_by(core.KayakingResult.lane_number).all()
    if not existing:
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            core.db.session.add(core.KayakingResult(
                event_id=event_obj_id,
                lane_number=lane_num,
                house_id=house_id,
                minutes=None,
                seconds=None,
                time_total=None,
                rank=None,
                status='pending'
            ))
        core.db.session.commit()
        return

    for lane in existing:
        if lane.house_id is None:
            lane_num = lane.lane_number
            lane.house_id = houses[lane_num - 1]['_id'] if lane_num and lane_num <= len(houses) else None
        if lane.status is None:
            lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()


@core.app.route('/<key>/management/kayaking/<string:event_id>/results/', methods=['GET', 'POST'])
@login_required
def management_kayaking_results(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'kayaking':
        flash('This page is only for Kayaking events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.id)
    _ensure_kayaking_results(event_obj_id)

    if request.method == 'POST':
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            minutes_raw = (request.form.get(f'lane{lane_num}_min', '') or '').strip()
            seconds_raw = (request.form.get(f'lane{lane_num}_sec', '') or '').strip()

            if minutes_raw == '' and seconds_raw == '':
                minutes, seconds, total, status = None, None, None, 'pending'
            elif _is_na(minutes_raw) or _is_na(seconds_raw):
                minutes, seconds, total, status = None, None, None, 'dnf'
            else:
                if minutes_raw == '':
                    minutes_raw = '0'
                if seconds_raw == '':
                    seconds_raw = '0'
                try:
                    minutes, seconds, total = _track_field_time_total(minutes_raw, seconds_raw)
                except ValueError as e:
                    flash(str(e), 'error')
                    return redirect(request.url)
                status = 'completed'

            lane = core.KayakingResult.query.filter_by(event_id=event_obj_id, lane_number=lane_num).first()
            if lane is None:
                continue
            lane.house_id = house_id
            lane.minutes = minutes
            lane.seconds = seconds
            lane.time_total = total
            lane.status = status
        core.db.session.commit()

        flash('Kayaking results updated!', 'success')

    results = _rows_to_dicts(
        core.KayakingResult.query.filter_by(event_id=event_obj_id).order_by(core.KayakingResult.lane_number).all()
    )
    rankings = []
    for lane in results:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    if rankings:
        rankings.sort(key=lambda x: x['time_total'])
        for row in core.KayakingResult.query.filter_by(event_id=event_obj_id).all():
            row.rank = None
        for idx, lane in enumerate(rankings, start=1):
            row = core.db.session.get(core.KayakingResult, lane['_id'])
            if row:
                row.rank = idx
        core.db.session.commit()
        if len(rankings) >= 3:
            _apply_house_winners(event_obj_id, rankings[0]['house_id'], rankings[1]['house_id'], rankings[2]['house_id'])

    return render_template('management_kayaking_results.html',
                         key=key,
                         event=event,
                         results=results,
                         rankings=rankings)

# ============= Football (House-Based) =============
def _football_penalties(match):
    extra = match.get('extra')
    if not isinstance(extra, dict):
        return None, None
    return extra.get('penalty1'), extra.get('penalty2')


def _football_parse_score(raw, default=None):
    raw = (raw or '').strip()
    if raw == '':
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError('Scores must be whole numbers.')
    if value < 0:
        raise ValueError('Scores cannot be negative.')
    return value


def _football_set_penalties(row, penalty1, penalty2):
    extra = dict(row.extra) if isinstance(row.extra, dict) else {}
    if penalty1 is None or penalty2 is None:
        extra.pop('penalty1', None)
        extra.pop('penalty2', None)
    else:
        extra['penalty1'] = penalty1
        extra['penalty2'] = penalty2
    row.extra = extra or None


def _clear_event_final_ranking(event_model):
    """Invalidate a stored manual final ranking after results change."""
    if not event_model:
        return
    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra.pop('final_ranking', None)
    extra.pop('chess_final_ranking', None)
    event_model.extra = extra or None
    event_model.manual_1st_player_id = None
    event_model.manual_2nd_player_id = None
    event_model.manual_3rd_player_id = None
    event_model.status = 0


def _reverse_podium_points(event_obj_id):
    """Clear a completed event's podium; rankings recompute from events."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return
    _clear_event_final_ranking(event_model)


def _football_reset_later_rounds(event_obj_id, from_round):
    """Delete rounds after ``from_round`` and clear their podium points."""
    if from_round <= 2:
        core.FootballRound3Match.query.filter_by(event_id=event_obj_id).delete()
    if from_round <= 1:
        core.FootballRound2Match.query.filter_by(event_id=event_obj_id).delete()
    _reverse_podium_points(event_obj_id)
    core.db.session.commit()


def _generate_football_round2(event_obj_id):
    """Pair the six Round 1 winners: 1v2, 3v4, 5v6."""
    round1 = _rows_to_dicts(
        core.FootballRound1Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound1Match.match_number).all()
    )
    winners = [m.get('winner_id') for m in round1 if m.get('winner_id')]
    if len(winners) != 6:
        return False
    if core.FootballRound2Match.query.filter_by(event_id=event_obj_id).count() != 0:
        return False
    for index in range(0, 6, 2):
        house1 = _house_by_id(winners[index])
        house2 = _house_by_id(winners[index + 1])
        row = core.FootballRound2Match()
        _apply_fields(row, {
            'event_id': event_obj_id,
            'round': 2,
            'match_number': index // 2 + 1,
            'house1_id': winners[index],
            'house2_id': winners[index + 1],
            'house1_name': house1['name'] if house1 else 'N/A',
            'house2_name': house2['name'] if house2 else 'N/A',
            'score1': None,
            'score2': None,
            'winner_id': None,
            'status': 'scheduled'
        })
        core.db.session.add(row)
    core.db.session.commit()
    return True


def _generate_football_round3(event_obj_id):
    round2 = _rows_to_dicts(
        core.FootballRound2Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound2Match.match_number).all()
    )
    winners = []
    for m in round2:
        if m.get('winner_id') and m['winner_id'] not in winners:
            winners.append(m['winner_id'])
    if len(winners) != 3:
        return False
    if core.FootballRound3Match.query.filter_by(event_id=event_obj_id).count() != 0:
        return False
    for idx, (a, b) in enumerate([(0, 1), (0, 2), (1, 2)], start=1):
        house1 = _house_by_id(winners[a])
        house2 = _house_by_id(winners[b])
        row = core.FootballRound3Match()
        _apply_fields(row, {
            'event_id': event_obj_id,
            'round': 3,
            'match_number': idx,
            'house1_id': winners[a],
            'house2_id': winners[b],
            'house1_name': house1['name'] if house1 else 'N/A',
            'house2_name': house2['name'] if house2 else 'N/A',
            'score1': None,
            'score2': None,
            'winner_id': None,
            'status': 'scheduled'
        })
        core.db.session.add(row)
    core.db.session.commit()
    return True


def _football_standings(round3_matches):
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
        # Rulebook Round 3: win 3, draw 1, loss 0, ranked by points.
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

    ranked = list(standings.values())
    for row in ranked:
        house = _house_by_id(row['house_id'])
        row['house_name'] = house['name'] if house else row['house_id']
    ranked.sort(key=lambda x: (-x['points'], -x['diff'], -x['points_for'], x['house_name']))
    return ranked


def _football_decide(row, score1, score2, penalty1, penalty2, allow_draw=False):
    """Return (winner_id, penalty1, penalty2) for one football match."""
    if score1 > score2:
        return row.house1_id, None, None
    if score2 > score1:
        return row.house2_id, None, None
    if allow_draw:
        return None, None, None
    if penalty1 is None or penalty2 is None:
        raise ValueError('A tied knockout match needs a penalty shootout score.')
    if penalty1 == penalty2:
        raise ValueError('Penalty shootout scores cannot be tied.')
    if penalty1 > 99 or penalty2 > 99:
        raise ValueError('Penalty shootout scores must be between 0 and 99.')
    winner = row.house1_id if penalty1 > penalty2 else row.house2_id
    return winner, penalty1, penalty2


@core.app.route('/<key>/management/football/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_football_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.id)
    matches = _rows_to_dicts(
        core.FootballRound1Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound1Match.match_number).all()
    )

    if request.method == 'POST':
        if not matches:
            used = []
            created = []
            for i in range(1, 7):
                house1_id = (request.form.get(f'match{i}_house1') or '').strip()
                house2_id = (request.form.get(f'match{i}_house2') or '').strip()
                if not house1_id or not house2_id:
                    flash(f'Match {i}: select both houses.', 'error')
                    return redirect(request.url)
                used.extend([house1_id, house2_id])
                created.append((i, house1_id, house2_id))
            if len(set(used)) != 12:
                flash('Each of the 12 houses must appear exactly once in Round 1.', 'error')
                return redirect(request.url)
            for i, house1_id, house2_id in created:
                house1 = _house_by_id(house1_id)
                house2 = _house_by_id(house2_id)
                row = core.FootballRound1Match()
                _apply_fields(row, {
                    'event_id': event_obj_id,
                    'round': 1,
                    'match_number': i,
                    'house1_id': house1_id,
                    'house2_id': house2_id,
                    'house1_name': house1['name'] if house1 else 'N/A',
                    'house2_name': house2['name'] if house2 else 'N/A',
                    'score1': None,
                    'score2': None,
                    'winner_id': None,
                    'status': 'scheduled'
                })
                core.db.session.add(row)
            core.db.session.commit()
            flash('Round 1 matchups saved!', 'success')
            return redirect(url_for('management_football_round1', key=key, event_id=event_id))

        parsed = []
        for m in matches:
            match_id = str(m['_id'])
            raw1 = (request.form.get(f'score1_{match_id}', '') or '').strip()
            raw2 = (request.form.get(f'score2_{match_id}', '') or '').strip()
            # A completely untouched match stays pending; a blank box counts as 0.
            if raw1 == '' and raw2 == '':
                continue
            try:
                score1 = _football_parse_score(raw1, default=0)
                score2 = _football_parse_score(raw2, default=0)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)
            penalty1 = penalty2 = None
            if score1 == score2:
                pen_raw1 = (request.form.get(f'pen1_{match_id}', '') or '').strip()
                pen_raw2 = (request.form.get(f'pen2_{match_id}', '') or '').strip()
                if pen_raw1 != '' or pen_raw2 != '':
                    try:
                        penalty1 = _football_parse_score(pen_raw1, default=0)
                        penalty2 = _football_parse_score(pen_raw2, default=0)
                    except ValueError as exc:
                        flash(str(exc), 'error')
                        return redirect(request.url)
            parsed.append((m, score1, score2, penalty1, penalty2))

        for m, score1, score2, penalty1, penalty2 in parsed:
            row = core.db.session.get(core.FootballRound1Match, int(m['_id']))
            if row is None:
                continue
            try:
                winner_id, penalty1, penalty2 = _football_decide(
                    row, score1, score2, penalty1, penalty2
                )
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            row.score1 = score1
            row.score2 = score2
            row.winner_id = winner_id
            row.status = 'completed'
            _football_set_penalties(row, penalty1, penalty2)
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        if request.form.get('rebuild_later') and core.FootballRound2Match.query.filter_by(
                event_id=event_obj_id).count() > 0:
            _football_reset_later_rounds(event_obj_id, 1)
            flash('Round 2/3 cleared. They will be regenerated from the new results.', 'info')

        matches = _rows_to_dicts(
            core.FootballRound1Match.query.filter_by(event_id=event_obj_id)
            .order_by(core.FootballRound1Match.match_number).all()
        )
        if len(matches) == 6 and all(m.get('winner_id') for m in matches):
            if _generate_football_round2(event_obj_id):
                flash('Round 1 completed! Round 2 generated.', 'success')
                return redirect(url_for('management_football_round2', key=key, event_id=event_id))

        flash('Round 1 scores updated!', 'success')
        return redirect(url_for('management_football_round1', key=key, event_id=event_id))

    for m in matches:
        house1 = _house_by_id(m.get('house1_id')) if m.get('house1_id') else None
        house2 = _house_by_id(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = house1['name'] if house1 else 'N/A'
        m['house2_name'] = house2['name'] if house2 else 'N/A'
        m['penalty1'], m['penalty2'] = _football_penalties(m)

    return render_template('management_football_round1.html',
                           key=key,
                           event=event,
                           houses=houses,
                           matches=matches,
                           has_later_rounds=core.FootballRound2Match.query.filter_by(
                               event_id=event_obj_id).count() > 0)


@core.app.route('/<key>/management/football/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_football_round2(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.FootballRound2Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound2Match.match_number).all()
    )

    if request.method == 'POST':
        parsed = []
        for m in matches:
            match_id = str(m['_id'])
            raw1 = (request.form.get(f'score1_{match_id}', '') or '').strip()
            raw2 = (request.form.get(f'score2_{match_id}', '') or '').strip()
            # A completely untouched match stays pending; a blank box counts as 0.
            if raw1 == '' and raw2 == '':
                continue
            try:
                score1 = _football_parse_score(raw1, default=0)
                score2 = _football_parse_score(raw2, default=0)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)
            penalty1 = penalty2 = None
            if score1 == score2:
                pen_raw1 = (request.form.get(f'pen1_{match_id}', '') or '').strip()
                pen_raw2 = (request.form.get(f'pen2_{match_id}', '') or '').strip()
                if pen_raw1 != '' or pen_raw2 != '':
                    try:
                        penalty1 = _football_parse_score(pen_raw1, default=0)
                        penalty2 = _football_parse_score(pen_raw2, default=0)
                    except ValueError as exc:
                        flash(str(exc), 'error')
                        return redirect(request.url)
            parsed.append((m, score1, score2, penalty1, penalty2))

        for m, score1, score2, penalty1, penalty2 in parsed:
            row = core.db.session.get(core.FootballRound2Match, int(m['_id']))
            if row is None:
                continue
            try:
                winner_id, penalty1, penalty2 = _football_decide(
                    row, score1, score2, penalty1, penalty2
                )
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            row.score1 = score1
            row.score2 = score2
            row.winner_id = winner_id
            row.status = 'completed'
            _football_set_penalties(row, penalty1, penalty2)
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        if request.form.get('rebuild_later') and core.FootballRound3Match.query.filter_by(
                event_id=event_obj_id).count() > 0:
            _football_reset_later_rounds(event_obj_id, 2)
            flash('Round 3 cleared. It will be regenerated from the new results.', 'info')

        matches = _rows_to_dicts(
            core.FootballRound2Match.query.filter_by(event_id=event_obj_id)
            .order_by(core.FootballRound2Match.match_number).all()
        )
        if len(matches) == 3 and all(m.get('winner_id') for m in matches):
            if _generate_football_round3(event_obj_id):
                flash('Round 2 completed! Round 3 generated.', 'success')
                return redirect(url_for('management_football_round3', key=key, event_id=event_id))

        flash('Round 2 scores updated!', 'success')
        return redirect(url_for('management_football_round2', key=key, event_id=event_id))

    for m in matches:
        house1 = _house_by_id(m.get('house1_id')) if m.get('house1_id') else None
        house2 = _house_by_id(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = house1['name'] if house1 else 'N/A'
        m['house2_name'] = house2['name'] if house2 else 'N/A'
        m['penalty1'], m['penalty2'] = _football_penalties(m)

    return render_template('management_football_round2.html',
                           key=key,
                           event=event,
                           matches=matches,
                           has_later_rounds=core.FootballRound3Match.query.filter_by(
                               event_id=event_obj_id).count() > 0)


@core.app.route('/<key>/management/football/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_football_round3(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.FootballRound3Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound3Match.match_number).all()
    )

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            standings_for_form = _football_standings(matches)
            valid_ids = [row['house_id'] for row in standings_for_form]
            ranking_map = _parse_final_ranking_form(request.form, valid_ids)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_football_round3', key=key, event_id=event_id))

        parsed = []
        for m in matches:
            match_id = str(m['_id'])
            raw1 = (request.form.get(f'score1_{match_id}', '') or '').strip()
            raw2 = (request.form.get(f'score2_{match_id}', '') or '').strip()
            # A completely untouched match stays pending; a blank box counts as 0.
            if raw1 == '' and raw2 == '':
                continue
            try:
                score1 = _football_parse_score(raw1, default=0)
                score2 = _football_parse_score(raw2, default=0)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)
            parsed.append((m, score1, score2))

        for m, score1, score2 in parsed:
            row = core.db.session.get(core.FootballRound3Match, int(m['_id']))
            if row is None:
                continue
            row.score1 = score1
            row.score2 = score2
            row.winner_id = None
            if score1 > score2:
                row.winner_id = row.house1_id
            elif score2 > score1:
                row.winner_id = row.house2_id
            row.status = 'completed'
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        matches = _rows_to_dicts(
            core.FootballRound3Match.query.filter_by(event_id=event_obj_id)
            .order_by(core.FootballRound3Match.match_number).all()
        )
        standings = _football_standings(matches)
        if len(standings) >= 3 and all(m.get('score1') is not None and m.get('score2') is not None
                                       for m in matches):
            if _football_has_ranking_tie(standings):
                flash('Round 3 complete. Some Houses are tied; please choose the final ranking manually.', 'info')
            else:
                auto_map = {
                    standings[0]['house_id']: '1st',
                    standings[1]['house_id']: '2nd',
                    standings[2]['house_id']: '3rd',
                }
                _apply_final_ranking(event_obj_id, auto_map)
                flash('Round 3 completed! Final ranking and House points updated.', 'success')
        else:
            flash('Round 3 scores updated!', 'success')
        return redirect(url_for('management_football_round3', key=key, event_id=event_id))

    for m in matches:
        house1 = _house_by_id(m.get('house1_id')) if m.get('house1_id') else None
        house2 = _house_by_id(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = house1['name'] if house1 else 'N/A'
        m['house2_name'] = house2['name'] if house2 else 'N/A'

    standings = _football_standings(matches)
    all_completed = (
        len(matches) >= 3
        and all(m.get('score1') is not None and m.get('score2') is not None for m in matches)
    )
    has_tie = (
        all_completed
        and len(standings) >= 3
        and _football_has_ranking_tie(standings)
    )
    saved_ranking = _final_ranking_map_from_event(event)

    # Unique standings are applied automatically; ties wait for a manual choice.
    if all_completed and len(standings) >= 3 and not has_tie:
        auto_map = {
            standings[0]['house_id']: '1st',
            standings[1]['house_id']: '2nd',
            standings[2]['house_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_football_round3.html',
                           key=key,
                           event=event,
                           matches=matches,
                           standings=standings,
                           manual_has_tie=has_tie,
                           manual_finalists=standings,
                           manual_saved_ranking=saved_ranking)

# ============= Edit event =============
@core.app.route('/<key>/management/matches/edit/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def edit_match(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    event = _event_by_id(event_id) if event_obj_id is not None else None

    if not event:
        flash('Match not found!', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        if 'delete' in request.form:
            # Chess may have equal ranks, so reverse points from the saved rank map.
            event_model = core.db.session.get(core.Event, event_obj_id)

            # Chess boards are linked through chess_matches, so delete the children first.
            chess_match_ids = [
                match.id
                for match in core.ChessMatch.query.filter_by(event_id=event_obj_id).all()
            ]
            if chess_match_ids:
                core.ChessBoard.query.filter(
                    core.ChessBoard.match_id.in_(chess_match_ids)
                ).delete(synchronize_session=False)

            related_models = [
                core.GeneralMatch, core.ChessMatch,
                core.ArcheryDartsQualifying, core.ArcheryDartsFinal,
                core.TrackFieldHeat, core.TrackFieldFinal, core.TrackFieldLongJump,
                core.SwimmingHeat, core.SwimmingFinal, core.KayakingResult,
                core.EatingRound, core.FootballRound1Match, core.FootballRound2Match,
                core.FootballRound3Match
            ]
            for model in related_models:
                model.query.filter_by(event_id=event_obj_id).delete()

            if event_model:
                core.db.session.delete(event_model)
            core.db.session.commit()

            flash('Event deleted successfully!', 'success')
            return redirect(url_for('management_events_list', key=key))

        name = request.form.get('name', '').strip()
        start_time_raw = request.form.get('start_time', '').strip()
        end_time_raw = request.form.get('end_time', '').strip()
        status = request.form.get('status')
        category = request.form.get('category')
        gender = request.form.get('gender') or 'Mixed'
        if gender not in ('Male', 'Female', 'Mixed'):
            gender = 'Mixed'
        location = request.form.get('location', 'TBD').strip()

        if not all([name, start_time_raw, end_time_raw, status, category]):
            flash('Please fill in all required fields', 'error')
            return redirect(request.url)

        event_model = core.db.session.get(core.Event, event_obj_id)
        event_model.name = name
        event_model.start_time = _parse_form_datetime(start_time_raw)
        event_model.end_time = _parse_form_datetime(end_time_raw)
        event_model.status = int(status)
        event_model.category = category
        event_model.gender = gender
        event_model.location = location
        core.db.session.commit()
        flash('Match updated successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))

    if event.get('start_time'):
        event['start_time_display'] = _format_form_datetime(event['start_time'])
    if event.get('end_time'):
        event['end_time_display'] = _format_form_datetime(event['end_time'])

    return render_template('edit_match.html', event=event, key=key)


# ============= Emergency repair route =============
@core.app.route('/<key>/management/fix-event-type/<string:event_id>/')
@login_required
def fix_event_type(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Error: invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    try:
        event = core.db.session.get(core.Event, event_obj_id)
        if event is None:
            flash('Event not found', 'error')
            return redirect(url_for('management_events_list', key=key))
        changed = (
            event.event_type != 'archery_darts'
            or event.archery_darts_type != 'archery'
            or event.name != 'Archery & Darts (Archery)'
        )
        event.event_type = 'archery_darts'
        event.archery_darts_type = 'archery'
        event.name = 'Archery & Darts (Archery)'
        core.db.session.commit()
        flash('✅ Event fixed to Archery & Darts (Archery)!' if changed else 'No changes needed',
              'success' if changed else 'info')
        return redirect(url_for('management_events_list', key=key))
    except Exception as e:
        core.db.session.rollback()
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('management_events_list', key=key))

# ============= Winner submission =============
@core.app.route('/<key>/management/matches/all/<string:event_id>/win/', methods=['GET', 'POST'])
@login_required
def management_save_winner(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') == 'eating':
        flash('Food eating winners are calculated automatically from the final rankings upload.', 'info')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    if request.method == 'POST':
        first = request.form.get('first_place', '')
        second = request.form.get('second_place', '')
        third = request.form.get('third_place', '')

        if not all([first, second, third]):
            flash('Please fill in all three places', 'error')
            return redirect(request.url)

        p1 = _player_by_name(first)
        p2 = _player_by_name(second)
        p3 = _player_by_name(third)

        if p1 and p2 and p3:
            event_model = core.db.session.get(core.Event, event_obj_id)
            event_model.manual_1st_player_id = p1['_id']
            event_model.manual_2nd_player_id = p2['_id']
            event_model.manual_3rd_player_id = p3['_id']
            event_model.status = 2

            core.db.session.commit()
            flash('Winners updated!', 'success')
        else:
            missing = []
            if not p1: missing.append(first)
            if not p2: missing.append(second)
            if not p3: missing.append(third)
            flash(f'Players not found: {", ".join(missing)}', 'error')

        return redirect(url_for('management_events_list', key=key))

    return render_template('management_commit_winner.html', key=key, event=event)

# ============= House rankings =============
@core.app.route('/<key>/management/house_rankings/', methods=['GET', 'POST'])
@login_required
def house_rankings(key):
    if request.method == 'POST':
        house_id = request.form['house_id']
        points = request.form.get('participation_points', '0')
        try:
            points = int(points) if points.strip() else 0
        except:
            points = 0

        house = core.db.session.get(core.House, house_id)
        if house:
            house.participation_points = points
            core.db.session.commit()
        flash('Participation points updated!', 'success')
        return redirect(url_for('house_rankings', key=key))

    houses = _all_houses(core.House.id)
    final_day_released = is_final_day_released()

    if final_day_released:
        public_status = "Public view: full totals (Day 1–6 + participation)."
    else:
        public_status = "Public view: Day 1–5 competition points only (participation hidden)."

    ranked_houses = _build_house_points_breakdown()
    breakdown_map = {row['_id']: row for row in ranked_houses}
    for h in houses:
        row = breakdown_map.get(h['_id'])
        if not row:
            continue
        h['points'] = row['competition_points']
        h['total_points'] = row['total_points']
        h['participation_points'] = row['participation_points']
    houses.sort(key=lambda x: (-x['total_points'], x['_id']))

    return render_template('management_house_rankings.html', key=key, houses=houses, public_status=public_status)


@core.app.route('/<key>/management/house-points-breakdown/')
@login_required
def management_house_points_breakdown(key):
    houses = _build_house_points_breakdown()
    grand_total = sum(h['total_points'] for h in houses)
    competition_total = sum(h['competition_points'] for h in houses)
    participation_total = sum(h['participation_points'] for h in houses)

    return render_template(
        'management_house_points_breakdown.html',
        key=key,
        houses=houses,
        grand_total=grand_total,
        competition_total=competition_total,
        participation_total=participation_total
    )

# ============= Release-time settings =============
def _save_setting(key, value):
    """Insert or update a key/value row in the settings table (caller commits)."""
    setting = core.db.session.get(core.Setting, key)
    if setting is None:
        core.db.session.add(core.Setting(key=key, value=value))
    else:
        setting.value = value


@core.app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    if request.method == 'POST':
        new_time = request.form['release_time'].replace('T', ' ') + ':00'
        start_date_raw = (request.form.get('event_start_date') or '').strip()
        start_time_raw = (request.form.get('event_start_time') or '').strip()

        try:
            parsed_release = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            flash('Invalid release date/time; expected YYYY-MM-DD HH:MM.', 'error')
            return redirect(url_for('management_release_time', key=key))

        parsed_start = None
        if start_date_raw:
            try:
                parsed_start = datetime.strptime(start_date_raw, '%Y-%m-%d')
            except ValueError:
                flash('Invalid Day 1 date; expected YYYY-MM-DD.', 'error')
                return redirect(url_for('management_release_time', key=key))

        parsed_start_time = '15:00'
        if start_time_raw:
            try:
                datetime.strptime(start_time_raw, '%H:%M')
            except ValueError:
                flash('Invalid opening time; expected HH:MM.', 'error')
                return redirect(url_for('management_release_time', key=key))
            parsed_start_time = start_time_raw

        core.RELEASE_TIME = parsed_release
        _save_setting('release_time', parsed_release.strftime('%Y-%m-%d %H:%M:%S'))
        _save_setting('event_start_time', parsed_start_time)
        if parsed_start is not None:
            _save_setting('event_start_date', parsed_start.strftime('%Y-%m-%d'))
        else:
            # An empty Day 1 field clears the override and restores the built-in default.
            existing = core.db.session.get(core.Setting, 'event_start_date')
            if existing is not None:
                core.db.session.delete(existing)
        core.db.session.commit()

        # Do not mutate core.EVENT_DATES: it is the built-in fallback used by get_event_dates().
        clear_event_schedule_cache()
        flash('Schedule settings updated!', 'success')
        return redirect(url_for('management_release_time', key=key))

    release_time = get_release_time()
    start_time = get_event_start_time()
    schedule = get_event_dates()
    return render_template('management_release_time.html',
                         key=key,
                         current_time=release_time.strftime('%Y-%m-%d %H:%M:%S'),
                         now=datetime.now(),
                         release_time=release_time,
                         start_date=schedule['day1'],
                         start_time=start_time,
                         final_day=schedule['day6'],
                         schedule=schedule,
                         start_from_setting=get_configured_start_date() is not None)

# ============= House-Based Winners Helper =============
FINAL_RANKING_KEY = 'final_ranking'
FINAL_POSITION_ORDER = ('1st', '2nd', '3rd')
FINAL_POSITIONS = {'1': '1st', '2': '2nd', '3': '3rd'}


def _final_ranking_map_from_event(event):
    """Return the manual final ranking map stored in an event, e.g. {house_id: '1st'}."""
    stored = event.get(FINAL_RANKING_KEY) if isinstance(event, dict) else None
    if isinstance(stored, dict):
        return {
            house_id: position
            for house_id, position in stored.items()
            if position in FINAL_POSITION_ORDER
        }
    return {}


def _parse_final_ranking_form(form, valid_house_ids):
    """Read rank_<house_id> fields; equal ranks are allowed. Returns None when incomplete."""
    ranking_map = {}
    for house_id in valid_house_ids:
        raw_rank = (form.get(f'rank_{house_id}') or '').strip()
        if raw_rank not in FINAL_POSITIONS:
            return None
        ranking_map[house_id] = FINAL_POSITIONS[raw_rank]
    return ranking_map


def _apply_final_ranking(event_obj_id, ranking_map):
    """Store a manual final ranking; House points are derived from this map."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model or not ranking_map:
        return False

    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra[FINAL_RANKING_KEY] = dict(ranking_map)
    event_model.extra = extra
    event_model.status = 2

    # Legacy podium columns drive the event-list winner label and the public
    # "scored events" filter. Equal ranks may leave one or two columns empty.
    for position, column in (
        ('1st', 'manual_1st_player_id'),
        ('2nd', 'manual_2nd_player_id'),
        ('3rd', 'manual_3rd_player_id'),
    ):
        house_id = next(
            (house for house, rank in ranking_map.items() if rank == position),
            None
        )
        player = _player_by_house(house_id) if house_id else None
        setattr(event_model, column, player['_id'] if player else None)

    core.db.session.commit()
    return True


def _adjacent_ranking_keys_tie(keys):
    return any(
        keys[index] == keys[index + 1]
        for index in range(len(keys) - 1)
    )


def _general_rank_key(row, general_type):
    """Stats that decide a general-event round-robin rank, excluding the name fallback."""
    if general_type == 'dodgeball':
        return (row.get('wins', 0), row.get('survivors', 0))
    if general_type == 'badminton':
        return (row.get('wins', 0), row.get('points_for', 0))
    return (row.get('wins', 0), row.get('diff', 0), row.get('points_for', 0))


def _general_has_ranking_tie(standings, general_type):
    keys = [_general_rank_key(row, general_type) for row in standings]
    return _adjacent_ranking_keys_tie(keys)


def _football_has_ranking_tie(standings):
    keys = [
        (row.get('points', 0), row.get('diff', 0), row.get('points_for', 0))
        for row in standings
    ]
    return _adjacent_ranking_keys_tie(keys)


def _long_jump_candidates(ranked):
    """Top-three candidates, including anyone tied with the third-best distance."""
    if len(ranked) <= 3:
        return list(ranked)
    third_best = ranked[2].get('best')
    return [row for row in ranked if row.get('best') is not None and row.get('best') >= third_best]


def _long_jump_has_ranking_tie(ranked):
    if len(ranked) < 3:
        return False
    top_three = ranked[:3]
    if len({row.get('best') for row in top_three}) < len(top_three):
        return True
    return len(ranked) > 3 and ranked[2].get('best') == ranked[3].get('best')


def _long_jump_results_and_ranked(event_obj_id):
    results = _rows_to_dicts(
        core.TrackFieldLongJump.query.filter_by(event_id=event_obj_id)
        .order_by(core.TrackFieldLongJump.house_id).all()
    )
    for row in results:
        house = _house_by_id(row.get('house_id'))
        row['house_name'] = house['name'] if house else row.get('house_id')
    ranked = [row for row in results if row.get('best') is not None]
    ranked.sort(key=lambda row: row['best'], reverse=True)
    for index, row in enumerate(ranked, start=1):
        row['rank'] = index
    return results, ranked


def _archery_has_ranking_tie(finals):
    gold = next((row for row in finals if row.get('round') == 'gold'), None)
    bronze = next((row for row in finals if row.get('round') == 'bronze'), None)
    if not gold or not bronze:
        return False
    if gold.get('status') != 'completed' or bronze.get('status') != 'completed':
        return False
    return (
        gold.get('score1') is not None
        and gold.get('score1') == gold.get('score2')
    ) or (
        bronze.get('score1') is not None
        and bronze.get('score1') == bronze.get('score2')
    )


def _archery_finalists(finals):
    """Return the Houses that need a manual rank: both gold finalists, plus
    both bronze finalists when the bronze final is tied, otherwise the bronze winner."""
    gold = next((row for row in finals if row.get('round') == 'gold'), None)
    bronze = next((row for row in finals if row.get('round') == 'bronze'), None)
    if not gold or not bronze:
        return []

    candidates = []
    seen = set()

    def add(house_id, house_name):
        if not house_id or house_id in seen:
            return
        seen.add(house_id)
        candidates.append({
            'house_id': house_id,
            'house_name': house_name or house_id,
        })

    add(gold.get('house1_id'), gold.get('house1_name'))
    add(gold.get('house2_id'), gold.get('house2_name'))

    bronze_tied = (
        bronze.get('status') == 'completed'
        and bronze.get('score1') is not None
        and bronze.get('score1') == bronze.get('score2')
    )
    if bronze_tied:
        add(bronze.get('house1_id'), bronze.get('house1_name'))
        add(bronze.get('house2_id'), bronze.get('house2_name'))
    else:
        winner_id = bronze.get('winner_id')
        if winner_id == bronze.get('house1_id'):
            add(winner_id, bronze.get('house1_name'))
        elif winner_id == bronze.get('house2_id'):
            add(winner_id, bronze.get('house2_name'))

    return candidates


def _apply_house_winners(event_obj_id, first_house_id, second_house_id, third_house_id):
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return False

    house_to_player = {}
    for house_id in [first_house_id, second_house_id, third_house_id]:
        if not house_id:
            house_to_player[house_id] = None
            continue
        house_to_player[house_id] = _player_by_house(house_id)

    p1 = house_to_player.get(first_house_id)
    p2 = house_to_player.get(second_house_id)
    p3 = house_to_player.get(third_house_id)

    if not (p1 and p2 and p3):
        return False

    event_model.manual_1st_player_id = p1['_id']
    event_model.manual_2nd_player_id = p2['_id']
    event_model.manual_3rd_player_id = p3['_id']
    event_model.status = 2

    core.db.session.commit()
    return True


@core.app.route('/<key>/management/archery-darts/<string:event_id>/qualifying/', methods=['GET', 'POST'])
@login_required
def management_archery_darts_qualifying(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'archery_darts':
        flash('This page is only for Archery & Darts events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.name)

    if request.method == 'POST':
        for house in houses:
            score_key = f"score_{house['_id']}"
            score_raw = request.form.get(score_key, '')
            if score_raw.strip() == '':
                continue
            row = _get_or_create(core.ArcheryDartsQualifying, {'event_id': event_obj_id, 'house_id': house['_id']})
            if _is_na(score_raw):
                _apply_fields(row, {
                    'score': None,
                    'status': 'dnf',
                    'qualified': False,
                    'rank': None,
                    'house_name': house['name']
                })
                continue
            score = int(score_raw)
            _apply_fields(row, {
                'score': score,
                'status': 'completed',
                'house_name': house['name']
            })
        core.db.session.flush()

        qualifiers = _rows_to_dicts(core.ArcheryDartsQualifying.query.filter(
            core.ArcheryDartsQualifying.event_id == event_obj_id,
            core.ArcheryDartsQualifying.score.isnot(None),
            core.ArcheryDartsQualifying.status != 'dnf'
        ).all())
        qualifiers.sort(key=lambda x: x['score'], reverse=True)

        # Reset ranks/qualification, then apply top 4
        for q in core.ArcheryDartsQualifying.query.filter_by(event_id=event_obj_id).all():
            q.rank = None
            _apply_fields(q, {'qualified': False})
        for idx, q in enumerate(qualifiers):
            row = core.db.session.get(core.ArcheryDartsQualifying, q['_id'])
            if row:
                row.rank = idx + 1
                _apply_fields(row, {'qualified': idx < 4})
        core.db.session.commit()

        if len(qualifiers) >= 4:
            top4 = qualifiers[:4]
            # match_number is NOT NULL; assign it explicitly in the same order as round.
            finals_matches = [
                {
                    'event_id': event_obj_id,
                    'match_number': 1,
                    'round': 'semi1',
                    'house1_id': top4[0]['house_id'],
                    'house1_name': top4[0]['house_name'],
                    'house2_id': top4[3]['house_id'],
                    'house2_name': top4[3]['house_name'],
                    'score1': 0,
                    'score2': 0,
                    'winner_id': None,
                    'status': 'scheduled'
                },
                {
                    'event_id': event_obj_id,
                    'match_number': 2,
                    'round': 'semi2',
                    'house1_id': top4[1]['house_id'],
                    'house1_name': top4[1]['house_name'],
                    'house2_id': top4[2]['house_id'],
                    'house2_name': top4[2]['house_name'],
                    'score1': 0,
                    'score2': 0,
                    'winner_id': None,
                    'status': 'scheduled'
                },
                {
                    'event_id': event_obj_id,
                    'match_number': 3,
                    'round': 'bronze',
                    'house1_id': None,
                    'house1_name': 'TBD',
                    'house2_id': None,
                    'house2_name': 'TBD',
                    'score1': 0,
                    'score2': 0,
                    'winner_id': None,
                    'status': 'scheduled'
                },
                {
                    'event_id': event_obj_id,
                    'match_number': 4,
                    'round': 'gold',
                    'house1_id': None,
                    'house1_name': 'TBD',
                    'house2_id': None,
                    'house2_name': 'TBD',
                    'score1': 0,
                    'score2': 0,
                    'winner_id': None,
                    'status': 'scheduled'
                }
            ]
            core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id).delete()
            for data in finals_matches:
                row = core.ArcheryDartsFinal()
                _apply_fields(row, data)
                core.db.session.add(row)
            core.db.session.commit()

        flash('Qualifying scores recorded!', 'success')
        return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

    scores = _rows_to_dicts(core.ArcheryDartsQualifying.query.filter_by(event_id=event_obj_id).all())
    scores_map = {s['house_id']: s for s in scores}
    scores_list = []
    for s in scores:
        s['rank_sort'] = s.get('rank') if s.get('rank') is not None else 999
        scores_list.append(s)

    return render_template('management_archery_darts_qualifying.html',
                         key=key,
                         event=event,
                         houses=houses,
                         scores=scores_map,
                         scores_list=scores_list)


@core.app.route('/<key>/management/archery-darts/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_archery_darts_finals(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'archery_darts':
        flash('This page is only for Archery & Darts events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            finals_for_form = _rows_to_dicts(
                core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id).all()
            )
            candidates = _archery_finalists(finals_for_form)
            valid_ids = [row['house_id'] for row in candidates]
            ranking_map = _parse_final_ranking_form(request.form, valid_ids)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))

        match = core.db.session.get(core.ArcheryDartsFinal, int(match_id)) if match_id else None
        if match:
            if event.get('archery_darts_type') == 'darts':
                if score1 < 0 or score2 < 0 or score1 > 301 or score2 > 301:
                    flash('Scores must be between 0 and 301 (exact zero to win).', 'error')
                    return redirect(request.url)
                if score1 == 0 and score2 == 0:
                    flash('Scores cannot both be 0.', 'error')
                    return redirect(request.url)
                if not ((score1 == 0 and score2 > 0) or (score2 == 0 and score1 > 0)):
                    flash('Finals require one side to reach exactly 0. No winner recorded.', 'error')
                    return redirect(request.url)
            else:
                if score1 == score2:
                    if match.round in ('semi1', 'semi2'):
                        flash('Semi-finals need a winner; a tied set score is only possible in the gold/bronze final.', 'error')
                        return redirect(request.url)
                    if score1 <= 0:
                        flash('Set scores must be positive.', 'error')
                        return redirect(request.url)

            if event.get('archery_darts_type') == 'darts':
                winner_id = match.house1_id if score1 == 0 else match.house2_id
            elif score1 == score2:
                # The rulebook has no sixth set / extra arrow for a 5-5 final.
                winner_id = None
            else:
                winner_id = match.house1_id if score1 > score2 else match.house2_id

            match.score1 = score1
            match.score2 = score2
            match.winner_id = winner_id
            match.status = 'completed'

            if match.round in ['semi1', 'semi2']:
                winner_name = match.house1_name if winner_id == match.house1_id else match.house2_name
                loser_id = match.house2_id if winner_id == match.house1_id else match.house1_id
                loser_name = match.house2_name if winner_id == match.house1_id else match.house1_name

                gold = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='gold').first()
                bronze = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='bronze').first()
                # A changed semi-final invalidates the old final scores/winner.
                for final_match in (gold, bronze):
                    if final_match:
                        final_match.winner_id = None
                        final_match.score1 = None
                        final_match.score2 = None
                if match.round == 'semi1':
                    if gold:
                        gold.house1_id = winner_id
                        gold.house1_name = winner_name
                        gold.status = 'scheduled'
                    if bronze:
                        bronze.house1_id = loser_id
                        bronze.house1_name = loser_name
                        bronze.status = 'scheduled'
                else:
                    if gold:
                        gold.house2_id = winner_id
                        gold.house2_name = winner_name
                        gold.status = 'scheduled'
                    if bronze:
                        bronze.house2_id = loser_id
                        bronze.house2_name = loser_name
                        bronze.status = 'scheduled'
            core.db.session.commit()
            _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
            core.db.session.commit()

            gold = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='gold').first()
            bronze = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='bronze').first()

            if gold and bronze and gold.winner_id and bronze.winner_id:
                first_house = gold.winner_id
                second_house = gold.house2_id if first_house == gold.house1_id else gold.house1_id
                third_house = bronze.winner_id
                auto_map = {
                    first_house: '1st',
                    second_house: '2nd',
                    third_house: '3rd',
                }
                if _apply_final_ranking(event_obj_id, auto_map):
                    flash('Finals complete! Final ranking and House points updated.', 'success')
                else:
                    flash('Finals complete, but failed to map houses to players for auto winners.', 'error')
            elif gold and bronze and gold.status == 'completed' and bronze.status == 'completed':
                flash('Finals complete, but a final is tied; please choose the final ranking manually.', 'info')

        flash('Score updated successfully!', 'success')
        return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

    finals = _rows_to_dicts(core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id).all())
    qualifiers = [
        q for q in _rows_to_dicts(core.ArcheryDartsQualifying.query.filter_by(event_id=event_obj_id).all())
        if q.get('qualified')
    ]
    qualifiers.sort(key=lambda x: x.get('rank') or 999)

    gold = next((row for row in finals if row.get('round') == 'gold'), None)
    bronze = next((row for row in finals if row.get('round') == 'bronze'), None)
    has_tie = _archery_has_ranking_tie(finals)
    saved_ranking = _final_ranking_map_from_event(event)
    candidates = _archery_finalists(finals)

    # Unique finals are applied automatically; a 5-5 (or tied bronze final)
    # waits for the manual ranking choice.
    if (
        not has_tie
        and gold and bronze
        and gold.get('winner_id') and bronze.get('winner_id')
    ):
        auto_map = {
            gold['winner_id']: '1st',
            gold['house2_id'] if gold['winner_id'] == gold['house1_id'] else gold['house1_id']: '2nd',
            bronze['winner_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_archery_darts_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         qualifiers=qualifiers,
                         manual_has_tie=has_tie,
                         manual_finalists=candidates,
                         manual_saved_ranking=saved_ranking)


# ============= General Bracket Events =============
def _create_general_match(event_obj_id, round_num, match_number, house1_id, house2_id, house1_name, house2_name):
    match = core.GeneralMatch()
    _apply_fields(match, {
        'event_id': event_obj_id,
        'round': str(round_num),
        'match_number': match_number,
        'house1_id': house1_id,
        'house2_id': house2_id,
        'house1_name': house1_name,
        'house2_name': house2_name,
        'score1': 0,
        'score2': 0,
        'winner_id': None,
        'status': 'scheduled'
    })

    if house1_id and not house2_id:
        match.winner_id = house1_id
        match.status = 'completed'
    elif house2_id and not house1_id:
        match.winner_id = house2_id
        match.status = 'completed'
    elif not house1_id and not house2_id:
        match.status = 'completed'

    core.db.session.add(match)
    return match


def _general_apply_dodgeball_dq(row, match, match_id, form):
    """Apply an optional dodgeball disqualification from the match form.

    Returns True when a house was disqualified (the other house wins).
    """
    dq_house_id = (form.get(f'dq_{match_id}') or '').strip()
    extra = dict(row.extra) if isinstance(row.extra, dict) else {}

    if dq_house_id and dq_house_id in (match.get('house1_id'), match.get('house2_id')):
        other_house_id = (
            match.get('house2_id') if dq_house_id == match.get('house1_id')
            else match.get('house1_id')
        )
        extra['dq_house_id'] = dq_house_id
        row.extra = extra
        row.winner_id = other_house_id
        row.status = 'completed'
        return True

    if 'dq_house_id' in extra:
        extra.pop('dq_house_id', None)
        row.extra = extra or None
    return False


def _generate_general_round2(event_obj_id):
    round1_matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='1'
    ).order_by(core.GeneralMatch.match_number).all())

    winners = []
    for m in round1_matches:
        if m.get('winner_id'):
            winners.append(m['winner_id'])

    core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='2').delete()
    core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').delete()

    for i in range(0, len(winners), 2):
        house1_id = winners[i]
        house2_id = winners[i + 1] if i + 1 < len(winners) else None
        house1 = _house_by_id(house1_id) if house1_id else None
        house2 = _house_by_id(house2_id) if house2_id else None
        _create_general_match(
            event_obj_id,
            2,
            i // 2 + 1,
            house1_id,
            house2_id,
            house1['name'] if house1 else 'N/A',
            house2['name'] if house2 else 'N/A'
        )

    core.db.session.commit()


def _generate_general_round3(event_obj_id):
    round2_matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='2'
    ).order_by(core.GeneralMatch.match_number).all())

    winners = []
    seen = set()
    for m in round2_matches:
        winner_id = m.get('winner_id')
        if winner_id and winner_id not in seen:
            winners.append(winner_id)
            seen.add(winner_id)

    if len(winners) != 3:
        return False

    core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').delete()

    teams = winners
    pairings = [(0, 1), (0, 2), (1, 2)]
    for idx, (a, b) in enumerate(pairings, start=1):
        house1_id = teams[a]
        house2_id = teams[b]
        house1 = _house_by_id(house1_id)
        house2 = _house_by_id(house2_id)
        _create_general_match(
            event_obj_id,
            3,
            idx,
            house1_id,
            house2_id,
            house1['name'] if house1 else 'N/A',
            house2['name'] if house2 else 'N/A'
        )

    core.db.session.commit()
    return True


def _compute_general_standings(round3_matches, general_type):
    standings = {}
    for match in round3_matches:
        h1 = match.get('house1_id')
        h2 = match.get('house2_id')
        for hid in [h1, h2]:
            if not hid:
                continue
            if hid not in standings:
                standings[hid] = {
                    'house_id': hid,
                    'wins': 0,
                    'losses': 0,
                    'points_for': 0,
                    'points_against': 0,
                    'survivors': 0
                }

        if match.get('status') != 'completed':
            continue

        score1 = match.get('score1', 0)
        score2 = match.get('score2', 0)
        if general_type == 'badminton':
            # score1/score2 are games won; the rulebook tiebreak compares rally points.
            points1 = points2 = 0
            for set_score in match.get('set_scores') or []:
                try:
                    points1 += int(set_score[0] or 0)
                    points2 += int(set_score[1] or 0)
                except (TypeError, ValueError, IndexError):
                    continue
        else:
            points1, points2 = score1, score2
        if h1:
            standings[h1]['points_for'] += points1
            standings[h1]['points_against'] += points2
        if h2:
            standings[h2]['points_for'] += points2
            standings[h2]['points_against'] += points1

        if match.get('winner_id') == h1:
            standings[h1]['wins'] += 1
            if h2:
                standings[h2]['losses'] += 1
            if general_type == 'dodgeball':
                standings[h1]['survivors'] += match.get('left1', 0) or 0
        elif match.get('winner_id') == h2:
            standings[h2]['wins'] += 1
            if h1:
                standings[h1]['losses'] += 1
            if general_type == 'dodgeball':
                standings[h2]['survivors'] += match.get('left2', 0) or 0

    ranked = list(standings.values())
    for row in ranked:
        row['diff'] = row['points_for'] - row['points_against']
        house = _house_by_id(row['house_id'])
        row['house_name'] = house['name'] if house else row['house_id']

    if general_type == 'dodgeball':
        ranked.sort(key=lambda x: (x['wins'], x['survivors'], x['house_name']), reverse=True)
    elif general_type == 'badminton':
        # Rulebook: games won first, then rally points.
        ranked.sort(key=lambda x: (x['wins'], x['points_for'], x['house_name']), reverse=True)
    elif general_type == 'tennis':
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    else:
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    return ranked


@core.app.route('/<key>/management/general/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_general_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.name)
    matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='1'
    ).order_by(core.GeneralMatch.match_number).all())

    if request.method == 'POST':
        if not matches:
            for i in range(1, 7):
                house1_id = request.form.get(f'match{i}_house1') or None
                house2_id = request.form.get(f'match{i}_house2') or None
                house1 = _house_by_id(house1_id) if house1_id else None
                house2 = _house_by_id(house2_id) if house2_id else None
                _create_general_match(
                    event_obj_id,
                    1,
                    i,
                    house1_id,
                    house2_id,
                    house1['name'] if house1 else 'N/A',
                    house2['name'] if house2 else 'N/A'
                )
            core.db.session.commit()
            flash('Round 1 matchups created!', 'success')
            return redirect(url_for('management_general_round1', key=key, event_id=event_id))

        # Update scores or winners
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            row = core.db.session.get(core.GeneralMatch, int(match_id))
            if row is None:
                continue
            if winner_only:
                if event.get('general_type') == 'dodgeball' and _general_apply_dodgeball_dq(
                        row, match, match_id, request.form):
                    continue
                winner_id = request.form.get(f'winner_{match_id}')
                if not winner_id:
                    continue
                row.winner_id = winner_id
                row.status = 'completed'
            else:
                if event.get('general_type') == 'badminton':
                    score1_raw = request.form.get(f'score1_{match_id}', '')
                    score2_raw = request.form.get(f'score2_{match_id}', '')
                    if score1_raw == '' or score2_raw == '':
                        continue
                    score1 = int(score1_raw)
                    score2 = int(score2_raw)
                    if score1 == score2:
                        flash('Scores cannot be tied!', 'error')
                        return redirect(request.url)

                    winner_id = match['house1_id'] if score1 > score2 else match['house2_id']
                    row.score1 = score1
                    row.score2 = score2
                    row.winner_id = winner_id
                    row.status = 'completed'
                    continue

                score1_raw = request.form.get(f'score1_{match_id}', '')
                score2_raw = request.form.get(f'score2_{match_id}', '')
                if score1_raw == '' or score2_raw == '':
                    continue
                score1 = int(score1_raw)
                score2 = int(score2_raw)
                if score1 == score2:
                    flash('Scores cannot be tied!', 'error')
                    return redirect(request.url)

                winner_id = match['house1_id'] if score1 > score2 else match['house2_id']
                row.score1 = score1
                row.score2 = score2
                row.winner_id = winner_id
                row.status = 'completed'
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='1').all())
        all_completed = all(m.get('status') == 'completed' for m in matches)
        if all_completed:
            has_r2 = core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='2').count() > 0
            if not has_r2 or request.form.get('rebuild_later'):
                if has_r2:
                    _reverse_podium_points(event_obj_id)
                _generate_general_round2(event_obj_id)
                flash('Round 1 completed! Round 2 generated.', 'success')
                return redirect(url_for('management_general_round2', key=key, event_id=event_id))
            flash('Round 1 scores updated. Round 2/3 kept; tick "rebuild later rounds" to regenerate.', 'info')
            return redirect(url_for('management_general_round1', key=key, event_id=event_id))

        flash('Round 1 scores updated!', 'success')
        return redirect(url_for('management_general_round1', key=key, event_id=event_id))

    return render_template('management_general_round1.html',
                         key=key,
                         event=event,
                         houses=houses,
                         matches=matches,
                         has_later_rounds=core.GeneralMatch.query.filter_by(
                             event_id=event_obj_id, round='2').count() > 0)


@core.app.route('/<key>/management/general/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_general_round2(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='2'
    ).order_by(core.GeneralMatch.match_number).all())

    if request.method == 'POST':
        form_errors = {}
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            row = core.db.session.get(core.GeneralMatch, int(match_id))
            if row is None:
                continue
            if winner_only:
                if event.get('general_type') == 'dodgeball' and _general_apply_dodgeball_dq(
                        row, match, match_id, request.form):
                    continue
                winner_id = request.form.get(f'winner_{match_id}')
                if not winner_id:
                    continue
                row.winner_id = winner_id
                row.status = 'completed'
                continue

            if event.get('general_type') == 'badminton':
                badminton_result = _process_badminton_match_submission(match_id, request.form, form_errors)
                if badminton_result is None:
                    continue
                winner_id = None
                if badminton_result['winner_id'] == 1:
                    winner_id = match['house1_id']
                elif badminton_result['winner_id'] == 2:
                    winner_id = match['house2_id']
                _apply_fields(row, {
                    'winner_id': winner_id,
                    'status': badminton_result['status'],
                    'score1': badminton_result['score1'],
                    'score2': badminton_result['score2'],
                    'set_scores': badminton_result['set_scores']
                })
                continue

            score1_raw = request.form.get(f'score1_{match_id}', '')
            score2_raw = request.form.get(f'score2_{match_id}', '')
            if score1_raw == '' or score2_raw == '':
                continue
            score1 = int(score1_raw)
            score2 = int(score2_raw)
            if score1 == score2:
                flash('Scores cannot be tied!', 'error')
                return redirect(request.url)

            winner_id = match['house1_id'] if score1 > score2 else match['house2_id']
            row.score1 = score1
            row.score2 = score2
            row.winner_id = winner_id
            row.status = 'completed'
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='2').all())
        if form_errors:
            flash('Some badminton matches have errors. Please fix the highlighted fields.', 'error')
            return render_template('management_general_round2.html',
                                 key=key,
                                 event=event,
                                 matches=matches,
                                 form_data=request.form,
                                 form_errors=form_errors,
                                 has_later_rounds=core.GeneralMatch.query.filter_by(
                                     event_id=event_obj_id, round='3').count() > 0)
        all_completed = all(m.get('status') == 'completed' for m in matches)
        if all_completed:
            has_r3 = core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').count() > 0
            if not has_r3 or request.form.get('rebuild_later'):
                if has_r3:
                    _reverse_podium_points(event_obj_id)
                if not _generate_general_round3(event_obj_id):
                    flash('Round 2 completed, but unable to generate Round 3 (need exactly 3 winners).', 'error')
                    return redirect(url_for('management_general_round2', key=key, event_id=event_id))
                flash('Round 2 completed! Round 3 generated.', 'success')
                return redirect(url_for('management_general_round3', key=key, event_id=event_id))
            flash('Round 2 scores updated. Round 3 kept; tick "rebuild later rounds" to regenerate.', 'info')
            return redirect(url_for('management_general_round2', key=key, event_id=event_id))

        flash('Round 2 scores updated!', 'success')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    return render_template('management_general_round2.html',
                         key=key,
                         event=event,
                         matches=matches,
                         form_data={},
                         form_errors={},
                         has_later_rounds=core.GeneralMatch.query.filter_by(
                             event_id=event_obj_id, round='3').count() > 0)


@core.app.route('/<key>/management/general/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_general_round3(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='3'
    ).order_by(core.GeneralMatch.match_number).all())

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            standings_for_form = _compute_general_standings(
                matches, event.get('general_type')
            )
            valid_ids = [row['house_id'] for row in standings_for_form]
            ranking_map = _parse_final_ranking_form(request.form, valid_ids)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_general_round3', key=key, event_id=event_id))

        form_errors = {}
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            row = core.db.session.get(core.GeneralMatch, int(match_id))
            if row is None:
                continue
            if winner_only:
                if event.get('general_type') == 'dodgeball':
                    if _general_apply_dodgeball_dq(row, match, match_id, request.form):
                        row.left1 = 0
                        row.left2 = 0
                        continue
                    left1_raw = request.form.get(f'left1_{match_id}', '')
                    left2_raw = request.form.get(f'left2_{match_id}', '')
                    if left1_raw == '' or left2_raw == '':
                        continue
                    left1 = int(left1_raw)
                    left2 = int(left2_raw)
                    if (left1 == 0 and left2 == 0) or (left1 > 0 and left2 > 0):
                        flash('Dodgeball finals require one side to be 0 (the losing side).', 'error')
                        return redirect(request.url)
                    winner_id = match['house1_id'] if left1 > left2 else match['house2_id']
                    row.winner_id = winner_id
                    row.status = 'completed'
                    row.left1 = left1
                    row.left2 = left2
                else:
                    winner_id = request.form.get(f'winner_{match_id}')
                    if not winner_id:
                        continue
                    row.winner_id = winner_id
                    row.status = 'completed'
            else:
                if event.get('general_type') == 'badminton':
                    badminton_result = _process_badminton_match_submission(match_id, request.form, form_errors)
                    if badminton_result is None:
                        continue
                    winner_id = None
                    if badminton_result['winner_id'] == 1:
                        winner_id = match['house1_id']
                    elif badminton_result['winner_id'] == 2:
                        winner_id = match['house2_id']
                    _apply_fields(row, {
                        'winner_id': winner_id,
                        'status': badminton_result['status'],
                        'score1': badminton_result['score1'],
                        'score2': badminton_result['score2'],
                        'set_scores': badminton_result['set_scores']
                    })
                    continue

                if event.get('general_type') == 'tennis':
                    set_scores = []
                    has_error = False
                    winner_id = None
                    wins1 = 0
                    wins2 = 0
                    finished_at = None
                    valid_scores = {'0', '15', '30', '40', 'Win'}
                    for i in range(1, 8):
                        s1 = request.form.get(f'set{i}_1_{match_id}', '')
                        s2 = request.form.get(f'set{i}_2_{match_id}', '')
                        if s1 == '' and s2 == '':
                            continue
                        if s1 == '' or s2 == '':
                            form_errors[f'set{i}_{match_id}'] = 'Both sides are required.'
                            has_error = True
                            continue
                        if s1 not in valid_scores or s2 not in valid_scores:
                            form_errors[f'set{i}_{match_id}'] = 'Invalid score value.'
                            has_error = True
                            continue
                        if s1 == 'Win' and s2 == 'Win':
                            form_errors[f'set{i}_{match_id}'] = 'Only one side can be Win.'
                            has_error = True
                            continue
                        if s1 != 'Win' and s2 != 'Win':
                            form_errors[f'set{i}_{match_id}'] = 'Each completed set must include one winner.'
                            has_error = True
                            continue
                        if finished_at is not None:
                            form_errors[f'set{i}_{match_id}'] = 'Match already decided. Leave remaining sets blank.'
                            has_error = True
                            continue

                        set_scores.append((s1, s2))
                        if s1 == 'Win':
                            wins1 += 1
                        else:
                            wins2 += 1

                        if wins1 == 4 or wins2 == 4:
                            finished_at = i
                            winner_id = match['house1_id'] if wins1 > wins2 else match['house2_id']

                    if (wins1 > 4 or wins2 > 4) or (winner_id and wins1 == wins2):
                        form_errors[f'match_{match_id}'] = 'Tennis finals must be won by the first side to 4 sets.'
                        has_error = True

                    if has_error:
                        continue

                    if set_scores:
                        row.score1 = wins1
                        row.score2 = wins2
                        row.set_scores = set_scores

                    if winner_id is None:
                        continue
                    row.winner_id = winner_id
                    row.status = 'completed'
                    continue

                score1_raw = request.form.get(f'score1_{match_id}', '')
                score2_raw = request.form.get(f'score2_{match_id}', '')
                if score1_raw == '' or score2_raw == '':
                    continue
                score1 = int(score1_raw)
                score2 = int(score2_raw)
                if score1 == score2:
                    flash('Scores cannot be tied!', 'error')
                    return redirect(request.url)

                winner_id = match['house1_id'] if score1 > score2 else match['house2_id']
                row.score1 = score1
                row.score2 = score2
                row.winner_id = winner_id
                row.status = 'completed'
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        if form_errors:
            matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').all())
            standings = _compute_general_standings(matches, event.get('general_type'))
            if event.get('general_type') == 'badminton':
                flash('Some badminton matches have errors. Please fix the highlighted fields.', 'error')
            else:
                flash('Some tennis games have errors. Please fix the highlighted fields.', 'error')
            return render_template('management_general_round3.html',
                                 key=key,
                                 event=event,
                                 matches=matches,
                                 standings=standings,
                                 form_data=request.form,
                                 form_errors=form_errors,
                                 manual_has_tie=False,
                                 manual_finalists=[],
                                 manual_saved_ranking={})

        matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').all())
        all_completed = all(m.get('status') == 'completed' for m in matches)
        standings = _compute_general_standings(matches, event.get('general_type'))
        if all_completed and len(standings) >= 3:
            if _general_has_ranking_tie(standings, event.get('general_type')):
                flash('Round 3 complete. Some Houses are tied; please choose the final ranking manually.', 'info')
            else:
                auto_map = {
                    standings[0]['house_id']: '1st',
                    standings[1]['house_id']: '2nd',
                    standings[2]['house_id']: '3rd',
                }
                _apply_final_ranking(event_obj_id, auto_map)
                flash('Round 3 completed! Final ranking and House points updated.', 'success')
        else:
            flash('Round 3 scores updated!', 'success')

        return redirect(url_for('management_general_round3', key=key, event_id=event_id))

    standings = _compute_general_standings(matches, event.get('general_type'))
    all_completed = bool(matches) and all(m.get('status') == 'completed' for m in matches)
    has_tie = (
        all_completed
        and len(standings) >= 3
        and _general_has_ranking_tie(standings, event.get('general_type'))
    )
    saved_ranking = _final_ranking_map_from_event(event)

    # Unique standings are applied automatically; ties wait for a manual choice.
    if all_completed and len(standings) >= 3 and not has_tie:
        auto_map = {
            standings[0]['house_id']: '1st',
            standings[1]['house_id']: '2nd',
            standings[2]['house_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_general_round3.html',
                         key=key,
                         event=event,
                         matches=matches,
                         standings=standings,
                         manual_has_tie=has_tie,
                         manual_finalists=standings,
                         manual_saved_ranking=saved_ranking)


# ============= Chess (3 boards per fixture) =============
CHESS_BOARDS_PER_MATCH = 3
CHESS_RESULTS = ('1-0', '0-1', '0.5-0.5')
CHESS_PAIRINGS_ROUND3 = [(0, 1), (0, 2), (1, 2)]


def _ensure_chess_boards(match):
    """Make sure every ChessMatch owns exactly three board rows."""
    existing = {
        board.board_number
        for board in core.ChessBoard.query.filter_by(match_id=match.id).all()
    }
    for number in range(1, CHESS_BOARDS_PER_MATCH + 1):
        if number in existing:
            continue
        core.db.session.add(core.ChessBoard(
            match_id=match.id,
            board_number=number,
            house1_id=match.house1_id,
            house2_id=match.house2_id,
            status='pending'
        ))


def _create_chess_match(event_obj_id, round_num, match_number, house1_id, house2_id):
    house1 = _house_by_id(house1_id) if house1_id else None
    house2 = _house_by_id(house2_id) if house2_id else None
    match = core.ChessMatch()
    _apply_fields(match, {
        'event_id': event_obj_id,
        'round': str(round_num),
        'match_number': match_number,
        'house1_id': house1_id,
        'house2_id': house2_id,
        'house1_name': house1['name'] if house1 else 'N/A',
        'house2_name': house2['name'] if house2 else 'N/A',
        'score1': 0,
        'score2': 0,
        'winner_id': None,
        'status': 'scheduled'
    })

    # A one-sided fixture is a walkover; a fully empty fixture is a dead slot.
    if house1_id and not house2_id:
        match.winner_id = house1_id
        match.status = 'completed'
    elif house2_id and not house1_id:
        match.winner_id = house2_id
        match.status = 'completed'
    elif not house1_id and not house2_id:
        match.status = 'completed'

    core.db.session.add(match)
    core.db.session.flush()
    _ensure_chess_boards(match)
    return match


def _chess_boards_by_match(matches):
    match_ids = [match['_id'] for match in matches]
    boards = {}
    if not match_ids:
        return boards
    rows = core.ChessBoard.query.filter(
        core.ChessBoard.match_id.in_(match_ids)
    ).order_by(core.ChessBoard.match_id, core.ChessBoard.board_number).all()
    for board in _rows_to_dicts(rows):
        boards.setdefault(board['match_id'], []).append(board)
    return boards


def _sync_chess_match_result(match):
    """Recompute score1/score2 and winner from the three board results.

    Board wins are 1 point, draws 0.5. A 1.5-1.5 team result needs a
    head-to-head tiebreak; any board edit clears the stored tiebreak.
    """
    boards = core.ChessBoard.query.filter_by(match_id=match.id).order_by(
        core.ChessBoard.board_number
    ).all()

    # Any board result change invalidates the previous tiebreak attempt.
    extra = dict(match.extra) if isinstance(match.extra, dict) else {}
    if 'chess_tiebreak' in extra:
        extra.pop('chess_tiebreak', None)
        match.extra = extra or None

    if not match.house1_id or not match.house2_id:
        return match.status == 'completed'

    score1 = sum(board.points1 or 0 for board in boards)
    score2 = sum(board.points2 or 0 for board in boards)
    match.score1 = float(score1)
    match.score2 = float(score2)

    finished = (
        len(boards) >= CHESS_BOARDS_PER_MATCH
        and all(board.result in CHESS_RESULTS for board in boards)
    )
    if not finished:
        match.winner_id = None
        match.status = 'pending'
    elif score1 > score2:
        match.winner_id = match.house1_id
        match.status = 'completed'
    elif score2 > score1:
        match.winner_id = match.house2_id
        match.status = 'completed'
    else:
        match.winner_id = None
        match.status = 'tiebreak_pending'
    return match.status == 'completed'


def _save_chess_boards(match, form, form_errors):
    # Editing any board invalidates the saved final ranking for this event.
    _clear_event_final_ranking(core.db.session.get(core.Event, match.event_id))
    boards = core.ChessBoard.query.filter_by(match_id=match.id).order_by(
        core.ChessBoard.board_number
    ).all()
    for board in boards:
        key = f"{match.id}_{board.board_number}"
        result = (form.get(f'result_{key}') or '').strip()

        if result and result not in CHESS_RESULTS:
            form_errors[key] = 'Each board must be 1-0, 0-1 or a 0.5-0.5 draw.'
            continue

        board.result = result or None
        if result == '1-0':
            board.points1 = 1
            board.points2 = 0
            board.status = 'completed'
        elif result == '0-1':
            board.points1 = 0
            board.points2 = 1
            board.status = 'completed'
        elif result == '0.5-0.5':
            board.points1 = 0.5
            board.points2 = 0.5
            board.status = 'completed'
        else:
            board.points1 = None
            board.points2 = None
            board.status = 'pending'

    _sync_chess_match_result(match)


def _record_chess_tiebreak(match, form):
    """Record the single head-to-head tiebreak game for a tied fixture.

    Returns a user-facing message. Raises ValueError for invalid input.
    Only the result is stored: player names are not required. A drawn
    tiebreak keeps the fixture pending and can be overwritten by the next
    attempt (no history is kept, per CORE decision).
    """
    if match.status != 'tiebreak_pending':
        raise ValueError('This fixture does not need a tiebreak.')

    result = (form.get(f'tiebreak_result_{match.id}') or '').strip()
    if result not in CHESS_RESULTS:
        raise ValueError('Tiebreak result must be 1-0, 0-1 or a 0.5-0.5 draw.')

    extra = dict(match.extra) if isinstance(match.extra, dict) else {}
    extra['chess_tiebreak'] = {'result': result}
    match.extra = extra

    if result == '0.5-0.5':
        match.winner_id = None
        match.status = 'tiebreak_pending'
        return 'Tiebreak drawn. Replay it with a new player.'

    match.winner_id = match.house1_id if result == '1-0' else match.house2_id
    match.status = 'completed'
    return 'Tiebreak saved.'


def _delete_chess_rounds(event_obj_id, rounds):
    round_values = [str(value) for value in rounds]
    matches = core.ChessMatch.query.filter(
        core.ChessMatch.event_id == event_obj_id,
        core.ChessMatch.round.in_(round_values)
    ).all()
    match_ids = [match.id for match in matches]
    if not match_ids:
        return
    core.ChessBoard.query.filter(core.ChessBoard.match_id.in_(match_ids)).delete(
        synchronize_session=False
    )
    core.ChessMatch.query.filter(core.ChessMatch.id.in_(match_ids)).delete(
        synchronize_session=False
    )


def _generate_chess_round2(event_obj_id):
    round1_matches = core.ChessMatch.query.filter_by(
        event_id=event_obj_id, round='1'
    ).order_by(core.ChessMatch.match_number).all()
    winners = [match.winner_id for match in round1_matches if match.winner_id]

    if len(winners) != 6:
        return False

    _delete_chess_rounds(event_obj_id, [2, 3])
    for index in range(0, 6, 2):
        _create_chess_match(event_obj_id, 2, index // 2 + 1, winners[index], winners[index + 1])
    core.db.session.commit()
    return True


def _generate_chess_round3(event_obj_id):
    round2_matches = core.ChessMatch.query.filter_by(
        event_id=event_obj_id, round='2'
    ).order_by(core.ChessMatch.match_number).all()

    winners = []
    for match in round2_matches:
        if match.winner_id and match.winner_id not in winners:
            winners.append(match.winner_id)

    if len(winners) != 3:
        return False

    _delete_chess_rounds(event_obj_id, [3])
    for index, (first, second) in enumerate(CHESS_PAIRINGS_ROUND3, start=1):
        _create_chess_match(event_obj_id, 3, index, winners[first], winners[second])
    core.db.session.commit()
    return True


def _chess_standings(event_obj_id):
    """Round-robin standings for display; final ranking stays a manual decision."""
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
        row['suggested_rank'] = index
    return ranked


def _chess_ranking_key(row):
    """Ranking criteria that decide 1st/2nd/3rd. House name is only display ordering."""
    return (
        row['team_wins'],
        row['head_to_head_wins'],
        row['board_diff'],
        row['board_points'],
    )


def _chess_has_ranking_tie(standings):
    keys = [_chess_ranking_key(row) for row in standings]
    return any(
        keys[index] == keys[index + 1]
        for index in range(len(keys) - 1)
    )


CHESS_POSITION_ORDER = ('1st', '2nd', '3rd')
CHESS_POSITIONS = {'1': '1st', '2': '2nd', '3': '3rd'}


def _chess_ranking_map_from_event(event):
    """Normalise stored chess_final_ranking into {house_id: '1st'|'2nd'|'3rd'}."""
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


def _apply_chess_ranking(event_obj_id, ranking_map):
    """Store the chosen final rank; House points are recomputed from events."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return False

    applied = []
    for house_id, position in ranking_map.items():
        player = _player_by_house(house_id)
        if not player:
            core.db.session.rollback()
            return False
        applied.append((house_id, position, player))

    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra['chess_final_ranking'] = ranking_map
    # Reuse the generic final-ranking map so equal ranks (e.g. three 1st)
    # award the same position points instead of being forced into 1/2/3.
    extra[FINAL_RANKING_KEY] = dict(ranking_map)
    event_model.extra = extra
    event_model.status = 2

    # Legacy podium columns are only used for the event list's winner label.
    ordered = sorted(applied, key=lambda item: CHESS_POSITION_ORDER.index(item[1]))
    event_model.manual_1st_player_id = ordered[0][2]['_id'] if len(ordered) > 0 else None
    event_model.manual_2nd_player_id = ordered[1][2]['_id'] if len(ordered) > 1 else None
    event_model.manual_3rd_player_id = ordered[2][2]['_id'] if len(ordered) > 2 else None

    core.db.session.commit()
    return True


def _save_chess_final_ranking(event_obj_id, ranking_map):
    return _apply_chess_ranking(event_obj_id, ranking_map)


def _reverse_chess_ranking(event_obj_id):
    """Clear the stored chess final ranking; points are recomputed from events."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return
    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra.pop('chess_final_ranking', None)
    extra.pop(FINAL_RANKING_KEY, None)
    event_model.extra = extra or None
    event_model.manual_1st_player_id = None
    event_model.manual_2nd_player_id = None
    event_model.manual_3rd_player_id = None
    event_model.status = 0


@core.app.route('/<key>/management/chess/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_chess_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'chess':
        flash('This page is only for Chess events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.name)
    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='1')
        .order_by(core.ChessMatch.match_number).all()
    )

    if request.method == 'POST':
        tiebreak_match_id = request.form.get('save_tiebreak')
        if tiebreak_match_id:
            match = (core.db.session.get(core.ChessMatch, int(tiebreak_match_id))
                     if tiebreak_match_id.isdigit() else None)
            if not match or match.event_id != event_obj_id or str(match.round) != '1':
                flash('Invalid tiebreak fixture.', 'error')
                return redirect(request.url)
            try:
                message = _record_chess_tiebreak(match, request.form)
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            core.db.session.commit()
            flash(message, 'success' if match.status == 'completed' else 'info')

            has_r2 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2').count() > 0
            if match.status == 'completed' and not has_r2:
                matches = _rows_to_dicts(
                    core.ChessMatch.query.filter_by(event_id=event_obj_id, round='1')
                    .order_by(core.ChessMatch.match_number).all()
                )
                if matches and all(m.get('status') == 'completed' for m in matches):
                    if _generate_chess_round2(event_obj_id):
                        flash('Round 1 complete. Round 2 fixtures generated.', 'success')
                        return redirect(url_for('management_chess_round2', key=key, event_id=event_id))
            return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

        if not matches:
            for index in range(1, 7):
                house1_id = request.form.get(f'match{index}_house1') or None
                house2_id = request.form.get(f'match{index}_house2') or None
                if house1_id and house1_id == house2_id:
                    flash('A House cannot be paired against itself.', 'error')
                    return redirect(request.url)
                _create_chess_match(event_obj_id, 1, index, house1_id, house2_id)
            core.db.session.commit()
            flash('Round 1 fixtures created. Enter the three board results for each fixture.', 'success')
            return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

        form_errors = {}
        match_rows = core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='1'
        ).order_by(core.ChessMatch.match_number).all()
        for match in match_rows:
            if not match.house1_id or not match.house2_id:
                continue
            _save_chess_boards(match, request.form, form_errors)
        core.db.session.commit()

        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round='1')
            .order_by(core.ChessMatch.match_number).all()
        )
        if form_errors:
            flash('Fix the highlighted boards. Each board must be 1-0, 0-1 or a 0.5-0.5 draw.', 'error')
        elif matches and all(match.get('status') == 'completed' for match in matches):
            has_r2 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2').count() > 0
            if not has_r2 or request.form.get('rebuild_later'):
                if has_r2:
                    _reverse_chess_ranking(event_obj_id)
                if _generate_chess_round2(event_obj_id):
                    flash('Round 1 complete. Round 2 fixtures generated.', 'success')
                    return redirect(url_for('management_chess_round2', key=key, event_id=event_id))
                flash('Round 1 complete, but exactly 6 winning Houses are required for Round 2.', 'error')
            else:
                flash('Round 1 board results saved. Round 2/3 kept; tick "rebuild later rounds" to regenerate.', 'info')
        else:
            flash('Round 1 board results saved.', 'success')
        return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

    return render_template(
        'management_chess_round1.html',
        key=key,
        event=event,
        houses=houses,
        matches=matches,
        boards=_chess_boards_by_match(matches),
        board_count=CHESS_BOARDS_PER_MATCH,
        form_errors={},
        form_data={},
        has_later_rounds=core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='2').count() > 0
    )


@core.app.route('/<key>/management/chess/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_chess_round2(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'chess':
        flash('This page is only for Chess events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2')
        .order_by(core.ChessMatch.match_number).all()
    )

    if not matches:
        if _generate_chess_round2(event_obj_id):
            return redirect(url_for('management_chess_round2', key=key, event_id=event_id))
        flash('Round 2 has not been generated yet. Complete Round 1 first.', 'error')
        return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

    if request.method == 'POST':
        tiebreak_match_id = request.form.get('save_tiebreak')
        if tiebreak_match_id:
            match = (core.db.session.get(core.ChessMatch, int(tiebreak_match_id))
                     if tiebreak_match_id.isdigit() else None)
            if not match or match.event_id != event_obj_id or str(match.round) != '2':
                flash('Invalid tiebreak fixture.', 'error')
                return redirect(request.url)
            try:
                message = _record_chess_tiebreak(match, request.form)
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            core.db.session.commit()
            flash(message, 'success' if match.status == 'completed' else 'info')

            has_r3 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3').count() > 0
            if match.status == 'completed' and not has_r3:
                matches = _rows_to_dicts(
                    core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2')
                    .order_by(core.ChessMatch.match_number).all()
                )
                if matches and all(m.get('status') == 'completed' for m in matches):
                    if _generate_chess_round3(event_obj_id):
                        flash('Round 2 complete. Round 3 generated.', 'success')
                        return redirect(url_for('management_chess_round3', key=key, event_id=event_id))
            return redirect(url_for('management_chess_round2', key=key, event_id=event_id))

        form_errors = {}
        match_rows = core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='2'
        ).order_by(core.ChessMatch.match_number).all()
        for match in match_rows:
            if not match.house1_id or not match.house2_id:
                continue
            _save_chess_boards(match, request.form, form_errors)
        core.db.session.commit()

        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2')
            .order_by(core.ChessMatch.match_number).all()
        )
        if form_errors:
            flash('Fix the highlighted boards. Each board must be 1-0, 0-1 or a 0.5-0.5 draw.', 'error')
        elif matches and all(match.get('status') == 'completed' for match in matches):
            has_r3 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3').count() > 0
            if not has_r3 or request.form.get('rebuild_later'):
                if has_r3:
                    _reverse_chess_ranking(event_obj_id)
                if _generate_chess_round3(event_obj_id):
                    flash('Round 2 complete. Round 3 round-robin generated.', 'success')
                    return redirect(url_for('management_chess_round3', key=key, event_id=event_id))
                flash('Round 2 complete, but exactly 3 winning Houses are required for Round 3.', 'error')
            else:
                flash('Round 2 board results saved. Round 3 kept; tick "rebuild later rounds" to regenerate.', 'info')
        else:
            flash('Round 2 board results saved.', 'success')
        return redirect(url_for('management_chess_round2', key=key, event_id=event_id))

    return render_template(
        'management_chess_round2.html',
        key=key,
        event=event,
        matches=matches,
        boards=_chess_boards_by_match(matches),
        board_count=CHESS_BOARDS_PER_MATCH,
        form_errors={},
        form_data={},
        has_later_rounds=core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='3').count() > 0
    )


@core.app.route('/<key>/management/chess/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_chess_round3(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'chess':
        flash('This page is only for Chess events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3')
        .order_by(core.ChessMatch.match_number).all()
    )

    if not matches:
        if _generate_chess_round3(event_obj_id):
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))
        flash('Round 3 has not been generated yet. Complete Round 2 first.', 'error')
        return redirect(url_for('management_chess_round2', key=key, event_id=event_id))

    if request.method == 'POST':
        ranking_fields = [field for field in request.form if field.startswith('rank_')]
        if ranking_fields:
            valid_ids = [row['house_id'] for row in _chess_standings(event_obj_id)]
            ranking_map = {}
            invalid = False

            for house_id in valid_ids:
                raw_rank = (request.form.get(f'rank_{house_id}') or '').strip()
                if raw_rank not in CHESS_POSITIONS:
                    invalid = True
                    break
                ranking_map[house_id] = CHESS_POSITIONS[raw_rank]

            if invalid or len(ranking_map) != len(valid_ids):
                flash('Choose 1st, 2nd or 3rd for every House. Equal ranks are allowed.', 'error')
                return redirect(request.url)

            if _save_chess_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking saved, but House points could not be awarded automatically.', 'error')
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

        tiebreak_match_id = request.form.get('save_tiebreak')
        if tiebreak_match_id:
            match = (core.db.session.get(core.ChessMatch, int(tiebreak_match_id))
                     if tiebreak_match_id.isdigit() else None)
            if not match or match.event_id != event_obj_id or str(match.round) != '3':
                flash('Invalid tiebreak fixture.', 'error')
                return redirect(request.url)
            try:
                message = _record_chess_tiebreak(match, request.form)
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            core.db.session.commit()
            flash(message, 'success' if match.status == 'completed' else 'info')
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

        form_errors = {}
        match_rows = core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='3'
        ).order_by(core.ChessMatch.match_number).all()
        for match in match_rows:
            if not match.house1_id or not match.house2_id:
                continue
            _save_chess_boards(match, request.form, form_errors)
        core.db.session.commit()

        if form_errors:
            flash('Fix the highlighted boards. Each board must be 1-0, 0-1 or a 0.5-0.5 draw.', 'error')
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3')
            .order_by(core.ChessMatch.match_number).all()
        )
        all_completed = bool(matches) and all(
            match.get('status') == 'completed' for match in matches
        )
        standings = _chess_standings(event_obj_id)

        if all_completed and len(standings) >= 3:
            if _chess_has_ranking_tie(standings):
                flash('Round 3 complete. Some Houses are tied; please choose the final ranking manually.', 'info')
            else:
                auto_map = {
                    standings[0]['house_id']: '1st',
                    standings[1]['house_id']: '2nd',
                    standings[2]['house_id']: '3rd',
                }
                if _save_chess_final_ranking(event_obj_id, auto_map):
                    flash('Round 3 complete. Final ranking generated automatically and House points awarded.', 'success')
                else:
                    flash('Round 3 complete. Final ranking generated, but House points could not be awarded automatically.', 'error')
        else:
            flash('Round 3 board results saved.', 'success')
        return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

    standings = _chess_standings(event_obj_id)
    all_completed = bool(matches) and all(
        match.get('status') == 'completed' for match in matches
    )
    has_tie = _chess_has_ranking_tie(standings)
    saved_ranking = _chess_ranking_map_from_event(event)

    # Unique ranking: apply it automatically. Only tied records need a manual choice.
    if all_completed and len(standings) >= 3 and not has_tie:
        auto_map = {
            standings[0]['house_id']: '1st',
            standings[1]['house_id']: '2nd',
            standings[2]['house_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _save_chess_final_ranking(event_obj_id, auto_map)
            saved_ranking = auto_map
            event = _event_by_id(event_id)

    return render_template(
        'management_chess_round3.html',
        key=key,
        event=event,
        matches=matches,
        boards=_chess_boards_by_match(matches),
        board_count=CHESS_BOARDS_PER_MATCH,
        standings=standings,
        all_completed=all_completed,
        has_tie=has_tie,
        saved_ranking=saved_ranking,
        form_errors={},
        form_data={}
    )
