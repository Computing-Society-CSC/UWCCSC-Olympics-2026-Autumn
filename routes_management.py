# routes_management.py - management and admin routes
from flask import render_template, request, redirect, url_for, jsonify, flash
from bson import ObjectId
from datetime import datetime
import core
from helpers import login_required, calculate_points, create_matches_from_ids

# ============= 管理路由 =============
@core.app.route('/<key>/management/')
@login_required
def management_home(key):
    return render_template('management_home.html', key=key)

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
            'description': request.form.get('description', ''),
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
            'description': request.form.get('description', ''),
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'created_at': datetime.utcnow()
        }

        # 在 management_create_event 函数中修改各个部分

        # Knockout 部分（添加 Badminton）
        if event_type == 'knockout':
            new_event.update({
                'knockout_players': int(request.form.get('knockout_players', 12)),
                'knockout_format': request.form.get('knockout_format', '11_points'),
                'final_type': request.form.get('final_type', 'round_robin'),
                'match_format': 'single_elimination'
            })
            # 如果是 Badminton，添加特殊规则
            if request.form.get('knockout_format') in ['21_points', '3x11_points', '3x15_points']:
                new_event.update({
                    'sport_type': 'badminton',
                    'rules': {
                        'round1': '21_points',
                        'round2': '3x11_points',
                        'finals': '3x15_points'
                    }
                })

        # Team 部分（添加 Dodgeball 和 Tug of War）
        elif event_type == 'team':
            team_sport = request.form.get('team_sport', 'basketball')
            new_event.update({
                'team_sport': team_sport,
                'match_format': 'team_vs_team'
            })

            if team_sport == 'basketball':
                new_event.update({
                    'game_duration': '10 mins or 15 points',
                    'players_on_court': '3 (min 1 female)',
                    'substitutions': 'unlimited'
                })
            elif team_sport == 'volleyball':
                new_event.update({
                    'game_duration': '21 points or 15 mins',
                    'players_on_court': '6 (3M/3F)',
                    'substitutions': 'unlimited',
                    'net_height': '2.35m'
                })
            elif team_sport == 'frisbee':
                new_event.update({
                    'game_duration': '15 mins or 9 points',
                    'players_on_court': '5 (min 2F)',
                    'substitutions': 'after goals'
                })
            elif team_sport == 'football':
                new_event.update({
                    'game_duration': '15-20 mins',
                    'players_on_court': '7 (Round1) / 5 (Round2)',
                    'female_goals_double': True,
                    'all_girls_special': True
                })
            elif team_sport == 'dodgeball':
                new_event.update({
                    'game_duration': '10 mins',
                    'players_per_team': '20 (10M/10F)',
                    'substitutions': 'unlimited',
                    'var_challenge': '1 per game',
                    'rules': {
                        'baseline_moves_after_5mins': True,
                        'headshots_invalid': True,
                        'catch_out': True
                    }
                })
            elif team_sport == 'tug_of_war':
                new_event.update({
                    'players_per_team': '15 (min 7F)',
                    'match_format': 'single_elimination',
                    'win_condition': 'knot_crosses_line'
                })

        # Individual 部分（添加 Arm Wrestling 和 Darts）
        elif event_type == 'individual':
            individual_type = request.form.get('individual_type', 'sprint')
            new_event.update({
                'individual_type': individual_type,
                'gender': request.form.get('gender', 'male'),
                'match_format': 'individual'
            })

            if individual_type in ['sprint', 'distance', 'swim']:
                new_event.update({
                    'qualification': request.form.get('qualification', 'heat_winners'),
                    'finalists': int(request.form.get('finalists', 6))
                })
            elif individual_type == 'jump':
                new_event.update({
                    'qualification': 'two_attempts',
                    'finalists': int(request.form.get('finalists', 6))
                })
            elif individual_type == 'arm_wrestling':
                new_event.update({
                    'match_format': 'single_elimination',
                    'win_condition': 'hand_touches_table_or_let_go',
                    'rules': {
                        'elbows_on_table': True,
                        'locking_wrists_allowed': True
                    }
                })
            elif individual_type == 'darts':
                new_event.update({
                    'qualifying_format': 'count_up',
                    'qualifying_rounds': 8,
                    'qualifying_darts': 24,
                    'final_format': '301',
                    'final_rule': 'exact_zero_to_win',
                    'finalists': 4
                })

        # Archery & Darts 部分（新增）
        elif event_type == 'archery_darts':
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

