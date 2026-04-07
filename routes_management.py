# routes_management.py - management and admin routes
from flask import render_template, request, redirect, url_for, jsonify, flash
from bson import ObjectId
from datetime import datetime
import core
from helpers import login_required, calculate_points, get_release_time, is_third_day_released

# ============= 管理路由 =============
@core.app.route('/<key>/management/')
@login_required
def management_home(key):
    return render_template('management_home.html', key=key)


def _build_house_points_breakdown():
    houses = list(core.houses_collection.find().sort('_id', 1))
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
    events = list(core.events_collection.find({
        '$or': [
            {'manual_1st_player_id': {'$ne': None}},
            {'manual_2nd_player_id': {'$ne': None}},
            {'manual_3rd_player_id': {'$ne': None}}
        ]
    }).sort('start_time', 1))

    for event in events:
        category = event.get('category', 'Individual')
        for pos_key, pos in [('manual_1st_player_id', '1st'),
                             ('manual_2nd_player_id', '2nd'),
                             ('manual_3rd_player_id', '3rd')]:
            player_id = event.get(pos_key)
            if not player_id:
                continue
            if player_id in player_cache:
                player = player_cache[player_id]
            else:
                player = core.players_collection.find_one({'_id': player_id})
                player_cache[player_id] = player
            if not player:
                continue

            house_id = player.get('house_id1')
            if not house_id or house_id not in house_lookup:
                continue

            points = calculate_points(category, pos, house_id, event.get('name'))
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

# ============= 赛事列表页面 =============
@core.app.route('/<key>/management/events/', methods=['GET', 'POST'])
@login_required
def management_events_list(key):
    if request.method == 'POST':
        start_time = request.form['start_time'].replace('T', ' ')
        end_time = request.form['end_time'].replace('T', ' ')

        new_event = {
            'name': request.form['name'],
            'start_time': start_time,
            'end_time': end_time,
            'status': int(request.form['status']),
            'category': request.form.get('category', 'Individual'),
            'location': request.form.get('location', 'TBD'),
            'event_type': 'general',
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'created_at': datetime.utcnow()
        }
        core.events_collection.insert_one(new_event)
        flash('Match created successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))

    events = list(core.events_collection.find().sort('start_time', -1))
    events_summary = []
    for event in events:
        winner_name = None
        if event.get('manual_1st_player_id'):
            winner = core.players_collection.find_one({'_id': event['manual_1st_player_id']})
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
            'mixed_type': event.get('mixed_type'),
            'archery_darts_type': event.get('archery_darts_type'),
            'general_type': event.get('general_type'),
            'track_field_type': event.get('track_field_type'),
            'winner': winner_name,
            'qualification': event.get('qualification', None)
        })

    return render_template('management_events_list.html', key=key, events=events_summary)

# ============= 创建赛事页面 =============
@core.app.route('/<key>/management/create-event/', methods=['GET', 'POST'])
@login_required
def management_create_event(key):
    if request.method == 'POST':
        name = request.form['name']
        start_time = request.form['start_time'].replace('T', ' ')
        end_time = request.form['end_time'].replace('T', ' ')
        status = int(request.form['status'])
        location = request.form.get('location', 'TBD')
        event_type = request.form['event_type']

        new_event = {
            'name': name,
            'start_time': start_time,
            'end_time': end_time,
            'status': status,
            'location': location,
            'event_type': event_type,
            'category': request.form.get('category', 'Team'),
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'created_at': datetime.utcnow()
        }

        # Archery & Darts 部分（新增）
        if event_type == 'archery_darts':
            precision_type = request.form.get('archery_darts_type', 'archery')
            new_event.update({
                'archery_darts_type': precision_type
            })

        # General Bracket 部分（新增）
        elif event_type == 'general':
            general_type = request.form.get('general_type', 'basketball')
            new_event.update({
                'general_type': general_type
            })

        # Track & Field 部分（新增）
        elif event_type == 'track_field':
            track_field_type = request.form.get('track_field_type', '60m')
            new_event.update({
                'track_field_type': track_field_type
            })

        # Swimming 部分（新增）
        elif event_type == 'swimming':
            new_event.update({
                'swimming_rounds': 2
            })
        # Kayaking 部分（新增）
        elif event_type == 'kayaking':
            new_event.update({
                'kayaking_rounds': 1
            })
        # Football 部分（新增）
        elif event_type == 'football':
            new_event.update({
                'football_rounds': 3
            })

        # Eating 部分（新增）
        elif event_type == 'eating':
            new_event.update({
                'eating_rounds': 3,
                'scoring_system': 'points_per_round',
                'points_distribution': '12_to_1',  # 第一名12分，最后一名1分
                'match_format': 'cumulative_points',
                'rules': {
                    'items_not_revealed_until_competition': True
                }
            })

        core.events_collection.insert_one(new_event)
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
    existing = core.db['track_field_heats'].count_documents({'event_id': event_obj_id})
    if existing > 0:
        return
    docs = []
    if track_field_type == '800m':
        heat_lane_pairs = [(1, lane_num) for lane_num in range(1, 13)]
    else:
        heat_lane_pairs = [(heat_num, lane_num) for heat_num in range(1, 4) for lane_num in range(1, 5)]
    for heat_num, lane_num in heat_lane_pairs:
            docs.append({
                'event_id': event_obj_id,
                'heat_number': heat_num,
                'lane_number': lane_num,
                'house_id': None,
                'minutes': None,
                'seconds': None,
                'time_total': None,
                'status': 'pending'
            })
    core.db['track_field_heats'].insert_many(docs)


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
        core.db['track_field_finals'].update_one(
            {'event_id': event_obj_id, 'lane_number': lane_num},
            {'$set': {
                'event_id': event_obj_id,
                'lane_number': lane_num,
                'house_id': house_id,
                'minutes': None,
                'seconds': None,
                'time_total': None,
                'rank': None,
                'status': 'pending'
            }},
            upsert=True
        )


def _track_field_has_finals(track_field_type):
    return track_field_type not in ['400m', '800m', 'long_jump']