# ============= 团队赛事 =============
@core.app.route('/<key>/management/team/<string:event_id>/schedule/', methods=['GET', 'POST'])
@login_required
def management_team_schedule(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('name', 1))

    if request.method == 'POST':
        matches_data = []
        i = 1
        while True:
            team1 = request.form.get(f'match{i}_team1')
            team2 = request.form.get(f'match{i}_team2')
            if not team1 or not team2:
                break

            match_data = {
                'event_id': event_obj_id,
                'round': 'preliminary',
                'team1_id': team1,
                'team2_id': team2,
                'start_time': request.form.get(f'match{i}_time'),
                'court': request.form.get(f'match{i}_court', 'Main Court'),
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'status': 'scheduled',
                'created_at': datetime.utcnow()
            }
            matches_data.append(match_data)
            i += 1

        if matches_data:
            core.db['team_matches'].insert_many(matches_data)
            flash(f'Scheduled {len(matches_data)} matches', 'success')

        return redirect(url_for('management_team_schedule', key=key, event_id=event_id))

    scheduled_matches = list(core.db['team_matches'].find({'event_id': event_obj_id}))
    for match in scheduled_matches:
        if match.get('team1_id'):
            team1 = core.houses_collection.find_one({'_id': match['team1_id']})
            match['team1_name'] = team1['name'] if team1 else 'Unknown'
        if match.get('team2_id'):
            team2 = core.houses_collection.find_one({'_id': match['team2_id']})
            match['team2_name'] = team2['name'] if team2 else 'Unknown'

    return render_template('management_team_schedule.html',
                         key=key,
                         event=event,
                         houses=houses,
                         matches=scheduled_matches)


@core.app.route('/<key>/management/team/<string:event_id>/scores/', methods=['GET', 'POST'])
@login_required
def management_team_scores(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))
        team1_id = request.form.get('team1_id')
        team2_id = request.form.get('team2_id')

        winner_id = team1_id if score1 > score2 else team2_id if score2 > score1 else None

        core.db['team_matches'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {
                'score1': score1,
                'score2': score2,
                'winner_id': winner_id,
                'status': 'completed'
            }}
        )

        flash('Scores updated successfully!', 'success')
        return redirect(url_for('management_team_scores', key=key, event_id=event_id))

    matches = list(core.db['team_matches'].find({'event_id': event_obj_id}))
    for match in matches:
        if match.get('team1_id'):
            team1 = core.houses_collection.find_one({'_id': match['team1_id']})
            match['team1_name'] = team1['name'] if team1 else 'Unknown'
        if match.get('team2_id'):
            team2 = core.houses_collection.find_one({'_id': match['team2_id']})
            match['team2_name'] = team2['name'] if team2 else 'Unknown'
        if match.get('winner_id'):
            winner = core.houses_collection.find_one({'_id': match['winner_id']})
            match['winner_name'] = winner['name'] if winner else 'Unknown'

    return render_template('management_team_scores.html',
                         key=key,
                         event=event,
                         matches=matches)