@core.app.route('/<key>/management/track-field/<string:event_id>/heats/', methods=['GET', 'POST'])
@login_required
def management_track_field_heats(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('track_field_type') == 'long_jump':
        return redirect(url_for('management_track_field_long_jump', key=key, event_id=event_id))

    houses = list(core.houses_collection.find().sort('_id', 1))
    _ensure_track_field_heats(event_obj_id, event.get('track_field_type'))
    # Backfill missing status for older records
    for lane in core.db['track_field_heats'].find({'event_id': event_obj_id, 'status': {'$exists': False}}):
        status = 'completed' if lane.get('time_total') is not None else 'pending'
        core.db['track_field_heats'].update_one(
            {'_id': lane['_id']},
            {'$set': {'status': status}}
        )

    if request.method == 'POST':
        if event.get('track_field_type') == '800m':
            heats = list(core.db['track_field_heats'].find({'event_id': event_obj_id}).sort([('heat_number', 1), ('lane_number', 1)]))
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

                if house_id == 'NA' or house_id == '':
                    core.db['track_field_heats'].update_one(
                        {'_id': lane['_id']},
                        {'$set': {'house_id': None, 'minutes': None, 'seconds': None, 'time_total': None, 'status': 'pending'}}
                    )
                    continue

                try:
                    minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
                except ValueError as e:
                    flash(str(e), 'error')
                    return redirect(request.url)

                core.db['track_field_heats'].update_one(
                    {'_id': lane['_id']},
                    {'$set': {
                        'house_id': house_id,
                        'minutes': minutes,
                        'seconds': seconds,
                        'time_total': total,
                        'status': status
                    }}
                )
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

                    if house_id == 'NA' or house_id == '':
                        core.db['track_field_heats'].update_one(
                            {'event_id': event_obj_id, 'heat_number': heat_num, 'lane_number': lane_num},
                            {'$set': {'house_id': None, 'minutes': None, 'seconds': None, 'time_total': None, 'status': 'pending'}}
                        )
                        continue

                    try:
                        minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
                    except ValueError as e:
                        flash(str(e), 'error')
                        return redirect(request.url)

                    core.db['track_field_heats'].update_one(
                        {'event_id': event_obj_id, 'heat_number': heat_num, 'lane_number': lane_num},
                        {'$set': {
                            'house_id': house_id,
                            'minutes': minutes,
                            'seconds': seconds,
                            'time_total': total,
                            'status': status
                        }}
                    )
        flash('Results updated!', 'success')

    heats = list(core.db['track_field_heats'].find({'event_id': event_obj_id}).sort([('heat_number', 1), ('lane_number', 1)]))
    heats_by = {1: [], 2: [], 3: []}
    for lane in heats:
        house = core.houses_collection.find_one({'_id': lane.get('house_id')}) if lane.get('house_id') else None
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
        if event.get('track_field_type') in ['400m', '800m']:
            if len(rankings) >= 3:
                top3 = sorted([l for l in heats if l.get('time_total') is not None], key=lambda x: x['time_total'])[:3]
                _apply_house_winners(event_obj_id, top3[0]['house_id'], top3[1]['house_id'], top3[2]['house_id'])
        else:
            if qualifiers:
                finals_count = core.db['track_field_finals'].count_documents({'event_id': event_obj_id})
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
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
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
    for lane in core.db['track_field_finals'].find({'event_id': event_obj_id, 'status': {'$exists': False}}):
        status = 'completed' if lane.get('time_total') is not None else 'pending'
        core.db['track_field_finals'].update_one(
            {'_id': lane['_id']},
            {'$set': {'status': status}}
        )

    if request.method == 'POST':
        for lane_num in range(1, 7):
            lane = core.db['track_field_finals'].find_one({'event_id': event_obj_id, 'lane_number': lane_num})
            if not lane or not lane.get('house_id'):
                continue
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')
            try:
                minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
            except ValueError as e:
                flash(str(e), 'error')
                return redirect(request.url)

            core.db['track_field_finals'].update_one(
                {'event_id': event_obj_id, 'lane_number': lane_num},
                {'$set': {'minutes': minutes, 'seconds': seconds, 'time_total': total, 'status': status}}
            )

        flash('Finals updated!', 'success')

    finals = list(core.db['track_field_finals'].find({'event_id': event_obj_id}).sort('lane_number', 1))
    if not finals:
        flash('Finals have not been generated yet. Complete heats first.', 'info')
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))
    rankings = []
    for lane in finals:
        house = core.houses_collection.find_one({'_id': lane.get('house_id')}) if lane.get('house_id') else None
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
            core.db['track_field_finals'].update_one(
                {'_id': lane['_id']},
                {'$set': {'rank': idx}}
            )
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
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('track_field_type') != 'long_jump':
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))

    houses = list(core.houses_collection.find().sort('_id', 1))
    for house in houses:
        core.db['track_field_long_jump'].update_one(
            {'event_id': event_obj_id, 'house_id': house['_id']},
            {'$setOnInsert': {'attempt1': None, 'attempt2': None, 'best': None}},
            upsert=True
        )

    if request.method == 'POST':
        for house in houses:
            h_id = house['_id']
            a1_raw = request.form.get(f'{h_id}_attempt1', '')
            a2_raw = request.form.get(f'{h_id}_attempt2', '')
            try:
                attempt1 = float(a1_raw) if a1_raw != '' else None
                attempt2 = float(a2_raw) if a2_raw != '' else None
            except ValueError:
                flash('Long jump distances must be numbers.', 'error')
                return redirect(request.url)
            best = None
            if attempt1 is not None or attempt2 is not None:
                best = max([a for a in [attempt1, attempt2] if a is not None])

            core.db['track_field_long_jump'].update_one(
                {'event_id': event_obj_id, 'house_id': h_id},
                {'$set': {'attempt1': attempt1, 'attempt2': attempt2, 'best': best}}
            )

        flash('Long jump results updated!', 'success')

    results = list(core.db['track_field_long_jump'].find({'event_id': event_obj_id}).sort('house_id', 1))
    for row in results:
        house = core.houses_collection.find_one({'_id': row.get('house_id')})
        row['house_name'] = house['name'] if house else row.get('house_id')
    ranked = [r for r in results if r.get('best') is not None]
    ranked.sort(key=lambda x: x['best'], reverse=True)
    for idx, row in enumerate(ranked, start=1):
        row['rank'] = idx

    all_complete = True
    for row in results:
        if row.get('attempt1') is not None or row.get('attempt2') is not None:
            if row.get('attempt1') is None or row.get('attempt2') is None:
                all_complete = False
                break

    if all_complete and len(ranked) >= 3:
        _apply_house_winners(event_obj_id, ranked[0]['house_id'], ranked[1]['house_id'], ranked[2]['house_id'])

    return render_template('management_track_field_long_jump.html',
                         key=key,
                         event=event,
                         results=results,
                         ranked=ranked,
                         houses=houses)