# ============= 个人赛事 =============
@core.app.route('/<key>/management/individual/<string:event_id>/heats/', methods=['GET', 'POST'])
@login_required
def management_individual_heats(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    players = list(core.players_collection.find().sort('name', 1))
    players_json = [{
        '_id': str(p['_id']),
        'name': p['name'],
        'house_id1': p['house_id1'],
        'medals': p.get('medals', 0)
    } for p in players]

    if request.method == 'POST':
        heats_data = []
        for heat_num in range(1, 4):
            heat_players = []
            for i in range(1, 5):
                player_id = request.form.get(f'heat{heat_num}_player{i}')
                if player_id:
                    heat_players.append(ObjectId(player_id))

            if heat_players:
                heat = {
                    'event_id': event_obj_id,
                    'heat_number': heat_num,
                    'players': heat_players,
                    'results': [],
                    'status': 'scheduled',
                    'created_at': datetime.utcnow()
                }
                heats_data.append(heat)

        if heats_data:
            core.db['individual_heats'].insert_many(heats_data)
            flash(f'Created {len(heats_data)} heats', 'success')

        return redirect(url_for('management_individual_heats', key=key, event_id=event_id))

    heats = list(core.db['individual_heats'].find({'event_id': event_obj_id}))
    for heat in heats:
        heat['_id'] = str(heat['_id'])
        heat['players'] = [str(pid) for pid in heat.get('players', [])]
        for player_id in heat['players']:
            player = core.players_collection.find_one({'_id': ObjectId(player_id)})
            if player:
                heat[f'player_{player_id}_name'] = player['name']
                heat[f'player_{player_id}_house'] = player['house_id1']

    return render_template('management_individual_heats.html',
                         key=key,
                         event=event,
                         players=players_json,
                         heats=heats)


@core.app.route('/<key>/management/individual/<string:event_id>/times/', methods=['GET', 'POST'])
@login_required
def management_individual_times(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        heat_id = request.form.get('heat_id')
        results = []

        for key_name in request.form:
            if key_name.startswith('time_'):
                player_id = key_name.replace('time_', '')
                time_value = request.form[key_name]
                if time_value:
                    results.append({
                        'player_id': ObjectId(player_id),
                        'time': float(time_value) if event.get('individual_type') != 'jump' else time_value,
                        'rank': 0
                    })

        if event.get('individual_type') == 'jump':
            results.sort(key=lambda x: x['time'], reverse=True)
        else:
            results.sort(key=lambda x: x['time'])

        for idx, result in enumerate(results):
            result['rank'] = idx + 1

        core.db['individual_heats'].update_one(
            {'_id': ObjectId(heat_id)},
            {'$set': {
                'results': results,
                'status': 'completed'
            }}
        )

        flash('Times recorded!', 'success')
        return redirect(url_for('management_individual_times', key=key, event_id=event_id))

    heats = list(core.db['individual_heats'].find({'event_id': event_obj_id}).sort('heat_number', 1))
    all_players = {str(p['_id']): p for p in core.players_collection.find()}

    for heat in heats:
        heat['_id'] = str(heat['_id'])
        heat['players'] = [str(pid) for pid in heat.get('players', [])]
        for player_id in heat['players']:
            player = all_players.get(player_id)
            if player:
                heat[f'player_{player_id}_name'] = player['name']
                heat[f'player_{player_id}_house'] = player['house_id1']

        for result in heat.get('results', []):
            if 'player_id' in result:
                result['player_id'] = str(result['player_id'])
                player = all_players.get(result['player_id'])
                if player:
                    result['player_name'] = player['name']
                    result['player_house'] = player['house_id1']

    return render_template('management_individual_times.html',
                         key=key,
                         event=event,
                         heats=heats,
                         players=list(core.players_collection.find()))

# ============= 淘汰赛 =============
@core.app.route('/<key>/management/matches/create/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def create_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        house_ids = []
        house_count = int(request.form.get('house_count', 12))

        for i in range(1, 9):
            house1 = request.form.get(f'match{i}_house1')
            house2 = request.form.get(f'match{i}_house2')
            if house1:
                house_ids.append(house1)
            if house2:
                house_ids.append(house2)

        if len(set(house_ids)) != len(house_ids):
            flash('Each house can only be used once!', 'error')
            return redirect(url_for('create_matches', key=key, event_id=event_id))

        if len(house_ids) > house_count:
            flash(f'You can only select up to {house_count} houses', 'error')
            return redirect(url_for('create_matches', key=key, event_id=event_id))

        player_ids = []
        for house_id in house_ids:
            player = core.players_collection.find_one({'house_id1': house_id})
            if player:
                player_ids.append(player['_id'])
            else:
                flash(f'No representative player found for house {house_id}', 'error')
                return redirect(url_for('create_matches', key=key, event_id=event_id))

        core.matches_collection.delete_many({'event_id': event_obj_id})

        try:
            create_matches_from_ids(player_ids, event_obj_id)
            flash('Tournament created successfully!', 'success')
        except Exception as e:
            flash(f'Error creating tournament: {str(e)}', 'error')

        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('name', 1))
    houses_json = []
    for house in houses:
        player = core.players_collection.find_one({'house_id1': house['_id']})
        houses_json.append({
            '_id': house['_id'],
            'name': house['name'],
            'color': house.get('color', '#000000'),
            'player_name': player['name'] if player else f"{house['_id']} {house['name']}",
            'player_id': str(player['_id']) if player else None
        })

    event = core.events_collection.find_one({'_id': ObjectId(event_id)})
    return render_template('create_matches.html',
                         key=key,
                         event=event,
                         houses=houses_json,
                         event_id=event_id)


@core.app.route('/<key>/management/matches/all/<string:event_id>/<string:match_id>/', methods=['GET', 'POST'])
@login_required
def management_upload_scores(key, event_id, match_id):
    try:
        match_obj_id = ObjectId(match_id)
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid ID format', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))

    match = core.matches_collection.find_one({'_id': match_obj_id})
    if not match:
        flash('Match not found', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))

    current_round = match.get('round', 1)

    player1 = player2 = None
    player1_name = player2_name = 'TBD'
    player1_house = player2_house = 'TBD'
    player1_id = player2_id = None

    round0_nodes = {}
    if current_round == 1:
        all_nodes = list(core.matches_collection.find({
            'event_id': event_obj_id,
            'round': 0
        }))
        for node in all_nodes:
            round0_nodes[str(node['_id'])] = node

    if match['round'] == 1:
        if match.get('last_match1_id'):
            last_id = str(match['last_match1_id'])
            if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                player = core.players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
                if player:
                    player1_name = player['name']
                    player1_house = player['house_id1']
                    player1_id = str(round0_nodes[last_id]['winner_id'])
                    match['player1_id'] = round0_nodes[last_id]['winner_id']

        if match.get('last_match2_id'):
            last_id = str(match['last_match2_id'])
            if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                player = core.players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
                if player:
                    player2_name = player['name']
                    player2_house = player['house_id1']
                    player2_id = str(round0_nodes[last_id]['winner_id'])
                    match['player2_id'] = round0_nodes[last_id]['winner_id']
    else:
        if match.get('player1_id'):
            player = core.players_collection.find_one({'_id': match['player1_id']})
            if player:
                player1_name = player['name']
                player1_house = player['house_id1']
                player1_id = str(match['player1_id'])

        if match.get('player2_id'):
            player = core.players_collection.find_one({'_id': match['player2_id']})
            if player:
                player2_name = player['name']
                player2_house = player['house_id1']
                player2_id = str(match['player2_id'])

    if request.method == 'POST':
        score1 = int(request.form['score1'])
        score2 = int(request.form['score2'])
        winner_id = request.form.get('winner')

        if score1 == score2 and score1 > 0:
            flash('Scores cannot be tied!', 'error')
            return redirect(request.url)

        winner_obj_id = ObjectId(winner_id) if winner_id else None

        update_data = {
            'score1': score1,
            'score2': score2,
            'winner_id': winner_obj_id
        }

        result = core.matches_collection.update_one(
            {'_id': match_obj_id},
            {'$set': update_data}
        )

        if result.modified_count > 0 and winner_obj_id:
            winner = core.players_collection.find_one({'_id': winner_obj_id})
            winner_name = winner['name'] if winner else 'Unknown'

            if match['round'] == 1:
                next_round_matches = core.matches_collection.find({
                    'event_id': event_obj_id,
                    'round': 2
                })
                for nm in next_round_matches:
                    if nm.get('last_match1_id') == match_obj_id:
                        core.matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player1_id': winner_obj_id}}
                        )
                    elif nm.get('last_match2_id') == match_obj_id:
                        core.matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player2_id': winner_obj_id}}
                        )
            elif match['round'] == 2:
                next_round_matches = core.matches_collection.find({
                    'event_id': event_obj_id,
                    'round': 3
                })
                for nm in next_round_matches:
                    if nm.get('last_match1_id') == match_obj_id:
                        core.matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player1_id': winner_obj_id}}
                        )
                    elif nm.get('last_match2_id') == match_obj_id:
                        core.matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player2_id': winner_obj_id}}
                        )

        if current_round in [1, 2]:
            return redirect(url_for('management_round_matches_view', key=key, event_id=event_id, round_num=current_round))
        else:
            return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))

    return render_template('management_upload_scores.html',
                         key=key,
                         match=match,
                         player1_name=player1_name,
                         player2_name=player2_name,
                         player1_house=player1_house,
                         player2_house=player2_house,
                         player1_id=player1_id,
                         player2_id=player2_id,
                         event_id=event_id,
                         round_num=current_round)