# ============= Swimming (House-Based) =============
def _ensure_swimming_heats(event_obj_id):
    houses = list(core.houses_collection.find().sort('_id', 1))
    existing = list(core.db['swimming_heats'].find({'event_id': event_obj_id}).sort('lane_number', 1))
    if not existing:
        docs = []
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            docs.append({
                'event_id': event_obj_id,
                'lane_number': lane_num,
                'house_id': house_id,
                'minutes': None,
                'seconds': None,
                'time_total': None,
                'status': 'pending'
            })
        core.db['swimming_heats'].insert_many(docs)
        return

    # Backfill missing house_id with ordered houses
    for lane in existing:
        if lane.get('house_id') is None:
            lane_num = lane.get('lane_number')
            house_id = houses[lane_num - 1]['_id'] if lane_num and lane_num <= len(houses) else None
            core.db['swimming_heats'].update_one(
                {'_id': lane['_id']},
                {'$set': {'house_id': house_id}}
            )
        if lane.get('status') is None:
            status = 'completed' if lane.get('time_total') is not None else 'pending'
            core.db['swimming_heats'].update_one(
                {'_id': lane['_id']},
                {'$set': {'status': status}}
            )


def _generate_swimming_finals(event_obj_id, qualifiers):
    for lane_num in range(1, 7):
        house_id = qualifiers[lane_num - 1]['house_id'] if lane_num <= len(qualifiers) else None
        core.db['swimming_finals'].update_one(
            {'event_id': event_obj_id, 'lane_number': lane_num},
            {'$set': {
                'event_id': event_obj_id,
                'lane_number': lane_num,
                'house_id': house_id,
                'minutes': None,
                'seconds': None,
                'time_total': None,
                'rank': None,
                'status': 'pending'
            }},
            upsert=True
        )


@core.app.route('/<key>/management/swimming/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_swimming_round1(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'swimming':
        flash('This page is only for Swimming events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('_id', 1))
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

            core.db['swimming_heats'].update_one(
                {'event_id': event_obj_id, 'lane_number': lane_num},
                {'$set': {
                    'house_id': house_id,
                    'minutes': minutes,
                    'seconds': seconds,
                    'time_total': total,
                    'status': status
                }}
            )

        flash('Round 1 updated!', 'success')

    heats = list(core.db['swimming_heats'].find({'event_id': event_obj_id}).sort('lane_number', 1))
    for lane in heats:
        house = core.houses_collection.find_one({'_id': lane.get('house_id')}) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))

    qualifiers = []
    ranked = sorted([l for l in heats if l.get('time_total') is not None], key=lambda x: x['time_total'])
    qualifiers = ranked[:6]
    finals_count = core.db['swimming_finals'].count_documents({'event_id': event_obj_id})
    if finals_count == 0 and len(qualifiers) >= 6:
        _generate_swimming_finals(event_obj_id, qualifiers)

    return render_template('management_swimming_round1.html',
                         key=key,
                         event=event,
                         houses=houses,
                         heats=heats,
                         qualifiers=qualifiers)