@core.app.route('/<key>/management/matches/round/<string:event_id>/<int:round_num>/')
@login_required
def management_round_matches_view(key, event_id, round_num):
    if round_num not in [1, 2, 3]:
        flash('Invalid round number', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))

    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    knockout_players = event.get('knockout_players', 12)
    all_matches = list(core.matches_collection.find({
        'event_id': event_obj_id,
        'round': round_num
    }).sort('_id', 1))

    expected_matches = {
        1: knockout_players // 2,
        2: knockout_players // 4,
        3: 3 if knockout_players == 12 else knockout_players // 8
    }
    expected_count = expected_matches.get(round_num, 0)
    matches = all_matches[:expected_count]

    round0_nodes = {}
    if round_num == 1:
        all_nodes = list(core.matches_collection.find({
            'event_id': event_obj_id,
            'round': 0
        }).sort('position', 1))
        for i, node in enumerate(all_nodes):
            node_id = str(node['_id'])
            round0_nodes[node_id] = node
            if 'position' not in node:
                core.matches_collection.update_one(
                    {'_id': node['_id']},
                    {'$set': {'position': i}}
                )
                node['position'] = i

    match_list = []
    completed = 0

    for match in matches:
        player1 = player2 = winner = None

        if round_num == 1:
            if match.get('last_match1_id'):
                last_id = str(match['last_match1_id'])
                if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                    player1 = core.players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
            if match.get('last_match2_id'):
                last_id = str(match['last_match2_id'])
                if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                    player2 = core.players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
        else:
            if match.get('player1_id'):
                player1 = core.players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                prev = core.matches_collection.find_one({'_id': match['last_match1_id']})
                if prev and prev.get('winner_id'):
                    player1 = core.players_collection.find_one({'_id': prev['winner_id']})

            if match.get('player2_id'):
                player2 = core.players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                prev = core.matches_collection.find_one({'_id': match['last_match2_id']})
                if prev and prev.get('winner_id'):
                    player2 = core.players_collection.find_one({'_id': prev['winner_id']})

        if match.get('winner_id'):
            winner = core.players_collection.find_one({'_id': match['winner_id']})
            completed += 1

        match_list.append({
            'match_id': event_id,
            'match_uni_id': str(match['_id']),
            'player1_name': player1['name'] if player1 else 'TBD',
            'player1_house': player1['house_id1'] if player1 else 'TBD',
            'player2_name': player2['name'] if player2 else 'TBD',
            'player2_house': player2['house_id1'] if player2 else 'TBD',
            'score1': match.get('score1', '-'),
            'score2': match.get('score2', '-'),
            'winner_name': winner['name'] if winner else 'TBD'
        })

    round1_completed = core.matches_collection.count_documents({
        'event_id': event_obj_id,
        'round': 1,
        'winner_id': {'$ne': None}
    })
    round2_completed = core.matches_collection.count_documents({
        'event_id': event_obj_id,
        'round': 2,
        'winner_id': {'$ne': None}
    })

    return render_template('management_round_matches.html',
                         key=key,
                         event_id=event_id,
                         round_num=round_num,
                         matches=match_list,
                         completed=completed,
                         total=len(match_list) or 1,
                         round1_completed=round1_completed,
                         round2_completed=round2_completed)