@core.app.route('/<key>/management/swimming/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_swimming_finals(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'swimming':
        flash('This page is only for Swimming events', 'error')
        return redirect(url_for('management_events_list', key=key))

    for lane in core.db['swimming_finals'].find({'event_id': event_obj_id, 'status': {'$exists': False}}):
        status = 'completed' if lane.get('time_total') is not None else 'pending'
        core.db['swimming_finals'].update_one(
            {'_id': lane['_id']},
            {'$set': {'status': status}}
        )

    if request.method == 'POST':
        for lane_num in range(1, 7):
            lane = core.db['swimming_finals'].find_one({'event_id': event_obj_id, 'lane_number': lane_num})
            if not lane or not lane.get('house_id'):
                continue
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')
            try:
                minutes, seconds, total, status = _parse_time_with_status(minutes_raw, seconds_raw)
            except ValueError as e:
                flash(str(e), 'error')
                return redirect(request.url)

            core.db['swimming_finals'].update_one(
                {'event_id': event_obj_id, 'lane_number': lane_num},
                {'$set': {'minutes': minutes, 'seconds': seconds, 'time_total': total, 'status': status}}
            )

        flash('Finals updated!', 'success')

    finals = list(core.db['swimming_finals'].find({'event_id': event_obj_id}).sort('lane_number', 1))
    if not finals:
        flash('Finals have not been generated yet. Complete round 1 first.', 'info')
        return redirect(url_for('management_swimming_round1', key=key, event_id=event_id))

    rankings = []
    for lane in finals:
        house = core.houses_collection.find_one({'_id': lane.get('house_id')}) if lane.get('house_id') else None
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
            core.db['swimming_finals'].update_one(
                {'_id': lane['_id']},
                {'$set': {'rank': idx}}
            )
        if len(rankings) >= 3:
            _apply_house_winners(event_obj_id, rankings[0]['house_id'], rankings[1]['house_id'], rankings[2]['house_id'])

    return render_template('management_swimming_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         rankings=rankings)

# ============= Kayaking (House-Based) =============
def _ensure_kayaking_results(event_obj_id):
    houses = list(core.houses_collection.find().sort('_id', 1))
    existing = list(core.db['kayaking_results'].find({'event_id': event_obj_id}).sort('lane_number', 1))
    if not existing:
        docs = []
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            docs.append({
                'event_id': event_obj_id,
                'lane_number': lane_num,
                'house_id': house_id,
                'minutes': None,
                'seconds': None,
                'time_total': None,
                'rank': None,
                'status': 'pending'
            })
        core.db['kayaking_results'].insert_many(docs)
        return

    for lane in existing:
        if lane.get('house_id') is None:
            lane_num = lane.get('lane_number')
            house_id = houses[lane_num - 1]['_id'] if lane_num and lane_num <= len(houses) else None
            core.db['kayaking_results'].update_one(
                {'_id': lane['_id']},
                {'$set': {'house_id': house_id}}
            )
        if lane.get('status') is None:
            status = 'completed' if lane.get('time_total') is not None else 'pending'
            core.db['kayaking_results'].update_one(
                {'_id': lane['_id']},
                {'$set': {'status': status}}
            )


@core.app.route('/<key>/management/kayaking/<string:event_id>/results/', methods=['GET', 'POST'])
@login_required
def management_kayaking_results(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'kayaking':
        flash('This page is only for Kayaking events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('_id', 1))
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

            core.db['kayaking_results'].update_one(
                {'event_id': event_obj_id, 'lane_number': lane_num},
                {'$set': {
                    'house_id': house_id,
                    'minutes': minutes,
                    'seconds': seconds,
                    'time_total': total,
                    'status': status
                }}
            )

        flash('Kayaking results updated!', 'success')

    results = list(core.db['kayaking_results'].find({'event_id': event_obj_id}).sort('lane_number', 1))
    rankings = []
    for lane in results:
        house = core.houses_collection.find_one({'_id': lane.get('house_id')}) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    if rankings:
        rankings.sort(key=lambda x: x['time_total'])
        core.db['kayaking_results'].update_many(
            {'event_id': event_obj_id},
            {'$set': {'rank': None}}
        )
        for idx, lane in enumerate(rankings, start=1):
            core.db['kayaking_results'].update_one(
                {'_id': lane['_id']},
                {'$set': {'rank': idx}}
            )
        if len(rankings) >= 3:
            _apply_house_winners(event_obj_id, rankings[0]['house_id'], rankings[1]['house_id'], rankings[2]['house_id'])

    return render_template('management_kayaking_results.html',
                         key=key,
                         event=event,
                         results=results,
                         rankings=rankings)

# ============= Football (House-Based) =============
def _generate_football_round2(event_obj_id):
    round1 = list(core.db['football_round1_matches'].find({'event_id': event_obj_id}).sort('match_number', 1))
    matches = []
    for m in round1:
        winner_team = m.get('winner_team')
        if winner_team == 1:
            houses = m.get('team1_houses', [])
        elif winner_team == 2:
            houses = m.get('team2_houses', [])
        else:
            continue
        if len(houses) != 2:
            continue
        matches.append({
            'event_id': event_obj_id,
            'round': 2,
            'match_number': m.get('match_number'),
            'house1_id': houses[0],
            'house2_id': houses[1],
            'score1': None,
            'score2': None,
            'winner_id': None,
            'status': 'scheduled'
        })
    if matches and core.db['football_round2_matches'].count_documents({'event_id': event_obj_id}) == 0:
        core.db['football_round2_matches'].insert_many(matches)
        return True
    return False


def _generate_football_round3(event_obj_id, winners):
    if len(winners) != 3:
        return False
    pairs = [(0, 1), (0, 2), (1, 2)]
    matches = []
    for idx, (a, b) in enumerate(pairs, start=1):
        matches.append({
            'event_id': event_obj_id,
            'round': 3,
            'match_number': idx,
            'house1_id': winners[a],
            'house2_id': winners[b],
            'score1': None,
            'score2': None,
            'winner_id': None,
            'status': 'scheduled'
        })
    if core.db['football_round3_matches'].count_documents({'event_id': event_obj_id}) == 0:
        core.db['football_round3_matches'].insert_many(matches)
        return True
    return False


def _football_standings(round3_matches):
    standings = {}
    for m in round3_matches:
        h1 = m.get('house1_id')
        h2 = m.get('house2_id')
        if not h1 or not h2:
            continue
        for h in [h1, h2]:
            if h not in standings:
                standings[h] = {'house_id': h, 'wins': 0, 'diff': 0, 'points_for': 0}

        if m.get('score1') is None or m.get('score2') is None:
            continue
        s1 = int(m.get('score1'))
        s2 = int(m.get('score2'))
        standings[h1]['points_for'] += s1
        standings[h2]['points_for'] += s2
        standings[h1]['diff'] += s1 - s2
        standings[h2]['diff'] += s2 - s1
        if s1 > s2:
            standings[h1]['wins'] += 1
        elif s2 > s1:
            standings[h2]['wins'] += 1

    ranked = list(standings.values())
    for row in ranked:
        house = core.houses_collection.find_one({'_id': row['house_id']})
        row['house_name'] = house['name'] if house else row['house_id']
    ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    return ranked


@core.app.route('/<key>/management/football/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_football_round1(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('_id', 1))
    matches = list(core.db['football_round1_matches'].find({'event_id': event_obj_id}).sort('match_number', 1))

    if request.method == 'POST':
        if not matches:
            used = []
            created = []
            for i in range(1, 4):
                t1h1 = request.form.get(f'match{i}_t1_house1')
                t1h2 = request.form.get(f'match{i}_t1_house2')
                t2h1 = request.form.get(f'match{i}_t2_house1')
                t2h2 = request.form.get(f'match{i}_t2_house2')
                for h in [t1h1, t1h2, t2h1, t2h2]:
                    if h:
                        used.append(h)
                team1_houses = [t1h1, t1h2]
                team2_houses = [t2h1, t2h2]
                created.append({
                    'event_id': event_obj_id,
                    'round': 1,
                    'match_number': i,
                    'team1_houses': team1_houses,
                    'team2_houses': team2_houses,
                    'score1': None,
                    'score2': None,
                    'winner_team': None,
                    'status': 'scheduled'
                })
            if len(set(used)) != len(used):
                flash('Each house can only be used once in Round 1 combinations.', 'error')
                return redirect(request.url)
            core.db['football_round1_matches'].insert_many(created)
            flash('Round 1 combinations saved!', 'success')
            return redirect(url_for('management_football_round1', key=key, event_id=event_id))

        for m in matches:
            match_id = str(m['_id'])
            s1 = request.form.get(f'score1_{match_id}', '')
            s2 = request.form.get(f'score2_{match_id}', '')
            if s1 == '' or s2 == '':
                continue
            s1 = int(s1)
            s2 = int(s2)
            if s1 == s2:
                flash('Scores cannot be tied.', 'error')
                return redirect(request.url)
            winner_team = 1 if s1 > s2 else 2
            core.db['football_round1_matches'].update_one(
                {'_id': ObjectId(match_id)},
                {'$set': {'score1': s1, 'score2': s2, 'winner_team': winner_team, 'status': 'completed'}}
            )

        matches = list(core.db['football_round1_matches'].find({'event_id': event_obj_id}))
        if all(m.get('winner_team') in [1, 2] for m in matches):
            _generate_football_round2(event_obj_id)
            flash('Round 1 completed! Round 2 generated.', 'success')
            return redirect(url_for('management_football_round2', key=key, event_id=event_id))

        flash('Round 1 scores updated!', 'success')
        return redirect(url_for('management_football_round1', key=key, event_id=event_id))

    for m in matches:
        m['team1_names'] = []
        m['team2_names'] = []
        for hid in m.get('team1_houses', []):
            house = core.houses_collection.find_one({'_id': hid}) if hid else None
            m['team1_names'].append(house['name'] if house else 'N/A')
        for hid in m.get('team2_houses', []):
            house = core.houses_collection.find_one({'_id': hid}) if hid else None
            m['team2_names'].append(house['name'] if house else 'N/A')

    return render_template('management_football_round1.html',
                         key=key,
                         event=event,
                         houses=houses,
                         matches=matches)


@core.app.route('/<key>/management/football/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_football_round2(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = list(core.db['football_round2_matches'].find({'event_id': event_obj_id}).sort('match_number', 1))

    if request.method == 'POST':
        for m in matches:
            match_id = str(m['_id'])
            s1 = request.form.get(f'score1_{match_id}', '')
            s2 = request.form.get(f'score2_{match_id}', '')
            if s1 == '' or s2 == '':
                continue
            s1 = int(s1)
            s2 = int(s2)
            if s1 == s2:
                flash('Scores cannot be tied.', 'error')
                return redirect(request.url)
            winner_id = m['house1_id'] if s1 > s2 else m['house2_id']
            core.db['football_round2_matches'].update_one(
                {'_id': ObjectId(match_id)},
                {'$set': {'score1': s1, 'score2': s2, 'winner_id': winner_id, 'status': 'completed'}}
            )

        matches = list(core.db['football_round2_matches'].find({'event_id': event_obj_id}))
        winners = [m.get('winner_id') for m in matches if m.get('winner_id')]
        if len(winners) == 3 and _generate_football_round3(event_obj_id, winners):
            flash('Round 2 completed! Round 3 generated.', 'success')
            return redirect(url_for('management_football_round3', key=key, event_id=event_id))

        flash('Round 2 scores updated!', 'success')
        return redirect(url_for('management_football_round2', key=key, event_id=event_id))

    for m in matches:
        h1 = core.houses_collection.find_one({'_id': m.get('house1_id')}) if m.get('house1_id') else None
        h2 = core.houses_collection.find_one({'_id': m.get('house2_id')}) if m.get('house2_id') else None
        m['house1_name'] = h1['name'] if h1 else 'N/A'
        m['house2_name'] = h2['name'] if h2 else 'N/A'

    return render_template('management_football_round2.html',
                         key=key,
                         event=event,
                         matches=matches)


@core.app.route('/<key>/management/football/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_football_round3(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = list(core.db['football_round3_matches'].find({'event_id': event_obj_id}).sort('match_number', 1))

    if request.method == 'POST':
        for m in matches:
            match_id = str(m['_id'])
            s1 = request.form.get(f'score1_{match_id}', '')
            s2 = request.form.get(f'score2_{match_id}', '')
            if s1 == '' or s2 == '':
                continue
            s1 = int(s1)
            s2 = int(s2)
            winner_id = None
            if s1 > s2:
                winner_id = m['house1_id']
            elif s2 > s1:
                winner_id = m['house2_id']
            core.db['football_round3_matches'].update_one(
                {'_id': ObjectId(match_id)},
                {'$set': {'score1': s1, 'score2': s2, 'winner_id': winner_id, 'status': 'completed'}}
            )

        matches = list(core.db['football_round3_matches'].find({'event_id': event_obj_id}))
        standings = _football_standings(matches)
        if len(standings) >= 3 and all(m.get('score1') is not None for m in matches):
            _apply_house_winners(event_obj_id, standings[0]['house_id'], standings[1]['house_id'], standings[2]['house_id'])
            flash('Round 3 completed! Winners updated.', 'success')
        else:
            flash('Round 3 scores updated!', 'success')
        return redirect(url_for('management_football_round3', key=key, event_id=event_id))

    for m in matches:
        h1 = core.houses_collection.find_one({'_id': m.get('house1_id')}) if m.get('house1_id') else None
        h2 = core.houses_collection.find_one({'_id': m.get('house2_id')}) if m.get('house2_id') else None
        m['house1_name'] = h1['name'] if h1 else 'N/A'
        m['house2_name'] = h2['name'] if h2 else 'N/A'

    standings = _football_standings(matches)

    return render_template('management_football_round3.html',
                         key=key,
                         event=event,
                         matches=matches,
                         standings=standings)

# ============= 编辑赛事 =============
@core.app.route('/<key>/management/matches/edit/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def edit_match(key, event_id):
    try:
        event = core.events_collection.find_one({'_id': ObjectId(event_id)})
    except:
        event = None

    if not event:
        flash('Match not found!', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        if 'delete' in request.form:
            first_id = event.get('manual_1st_player_id')
            second_id = event.get('manual_2nd_player_id')
            third_id = event.get('manual_3rd_player_id')

            if first_id or second_id or third_id:
                category = event.get('category', 'Individual')
                for pid, pos in [(first_id, '1st'), (second_id, '2nd'), (third_id, '3rd')]:
                    if pid:
                        player = core.players_collection.find_one({'_id': pid})
                        if player:
                            points = calculate_points(category, pos, player['house_id1'], event.get('name'))
                            core.houses_collection.update_one(
                                {'_id': player['house_id1']},
                                {'$inc': {'points': -points}}
                            )

            event_obj_id = ObjectId(event_id)
            core.events_collection.delete_one({'_id': event_obj_id})

            for col in ['mixed_teams', 'mixed_finals', 'general_matches', 'archery_darts_qualifying', 'archery_darts_finals', 'track_field_heats', 'track_field_finals', 'track_field_long_jump', 'swimming_heats', 'swimming_finals', 'kayaking_results', 'eating_rounds', 'football_round1_matches', 'football_round2_matches', 'football_round3_matches']:
                core.db[col].delete_many({'event_id': event_obj_id})

            flash('Event deleted successfully!', 'success')
            return redirect(url_for('management_events_list', key=key))

        name = request.form.get('name', '').strip()
        start_time = request.form.get('start_time', '').strip().replace('T', ' ')
        end_time = request.form.get('end_time', '').strip().replace('T', ' ')
        status = request.form.get('status')
        category = request.form.get('category')
        location = request.form.get('location', 'TBD').strip()

        if not all([name, start_time, end_time, status, category]):
            flash('Please fill in all required fields', 'error')
            return redirect(request.url)

        update_data = {
            'name': name,
            'start_time': start_time,
            'end_time': end_time,
            'status': int(status),
            'category': category,
            'location': location
        }

        core.events_collection.update_one(
            {'_id': ObjectId(event_id)},
            {'$set': update_data}
        )
        flash('Match updated successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))

    if event.get('start_time'):
        event['start_time_display'] = event['start_time'].replace(' ', 'T')
    if event.get('end_time'):
        event['end_time_display'] = event['end_time'].replace(' ', 'T')

    return render_template('edit_match.html', event=event, key=key)


# ============= 紧急修复路由 =============
@core.app.route('/<key>/management/fix-event-type/<string:event_id>/')
@login_required
def fix_event_type(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
        result = core.events_collection.update_one(
            {'_id': event_obj_id},
            {
                '$set': {
                    'event_type': 'archery_darts',
                    'archery_darts_type': 'archery',
                    'name': 'Archery & Darts (Archery)'
                }
            }
        )
        flash('✅ Event fixed to Archery & Darts (Archery)!' if result.modified_count > 0 else 'No changes needed',
              'success' if result.modified_count > 0 else 'info')
        return redirect(url_for('management_events_list', key=key))
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('management_events_list', key=key))

# ============= 胜者提交 =============
@core.app.route('/<key>/management/matches/all/<string:event_id>/win/', methods=['GET', 'POST'])
@login_required
def management_save_winner(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') == 'eating':
        flash('Food eating winners are calculated automatically from round rankings.', 'info')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    if request.method == 'POST':
        first = request.form.get('first_place', '')
        second = request.form.get('second_place', '')
        third = request.form.get('third_place', '')

        if not all([first, second, third]):
            flash('Please fill in all three places', 'error')
            return redirect(request.url)

        p1 = core.players_collection.find_one({'name': first})
        p2 = core.players_collection.find_one({'name': second})
        p3 = core.players_collection.find_one({'name': third})

        if p1 and p2 and p3:
            old_ids = [event.get('manual_1st_player_id'),
                      event.get('manual_2nd_player_id'),
                      event.get('manual_3rd_player_id')]
            category = event.get('category', 'Individual')

            for old_id, pos in zip(old_ids, ['1st', '2nd', '3rd']):
                if old_id:
                    old = core.players_collection.find_one({'_id': old_id})
                    if old:
                        points = calculate_points(category, pos, old['house_id1'], event.get('name'))
                        core.houses_collection.update_one(
                            {'_id': old['house_id1']},
                            {'$inc': {'points': -points}}
                        )

            core.events_collection.update_one(
                {'_id': event_obj_id},
                {'$set': {
                    'manual_1st_player_id': p1['_id'],
                    'manual_2nd_player_id': p2['_id'],
                    'manual_3rd_player_id': p3['_id'],
                    'status': 2
                }}
            )

            for player, pos in [(p1, '1st'), (p2, '2nd'), (p3, '3rd')]:
                points = calculate_points(category, pos, player['house_id1'], event.get('name'))
                core.houses_collection.update_one(
                    {'_id': player['house_id1']},
                    {'$inc': {'points': points}}
                )

            flash('Winners updated!', 'success')
        else:
            missing = []
            if not p1: missing.append(first)
            if not p2: missing.append(second)
            if not p3: missing.append(third)
            flash(f'Players not found: {", ".join(missing)}', 'error')

        return redirect(url_for('management_events_list', key=key))

    return render_template('management_commit_winner.html', key=key, event=event)

# ============= 学院排名 =============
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

        core.houses_collection.update_one(
            {'_id': house_id},
            {'$set': {'participation_points': points}}
        )
        flash('Participation points updated!', 'success')
        return redirect(url_for('house_rankings', key=key))

    houses = list(core.houses_collection.find().sort('_id', 1))
    today = datetime.now().strftime('%Y-%m-%d')
    day3 = core.EVENT_DATES['day3']
    third_day_released = is_third_day_released()

    if third_day_released:
        public_status = "Public view: full totals (Day 1–3 + participation)."
    elif today >= day3:
        public_status = "Public view: Day 1–2 competition points only (participation hidden)."
    else:
        public_status = "Public view: Day 1–2 competition points only (participation hidden)."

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

# ============= 发布时间设置 =============
@core.app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    if request.method == 'POST':
        new_time = request.form['release_time'].replace('T', ' ') + ':00'
        core.RELEASE_TIME = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
        core.db['settings'].update_one(
            {'_id': 'release_time'},
            {'$set': {'value': new_time}},
            upsert=True
        )
        flash(f'Release time updated!', 'success')
        return redirect(url_for('management_release_time', key=key))

    release_time = get_release_time()
    return render_template('management_release_time.html',
                         key=key,
                         current_time=release_time.strftime('%Y-%m-%d %H:%M:%S'),
                         now=datetime.now(),
                         release_time=release_time)

# ============= House-Based Winners Helper =============
def _apply_house_winners(event_obj_id, first_house_id, second_house_id, third_house_id):
    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        return False

    house_to_player = {}
    for house_id in [first_house_id, second_house_id, third_house_id]:
        if not house_id:
            house_to_player[house_id] = None
            continue
        player = core.players_collection.find_one({'house_id1': house_id})
        house_to_player[house_id] = player

    p1 = house_to_player.get(first_house_id)
    p2 = house_to_player.get(second_house_id)
    p3 = house_to_player.get(third_house_id)

    if not (p1 and p2 and p3):
        return False

    old_ids = [
        event.get('manual_1st_player_id'),
        event.get('manual_2nd_player_id'),
        event.get('manual_3rd_player_id')
    ]
    category = event.get('category', 'Individual')

    for old_id, pos in zip(old_ids, ['1st', '2nd', '3rd']):
        if old_id:
            old = core.players_collection.find_one({'_id': old_id})
            if old:
                points = calculate_points(category, pos, old['house_id1'], event.get('name'))
                core.houses_collection.update_one(
                    {'_id': old['house_id1']},
                    {'$inc': {'points': -points}}
                )

    core.events_collection.update_one(
        {'_id': event_obj_id},
        {'$set': {
            'manual_1st_player_id': p1['_id'],
            'manual_2nd_player_id': p2['_id'],
            'manual_3rd_player_id': p3['_id'],
            'status': 2
        }}
    )

    for player, pos in [(p1, '1st'), (p2, '2nd'), (p3, '3rd')]:
        points = calculate_points(category, pos, player['house_id1'], event.get('name'))
        core.houses_collection.update_one(
            {'_id': player['house_id1']},
            {'$inc': {'points': points}}
        )

    return True


@core.app.route('/<key>/management/archery-darts/<string:event_id>/qualifying/', methods=['GET', 'POST'])
@login_required
def management_archery_darts_qualifying(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'archery_darts':
        flash('This page is only for Archery & Darts events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('name', 1))

    if request.method == 'POST':
        for house in houses:
            score_key = f"score_{house['_id']}"
            score_raw = request.form.get(score_key, '')
            if score_raw.strip() == '':
                continue
            if _is_na(score_raw):
                core.db['archery_darts_qualifying'].update_one(
                    {'event_id': event_obj_id, 'house_id': house['_id']},
                    {'$set': {
                        'score': None,
                        'status': 'dnf',
                        'qualified': False,
                        'rank': None,
                        'house_name': house['name']
                    }},
                    upsert=True
                )
                continue
            score = int(score_raw)
            core.db['archery_darts_qualifying'].update_one(
                {'event_id': event_obj_id, 'house_id': house['_id']},
                {'$set': {
                    'score': score,
                    'status': 'completed',
                    'house_name': house['name']
                }},
                upsert=True
            )

        qualifiers = list(core.db['archery_darts_qualifying'].find({
            'event_id': event_obj_id,
            'score': {'$ne': None},
            'status': {'$ne': 'dnf'}
        }))
        qualifiers.sort(key=lambda x: x['score'], reverse=True)

        # Reset ranks/qualification, then apply top 4
        core.db['archery_darts_qualifying'].update_many(
            {'event_id': event_obj_id},
            {'$set': {'rank': None, 'qualified': False}}
        )
        for idx, q in enumerate(qualifiers):
            core.db['archery_darts_qualifying'].update_one(
                {'_id': q['_id']},
                {'$set': {'rank': idx + 1, 'qualified': idx < 4}}
            )

        if len(qualifiers) >= 4:
            top4 = qualifiers[:4]
            finals_matches = [
                {
                    'event_id': event_obj_id,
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
            core.db['archery_darts_finals'].delete_many({'event_id': event_obj_id})
            core.db['archery_darts_finals'].insert_many(finals_matches)

        flash('Qualifying scores recorded!', 'success')
        return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

    scores = list(core.db['archery_darts_qualifying'].find({'event_id': event_obj_id}))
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
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'archery_darts':
        flash('This page is only for Archery & Darts events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))

        match = core.db['archery_darts_finals'].find_one({'_id': ObjectId(match_id)})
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
                if score1 == score2 and score1 > 0:
                    flash('Scores cannot be tied!', 'error')
                    return redirect(request.url)

            if event.get('archery_darts_type') == 'darts':
                winner_id = match['house1_id'] if score1 == 0 else match['house2_id']
            else:
                winner_id = match['house1_id'] if score1 > score2 else match['house2_id']

            core.db['archery_darts_finals'].update_one(
                {'_id': ObjectId(match_id)},
                {'$set': {
                    'score1': score1,
                    'score2': score2,
                    'winner_id': winner_id,
                    'status': 'completed'
                }}
            )

            if match['round'] in ['semi1', 'semi2']:
                winner_name = match['house1_name'] if winner_id == match['house1_id'] else match['house2_name']
                loser_id = match['house2_id'] if winner_id == match['house1_id'] else match['house1_id']
                loser_name = match['house2_name'] if winner_id == match['house1_id'] else match['house1_name']

                if match['round'] == 'semi1':
                    core.db['archery_darts_finals'].update_one(
                        {'event_id': event_obj_id, 'round': 'gold'},
                        {'$set': {
                            'house1_id': winner_id,
                            'house1_name': winner_name,
                            'status': 'scheduled'
                        }}
                    )
                    core.db['archery_darts_finals'].update_one(
                        {'event_id': event_obj_id, 'round': 'bronze'},
                        {'$set': {
                            'house1_id': loser_id,
                            'house1_name': loser_name,
                            'status': 'scheduled'
                        }}
                    )
                else:
                    core.db['archery_darts_finals'].update_one(
                        {'event_id': event_obj_id, 'round': 'gold'},
                        {'$set': {
                            'house2_id': winner_id,
                            'house2_name': winner_name,
                            'status': 'scheduled'
                        }}
                    )
                    core.db['archery_darts_finals'].update_one(
                        {'event_id': event_obj_id, 'round': 'bronze'},
                        {'$set': {
                            'house2_id': loser_id,
                            'house2_name': loser_name,
                            'status': 'scheduled'
                        }}
                    )

        gold = core.db['archery_darts_finals'].find_one({'event_id': event_obj_id, 'round': 'gold'})
        bronze = core.db['archery_darts_finals'].find_one({'event_id': event_obj_id, 'round': 'bronze'})

        if gold and bronze and gold.get('winner_id') and bronze.get('winner_id'):
            first_house = gold['winner_id']
            second_house = gold['house2_id'] if first_house == gold['house1_id'] else gold['house1_id']
            third_house = bronze['winner_id']
            success = _apply_house_winners(event_obj_id, first_house, second_house, third_house)
            if not success:
                flash('Finals complete, but failed to map houses to players for auto winners.', 'error')

        flash('Score updated successfully!', 'success')
        return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

    finals = list(core.db['archery_darts_finals'].find({'event_id': event_obj_id}))
    qualifiers = list(core.db['archery_darts_qualifying'].find({
        'event_id': event_obj_id,
        'qualified': True
    }).sort('rank', 1))

    return render_template('management_archery_darts_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         qualifiers=qualifiers)


# ============= General Bracket Events =============
def _create_general_match(event_obj_id, round_num, match_number, house1_id, house2_id, house1_name, house2_name):
    match = {
        'event_id': event_obj_id,
        'round': round_num,
        'match_number': match_number,
        'house1_id': house1_id,
        'house2_id': house2_id,
        'house1_name': house1_name,
        'house2_name': house2_name,
        'score1': 0,
        'score2': 0,
        'winner_id': None,
        'status': 'scheduled',
        'created_at': datetime.utcnow()
    }

    if house1_id and not house2_id:
        match['winner_id'] = house1_id
        match['status'] = 'completed'
    elif house2_id and not house1_id:
        match['winner_id'] = house2_id
        match['status'] = 'completed'
    elif not house1_id and not house2_id:
        match['status'] = 'completed'

    return match


def _generate_general_round2(event_obj_id):
    round1_matches = list(core.db['general_matches'].find({
        'event_id': event_obj_id,
        'round': 1
    }).sort('match_number', 1))

    winners = []
    for m in round1_matches:
        if m.get('winner_id'):
            winners.append(m['winner_id'])

    core.db['general_matches'].delete_many({'event_id': event_obj_id, 'round': 2})
    core.db['general_matches'].delete_many({'event_id': event_obj_id, 'round': 3})

    matches = []
    for i in range(0, len(winners), 2):
        house1_id = winners[i]
        house2_id = winners[i + 1] if i + 1 < len(winners) else None
        house1 = core.houses_collection.find_one({'_id': house1_id}) if house1_id else None
        house2 = core.houses_collection.find_one({'_id': house2_id}) if house2_id else None
        match = _create_general_match(
            event_obj_id,
            2,
            i // 2 + 1,
            house1_id,
            house2_id,
            house1['name'] if house1 else 'N/A',
            house2['name'] if house2 else 'N/A'
        )
        matches.append(match)

    if matches:
        core.db['general_matches'].insert_many(matches)


def _generate_general_round3(event_obj_id):
    round2_matches = list(core.db['general_matches'].find({
        'event_id': event_obj_id,
        'round': 2
    }).sort('match_number', 1))

    winners = []
    seen = set()
    for m in round2_matches:
        winner_id = m.get('winner_id')
        if winner_id and winner_id not in seen:
            winners.append(winner_id)
            seen.add(winner_id)

    if len(winners) != 3:
        return False

    core.db['general_matches'].delete_many({'event_id': event_obj_id, 'round': 3})

    teams = winners
    pairings = [(0, 1), (0, 2), (1, 2)]
    matches = []
    for idx, (a, b) in enumerate(pairings, start=1):
        house1_id = teams[a]
        house2_id = teams[b]
        house1 = core.houses_collection.find_one({'_id': house1_id})
        house2 = core.houses_collection.find_one({'_id': house2_id})
        match = _create_general_match(
            event_obj_id,
            3,
            idx,
            house1_id,
            house2_id,
            house1['name'] if house1 else 'N/A',
            house2['name'] if house2 else 'N/A'
        )
        matches.append(match)

    core.db['general_matches'].insert_many(matches)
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
        if h1:
            standings[h1]['points_for'] += score1
            standings[h1]['points_against'] += score2
        if h2:
            standings[h2]['points_for'] += score2
            standings[h2]['points_against'] += score1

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
        house = core.houses_collection.find_one({'_id': row['house_id']})
        row['house_name'] = house['name'] if house else row['house_id']

    if general_type == 'dodgeball':
        ranked.sort(key=lambda x: (x['wins'], x['survivors'], x['house_name']), reverse=True)
    elif general_type == 'tennis':
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    else:
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    return ranked


@core.app.route('/<key>/management/general/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_general_round1(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('name', 1))
    matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 1}).sort('match_number', 1))

    if request.method == 'POST':
        if not matches:
            created = []
            for i in range(1, 7):
                house1_id = request.form.get(f'match{i}_house1') or None
                house2_id = request.form.get(f'match{i}_house2') or None
                house1 = core.houses_collection.find_one({'_id': house1_id}) if house1_id else None
                house2 = core.houses_collection.find_one({'_id': house2_id}) if house2_id else None
                match = _create_general_match(
                    event_obj_id,
                    1,
                    i,
                    house1_id,
                    house2_id,
                    house1['name'] if house1 else 'N/A',
                    house2['name'] if house2 else 'N/A'
                )
                created.append(match)
            if created:
                core.db['general_matches'].insert_many(created)
                flash('Round 1 matchups created!', 'success')
            return redirect(url_for('management_general_round1', key=key, event_id=event_id))

        # Update scores or winners
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            if winner_only:
                winner_id = request.form.get(f'winner_{match_id}')
                if not winner_id:
                    continue
                core.db['general_matches'].update_one(
                    {'_id': ObjectId(match_id)},
                    {'$set': {
                        'winner_id': winner_id,
                        'status': 'completed'
                    }}
                )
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
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'score1': score1,
                            'score2': score2,
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )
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
                core.db['general_matches'].update_one(
                    {'_id': ObjectId(match_id)},
                    {'$set': {
                        'score1': score1,
                        'score2': score2,
                        'winner_id': winner_id,
                        'status': 'completed'
                    }}
                )

        matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 1}))
        all_completed = all(m.get('status') == 'completed' for m in matches)
        if all_completed:
            _generate_general_round2(event_obj_id)
            flash('Round 1 completed! Round 2 generated.', 'success')
            return redirect(url_for('management_general_round2', key=key, event_id=event_id))

        flash('Round 1 scores updated!', 'success')
        return redirect(url_for('management_general_round1', key=key, event_id=event_id))

    return render_template('management_general_round1.html',
                         key=key,
                         event=event,
                         houses=houses,
                         matches=matches)


@core.app.route('/<key>/management/general/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_general_round2(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 2}).sort('match_number', 1))

    if request.method == 'POST':
        form_errors = {}
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            if winner_only:
                winner_id = request.form.get(f'winner_{match_id}')
                if not winner_id:
                    continue
                core.db['general_matches'].update_one(
                    {'_id': ObjectId(match_id)},
                    {'$set': {
                        'winner_id': winner_id,
                        'status': 'completed'
                    }}
                )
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
                core.db['general_matches'].update_one(
                    {'_id': ObjectId(match_id)},
                    {'$set': {
                        'winner_id': winner_id,
                        'status': badminton_result['status'],
                        'score1': badminton_result['score1'],
                        'score2': badminton_result['score2'],
                        'set_scores': badminton_result['set_scores']
                    }}
                )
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
            core.db['general_matches'].update_one(
                {'_id': ObjectId(match_id)},
                {'$set': {
                    'score1': score1,
                    'score2': score2,
                    'winner_id': winner_id,
                    'status': 'completed'
                }}
            )

        matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 2}))
        if form_errors:
            flash('Some badminton matches have errors. Please fix the highlighted fields.', 'error')
            return render_template('management_general_round2.html',
                                 key=key,
                                 event=event,
                                 matches=matches,
                                 form_data=request.form,
                                 form_errors=form_errors)
        all_completed = all(m.get('status') == 'completed' for m in matches)
        if all_completed:
            if not _generate_general_round3(event_obj_id):
                flash('Round 2 completed, but unable to generate Round 3 (need exactly 3 winners).', 'error')
                return redirect(url_for('management_general_round2', key=key, event_id=event_id))
            flash('Round 2 completed! Round 3 generated.', 'success')
            return redirect(url_for('management_general_round3', key=key, event_id=event_id))

        flash('Round 2 scores updated!', 'success')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    return render_template('management_general_round2.html',
                         key=key,
                         event=event,
                         matches=matches,
                         form_data={},
                         form_errors={})


@core.app.route('/<key>/management/general/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_general_round3(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 3}).sort('match_number', 1))

    if request.method == 'POST':
        form_errors = {}
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            if winner_only:
                if event.get('general_type') == 'dodgeball':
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
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed',
                            'left1': left1,
                            'left2': left2
                        }}
                    )
                else:
                    winner_id = request.form.get(f'winner_{match_id}')
                    if not winner_id:
                        continue
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )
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
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': badminton_result['status'],
                            'score1': badminton_result['score1'],
                            'score2': badminton_result['score2'],
                            'set_scores': badminton_result['set_scores']
                        }}
                    )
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
                        core.db['general_matches'].update_one(
                            {'_id': ObjectId(match_id)},
                            {'$set': {
                                'score1': wins1,
                                'score2': wins2,
                                'set_scores': set_scores
                            }}
                        )

                    if winner_id is None:
                        continue
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )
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
                core.db['general_matches'].update_one(
                    {'_id': ObjectId(match_id)},
                    {'$set': {
                        'score1': score1,
                        'score2': score2,
                        'winner_id': winner_id,
                        'status': 'completed'
                    }}
                )

        if form_errors:
            matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 3}))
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
                                 form_errors=form_errors)

        matches = list(core.db['general_matches'].find({'event_id': event_obj_id, 'round': 3}))
        all_completed = all(m.get('status') == 'completed' for m in matches)
        standings = _compute_general_standings(matches, event.get('general_type'))
        if all_completed and len(standings) >= 3:
            first_house = standings[0]['house_id']
            second_house = standings[1]['house_id']
            third_house = standings[2]['house_id']
            _apply_house_winners(event_obj_id, first_house, second_house, third_house)
            flash('Round 3 completed! Winners updated.', 'success')
        else:
            flash('Round 3 scores updated!', 'success')

        return redirect(url_for('management_general_round3', key=key, event_id=event_id))

    standings = _compute_general_standings(matches, event.get('general_type'))

    return render_template('management_general_round3.html',
                         key=key,
                         event=event,
                         matches=matches,
                         standings=standings)