@core.app.route('/<key>/management/matches/all/<string:event_id>/')
@login_required
def management_view_game_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    all_matches = list(core.matches_collection.find({'event_id': event_obj_id}))
    round3_matches = []
    match_list = []
    round1_completed = round2_completed = 0

    if not all_matches:
        event = core.events_collection.find_one({'_id': event_obj_id})
        return render_template('management_view_game_matches.html',
                             key=key,
                             matches=[],
                             round3_matches=[],
                             event_id=event_id,
                             event=event,
                             round1_completed=0,
                             round2_completed=0,
                             expected_qf=0,
                             expected_sf=0)

    round0_nodes = {}
    round0_positions = {}
    for match in all_matches:
        if match['round'] == 0:
            node_id = str(match['_id'])
            round0_nodes[node_id] = match
            if 'position' in match:
                round0_positions[node_id] = match['position']

    qf_counter = sf_counter = 0

    for match in all_matches:
        if match['round'] == 0:
            continue

        player1 = player2 = winner = None

        if match['round'] == 1:
            qf_counter += 1
            if match.get('last_match1_id'):
                last_id = str(match['last_match1_id'])
                if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                    player1 = core.players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
            if match.get('last_match2_id'):
                last_id = str(match['last_match2_id'])
                if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                    player2 = core.players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
        elif match['round'] == 2:
            sf_counter += 1
            if match.get('player1_id'):
                player1 = core.players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                qf = core.matches_collection.find_one({'_id': match['last_match1_id']})
                if qf and qf.get('winner_id'):
                    player1 = core.players_collection.find_one({'_id': qf['winner_id']})

            if match.get('player2_id'):
                player2 = core.players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                qf = core.matches_collection.find_one({'_id': match['last_match2_id']})
                if qf and qf.get('winner_id'):
                    player2 = core.players_collection.find_one({'_id': qf['winner_id']})
        elif match['round'] == 3:
            if match.get('player1_id'):
                player1 = core.players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                sf = core.matches_collection.find_one({'_id': match['last_match1_id']})
                if sf and sf.get('winner_id'):
                    player1 = core.players_collection.find_one({'_id': sf['winner_id']})

            if match.get('player2_id'):
                player2 = core.players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                sf = core.matches_collection.find_one({'_id': match['last_match2_id']})
                if sf and sf.get('winner_id'):
                    player2 = core.players_collection.find_one({'_id': sf['winner_id']})

        if match.get('winner_id'):
            winner = core.players_collection.find_one({'_id': match['winner_id']})
            if match['round'] == 1:
                round1_completed += 1
            elif match['round'] == 2:
                round2_completed += 1

        match_display = ''
        if match['round'] == 1:
            match_display = f"QF {qf_counter}"
        elif match['round'] == 2:
            match_display = f"SF {sf_counter}"
        elif match['round'] == 3:
            match_display = match.get('match_display', f"Final {len(round3_matches) + 1}")

        match_data = {
            'round_number': match['round'],
            'match_display': match_display,
            'match_id': event_id,
            'match_uni_id': str(match['_id']),
            'player1_name': player1['name'] if player1 else 'TBD',
            'player1_house': player1['house_id1'] if player1 else 'TBD',
            'player2_name': player2['name'] if player2 else 'TBD',
            'player2_house': player2['house_id1'] if player2 else 'TBD',
            'score1': match.get('score1', '-'),
            'score2': match.get('score2', '-'),
            'winner_name': winner['name'] if winner else 'TBD'
        }
        match_list.append(match_data)

        if match['round'] == 3:
            round3_matches.append(match_data)

    round3_matches.sort(key=lambda x: x.get('match_display', ''))
    total_players = len(round0_nodes)
    expected_qf = total_players // 2 if total_players > 0 else 0
    expected_sf = expected_qf // 2 if expected_qf > 0 else 0

    event = core.events_collection.find_one({'_id': event_obj_id})

    return render_template('management_view_game_matches.html',
                         key=key,
                         matches=match_list,
                         round3_matches=round3_matches,
                         event_id=event_id,
                         event=event,
                         round1_completed=round1_completed,
                         round2_completed=round2_completed,
                         expected_qf=expected_qf,
                         expected_sf=expected_sf)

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
                            points = calculate_points(category, pos, player['house_id1'])
                            core.houses_collection.update_one(
                                {'_id': player['house_id1']},
                                {'$inc': {'points': -points}}
                            )

            event_obj_id = ObjectId(event_id)
            core.events_collection.delete_one({'_id': event_obj_id})

            for col in ['matches', 'team_matches', 'individual_heats', 'relay_teams', 'mixed_teams', 'mixed_finals', 'general_matches', 'archery_darts_qualifying', 'archery_darts_finals']:
                core.db[col].delete_many({'event_id': event_obj_id})

            flash('Event deleted successfully!', 'success')
            return redirect(url_for('management_events_list', key=key))

        name = request.form.get('name', '').strip()
        start_time = request.form.get('start_time', '').strip().replace('T', ' ')
        end_time = request.form.get('end_time', '').strip().replace('T', ' ')
        status = request.form.get('status')
        category = request.form.get('category')
        description = request.form.get('description', '').strip()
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
            'description': description,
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
                        points = calculate_points(category, pos, old['house_id1'])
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
                points = calculate_points(category, pos, player['house_id1'])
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

    houses = list(core.houses_collection.find().sort('points', -1))
    for h in houses:
        h['total_points'] = h.get('points', 0) + h.get('participation_points', 0)

    return render_template('management_house_rankings.html', key=key, houses=houses)

# ============= 发布时间设置 =============
@core.app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    if request.method == 'POST':
        new_time = request.form['release_time'].replace('T', ' ') + ':00'
        core.RELEASE_TIME = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
        flash(f'Release time updated!', 'success')
        return redirect(url_for('management_release_time', key=key))

    return render_template('management_release_time.html',
                         key=key,
                         current_time=core.RELEASE_TIME.strftime('%Y-%m-%d %H:%M:%S'),
                         now=datetime.now(),
                         release_time=core.RELEASE_TIME)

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
                points = calculate_points(category, pos, old['house_id1'])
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
        points = calculate_points(category, pos, player['house_id1'])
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
            'score': {'$ne': None}
        }))
        qualifiers.sort(key=lambda x: x['score'], reverse=True)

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

    return render_template('management_archery_darts_qualifying.html',
                         key=key,
                         event=event,
                         houses=houses,
                         scores=scores_map)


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
    for m in round2_matches:
        if m.get('winner_id'):
            winners.append(m['winner_id'])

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
                    'points_against': 0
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
        elif match.get('winner_id') == h2:
            standings[h2]['wins'] += 1
            if h1:
                standings[h1]['losses'] += 1

    ranked = list(standings.values())
    for row in ranked:
        row['diff'] = row['points_for'] - row['points_against']
        house = core.houses_collection.find_one({'_id': row['house_id']})
        row['house_name'] = house['name'] if house else row['house_id']

    if general_type == 'tennis':
        ranked.sort(key=lambda x: (x['wins'], x['house_name']), reverse=True)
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
                    set1_1 = request.form.get(f'set1_1_{match_id}', '')
                    set1_2 = request.form.get(f'set1_2_{match_id}', '')
                    set2_1 = request.form.get(f'set2_1_{match_id}', '')
                    set2_2 = request.form.get(f'set2_2_{match_id}', '')
                    set3_1 = request.form.get(f'set3_1_{match_id}', '')
                    set3_2 = request.form.get(f'set3_2_{match_id}', '')

                    if '' in [set1_1, set1_2, set2_1, set2_2]:
                        continue

                    s1 = (int(set1_1), int(set1_2))
                    s2 = (int(set2_1), int(set2_2))
                    s3 = None
                    if set3_1 != '' and set3_2 != '':
                        s3 = (int(set3_1), int(set3_2))

                    def _set_winner(a, b):
                        if a == b:
                            return None
                        return 1 if a > b else 2

                    wins1 = 0
                    wins2 = 0
                    for s in [s1, s2, s3]:
                        if not s:
                            continue
                        w = _set_winner(s[0], s[1])
                        if w is None:
                            flash('Badminton sets cannot be tied.', 'error')
                            return redirect(request.url)
                        if w == 1:
                            wins1 += 1
                        else:
                            wins2 += 1

                    if wins1 == wins2 or (wins1 < 2 and wins2 < 2):
                        flash('Badminton requires a winner (first to 2 sets).', 'error')
                        return redirect(request.url)

                    winner_id = match['house1_id'] if wins1 > wins2 else match['house2_id']
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed',
                            'score1': wins1,
                            'score2': wins2,
                            'set_scores': [s1, s2] + ([s3] if s3 else [])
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

                if event.get('general_type') == 'badminton':
                    if score1 > 21 or score2 > 21:
                        flash('Badminton Round 1 max is 21 points.', 'error')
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
                         matches=matches)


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
                    set1_1 = request.form.get(f'set1_1_{match_id}', '')
                    set1_2 = request.form.get(f'set1_2_{match_id}', '')
                    set2_1 = request.form.get(f'set2_1_{match_id}', '')
                    set2_2 = request.form.get(f'set2_2_{match_id}', '')
                    set3_1 = request.form.get(f'set3_1_{match_id}', '')
                    set3_2 = request.form.get(f'set3_2_{match_id}', '')

                    if '' in [set1_1, set1_2, set2_1, set2_2]:
                        continue

                    s1 = (int(set1_1), int(set1_2))
                    s2 = (int(set2_1), int(set2_2))
                    s3 = None
                    if set3_1 != '' and set3_2 != '':
                        s3 = (int(set3_1), int(set3_2))

                    def _set_winner(a, b):
                        if a == b:
                            return None
                        return 1 if a > b else 2

                    wins1 = 0
                    wins2 = 0
                    for s in [s1, s2, s3]:
                        if not s:
                            continue
                        w = _set_winner(s[0], s[1])
                        if w is None:
                            flash('Badminton sets cannot be tied.', 'error')
                            return redirect(request.url)
                        if w == 1:
                            wins1 += 1
                        else:
                            wins2 += 1

                    if wins1 == wins2 or (wins1 < 2 and wins2 < 2):
                        flash('Badminton requires a winner (first to 2 sets).', 'error')
                        return redirect(request.url)

                    winner_id = match['house1_id'] if wins1 > wins2 else match['house2_id']
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed',
                            'score1': wins1,
                            'score2': wins2,
                            'set_scores': [s1, s2] + ([s3] if s3 else [])
                        }}
                    )
                    continue

                if event.get('general_type') == 'tennis':
                    winner_id = request.form.get(f'winner_{match_id}')
                    loser_games_raw = request.form.get(f'loser_games_{match_id}', '')
                    if not winner_id or loser_games_raw == '':
                        continue
                    loser_games = int(loser_games_raw)
                    if loser_games < 0 or loser_games > 3:
                        flash('Tennis loser games must be 0–3.', 'error')
                        return redirect(request.url)
                    if winner_id == match['house1_id']:
                        score1, score2 = 4, loser_games
                    else:
                        score1, score2 = loser_games, 4
                    core.db['general_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'score1': score1,
                            'score2': score2,
                            'winner_id': winner_id,
                            'status': 'completed',
                            'set_scores': [(score1, score2)]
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
