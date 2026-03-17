# routes_sports.py - sport-specific routes
from flask import render_template, request, redirect, url_for, flash
from bson import ObjectId
from datetime import datetime
import core
from helpers import login_required

# ============= Football 专属路由 =============

def generate_football_round1_matches(event_id, teams):
    """生成 Round 1 的对阵（两个house合并成一队，进行7v7比赛）"""
    import random

    # 随机打乱队伍顺序
    shuffled = list(teams)
    random.shuffle(shuffled)

    matches = []
    # 每4个house组成两场比赛（A+B vs C+D）
    for i in range(0, len(shuffled), 4):
        if i + 3 < len(shuffled):
            # Team 1: house i 和 house i+1 合并
            team1_house1 = shuffled[i]
            team1_house2 = shuffled[i+1]
            # Team 2: house i+2 和 house i+3 合并
            team2_house1 = shuffled[i+2]
            team2_house2 = shuffled[i+3]

            # 创建合并队伍名称
            team1_name = f"{team1_house1['house_name']} + {team1_house2['house_name']}"
            team2_name = f"{team2_house1['house_name']} + {team2_house2['house_name']}"

            # 检查合并队伍是否全女生（两个house都是全女生）
            team1_is_all_girls = team1_house1['is_all_girls'] and team1_house2['is_all_girls']
            team2_is_all_girls = team2_house1['is_all_girls'] and team2_house2['is_all_girls']

            match = {
                'event_id': event_id,
                'round': 1,
                'team1_id': f"{team1_house1['house_id']}_{team1_house2['house_id']}",  # 组合ID
                'team1_name': team1_name,
                'team1_house1_id': team1_house1['house_id'],
                'team1_house1_name': team1_house1['house_name'],
                'team1_house2_id': team1_house2['house_id'],
                'team1_house2_name': team1_house2['house_name'],
                'team1_players': team1_house1['players'] + team1_house2['players'],  # 合并球员列表
                'team1_is_all_girls': team1_is_all_girls,

                'team2_id': f"{team2_house1['house_id']}_{team2_house2['house_id']}",
                'team2_name': team2_name,
                'team2_house1_id': team2_house1['house_id'],
                'team2_house1_name': team2_house1['house_name'],
                'team2_house2_id': team2_house2['house_id'],
                'team2_house2_name': team2_house2['house_name'],
                'team2_players': team2_house1['players'] + team2_house2['players'],
                'team2_is_all_girls': team2_is_all_girls,

                'score1': 0,
                'score2': 0,
                'female_goals1': 0,
                'female_goals2': 0,
                'total_score1': 0,
                'total_score2': 0,
                'winner_id': None,  # 胜者队伍的ID (team1_id 或 team2_id)
                'winner_house_ids': [],  # 胜者包含的两个house ID
                'status': 'scheduled',
                'created_at': datetime.utcnow()
            }
            matches.append(match)

    if matches:
        core.db['football_matches'].delete_many({'event_id': event_id, 'round': 1})
        core.db['football_matches'].insert_many(matches)

    return matches


@core.app.route('/<key>/management/fix-football/<string:event_id>/')
@login_required
def fix_football_event(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
        # 查看当前值
        event = core.events_collection.find_one({'_id': event_obj_id})

        # 强制设置为 football
        result = core.events_collection.update_one(
            {'_id': event_obj_id},
            {
                '$set': {
                    'event_type': 'team',
                    'team_sport': 'football'
                }
            }
        )

        if result.modified_count > 0:
            flash(f'✅ Fixed! Event is now football (was: {event.get("team_sport", "None")})', 'success')
        else:
            flash(f'No change needed. Current value: {event.get("team_sport", "None")}', 'info')

        return redirect(url_for('management_events_list', key=key))
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('management_events_list', key=key))

# 队伍注册（Round 1 需要合并队伍）
@core.app.route('/<key>/management/football/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_football_teams(key, event_id):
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
        # 保存每个house的队员名单
        teams_data = []
        for i in range(1, 13):  # 12个学院
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                players = []
                # 收集7名队员（至少3女）
                for j in range(1, 8):
                    player_name = request.form.get(f'team{i}_player{j}')
                    gender = request.form.get(f'team{i}_gender{j}')
                    if player_name:
                        player = core.players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'gender': gender,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = core.players_collection.insert_one(player_data)
                            player = {'_id': result.inserted_id, 'name': player_name, 'house_id1': house_id, 'gender': gender}

                        players.append({
                            'player_id': player['_id'],
                            'player_name': player['name'],
                            'gender': gender,
                            'position': j
                        })

                # 验证至少3名女生
                female_count = sum(1 for p in players if p['gender'] == 'female')
                if female_count < 3:
                    flash(f'House {house_id} needs at least 3 female players', 'error')
                    return redirect(url_for('management_football_teams', key=key, event_id=event_id))

                team_data = {
                    'event_id': event_obj_id,
                    'house_id': house_id,
                    'house_name': next((h['name'] for h in houses if h['_id'] == house_id), 'Unknown'),
                    'players': players,
                    'is_all_girls': all(p['gender'] == 'female' for p in players),
                    'round1_combined_with': None,  # Round 1 合并的队伍
                    'round2_qualified': False,
                    'status': 'registered',
                    'created_at': datetime.utcnow()
                }
                teams_data.append(team_data)

        if teams_data:
            core.db['football_teams'].delete_many({'event_id': event_obj_id})
            core.db['football_teams'].insert_many(teams_data)

            # 自动生成 Round 1 的对阵（随机配对）
            generate_football_round1_matches(event_obj_id, teams_data)

            flash(f'Successfully registered {len(teams_data)} teams! Round 1 matches generated.', 'success')

        return redirect(url_for('management_football_round1', key=key, event_id=event_id))

    registered_teams = list(core.db['football_teams'].find({'event_id': event_obj_id}))
    return render_template('management_football_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)


# Round 1 页面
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

    if request.method == 'POST':
        # 更新比分
        for key_name in request.form:
            if key_name.startswith('score1_'):
                match_id = key_name.replace('score1_', '')
                score1 = int(request.form[f'score1_{match_id}'])
                score2 = int(request.form[f'score2_{match_id}'])

                match = core.db['football_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 计算女生进球（假设有记录）
                    female_goals1 = int(request.form.get(f'female_goals1_{match_id}', 0))
                    female_goals2 = int(request.form.get(f'female_goals2_{match_id}', 0))

                    # 女生进球双倍
                    total_score1 = score1 + female_goals1  # 女生进球已经计入score1？
                    total_score2 = score2 + female_goals2

                    winner_id = match['team1_id'] if total_score1 > total_score2 else match['team2_id']

                    core.db['football_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'score1': score1,
                            'score2': score2,
                            'female_goals1': female_goals1,
                            'female_goals2': female_goals2,
                            'total_score1': total_score1,
                            'total_score2': total_score2,
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )

        # 所有比赛完成后，自动生成 Round 2
        all_completed = core.db['football_matches'].count_documents({
            'event_id': event_obj_id,
            'round': 1,
            'status': 'completed'
        }) == 6  # 12个队伍 → 6场比赛

        if all_completed:
            generate_football_round2_matches(event_obj_id)
            flash('Round 1 completed! Round 2 matches generated.', 'success')
            return redirect(url_for('management_football_round2', key=key, event_id=event_id))

        flash('Scores updated!', 'success')
        return redirect(url_for('management_football_round1', key=key, event_id=event_id))

    matches = list(core.db['football_matches'].find({'event_id': event_obj_id, 'round': 1}))
    return render_template('management_football_round1.html',
                         key=key,
                         event=event,
                         matches=matches)


def generate_football_round2_matches(event_id):
    """生成 Round 2 的对阵（分开成独立house，5v5）"""
    # 获取所有晋级的house
    qualified_houses = list(core.db['football_teams'].find({
        'event_id': event_id,
        'round2_qualified': True
    }))

    if len(qualified_houses) != 6:
        print(f"Error: Expected 6 qualified houses, got {len(qualified_houses)}")
        return []

    # 随机打乱顺序
    import random
    random.shuffle(qualified_houses)

    matches = []
    for i in range(0, len(qualified_houses), 2):
        if i + 1 < len(qualified_houses):
            team1 = qualified_houses[i]
            team2 = qualified_houses[i+1]

            match = {
                'event_id': event_id,
                'round': 2,
                'team1_id': team1['house_id'],
                'team1_name': team1['house_name'],
                'team1_is_all_girls': team1['is_all_girls'],
                'team2_id': team2['house_id'],
                'team2_name': team2['house_name'],
                'team2_is_all_girls': team2['is_all_girls'],
                'score1': 0,
                'score2': 0,
                'female_goals1': 0,
                'female_goals2': 0,
                'total_score1': 0,
                'total_score2': 0,
                'winner_id': None,
                'status': 'scheduled',
                'created_at': datetime.utcnow()
            }
            matches.append(match)

    if matches:
        # 删除旧的 Round 2 比赛（如果有）
        core.db['football_matches'].delete_many({'event_id': event_id, 'round': 2})
        # 插入新的比赛
        core.db['football_matches'].insert_many(matches)

    return matches

# Round 2 页面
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

    if request.method == 'POST':
        # 更新比分
        for key_name in request.form:
            if key_name.startswith('score1_'):
                match_id = key_name.replace('score1_', '')
                score1 = int(request.form[f'score1_{match_id}'])
                score2 = int(request.form[f'score2_{match_id}'])
                female_goals1 = int(request.form.get(f'female_goals1_{match_id}', 0))
                female_goals2 = int(request.form.get(f'female_goals2_{match_id}', 0))

                match = core.db['football_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 女生进球双倍
                    total_score1 = score1 + female_goals1
                    total_score2 = score2 + female_goals2

                    winner_id = match['team1_id'] if total_score1 > total_score2 else match['team2_id']

                    core.db['football_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'score1': score1,
                            'score2': score2,
                            'female_goals1': female_goals1,
                            'female_goals2': female_goals2,
                            'total_score1': total_score1,
                            'total_score2': total_score2,
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )

        all_completed = core.db['football_matches'].count_documents({
            'event_id': event_obj_id,
            'round': 2,
            'status': 'completed'
        }) == 3  # 6个队伍 → 3场比赛

        if all_completed:
            generate_football_finals(event_obj_id)
            flash('Round 2 completed! Finals generated.', 'success')
            return redirect(url_for('management_football_finals', key=key, event_id=event_id))

        flash('Scores updated!', 'success')
        return redirect(url_for('management_football_round2', key=key, event_id=event_id))

    matches = list(core.db['football_matches'].find({'event_id': event_obj_id, 'round': 2}))
    return render_template('management_football_round2.html',
                         key=key,
                         event=event,
                         matches=matches)


def generate_football_finals(event_id):
    """生成决赛（3队循环赛）"""
    # 获取 Round 2 的胜者
    round2_matches = list(core.db['football_matches'].find({
        'event_id': event_id,
        'round': 2,
        'status': 'completed'
    }))

    finalists = []
    for match in round2_matches:
        finalists.append(match['winner_id'])

    if len(finalists) != 3:
        return

    # 循环赛配对
    teams_info = []
    for team_id in finalists:
        team = core.db['football_teams'].find_one({'house_id': team_id, 'event_id': event_id})
        teams_info.append(team)

    finals_matches = [
        {
            'event_id': event_id,
            'round': 3,
            'match_num': 1,
            'team1_id': finalists[0],
            'team1_name': teams_info[0]['house_name'],
            'team1_is_all_girls': teams_info[0]['is_all_girls'],
            'team2_id': finalists[1],
            'team2_name': teams_info[1]['house_name'],
            'team2_is_all_girls': teams_info[1]['is_all_girls'],
            'score1': 0,
            'score2': 0,
            'status': 'scheduled'
        },
        {
            'event_id': event_id,
            'round': 3,
            'match_num': 2,
            'team1_id': finalists[0],
            'team1_name': teams_info[0]['house_name'],
            'team1_is_all_girls': teams_info[0]['is_all_girls'],
            'team2_id': finalists[2],
            'team2_name': teams_info[2]['house_name'],
            'team2_is_all_girls': teams_info[2]['is_all_girls'],
            'score1': 0,
            'score2': 0,
            'status': 'scheduled'
        },
        {
            'event_id': event_id,
            'round': 3,
            'match_num': 3,
            'team1_id': finalists[1],
            'team1_name': teams_info[1]['house_name'],
            'team1_is_all_girls': teams_info[1]['is_all_girls'],
            'team2_id': finalists[2],
            'team2_name': teams_info[2]['house_name'],
            'team2_is_all_girls': teams_info[2]['is_all_girls'],
            'score1': 0,
            'score2': 0,
            'status': 'scheduled'
        }
    ]

    core.db['football_matches'].insert_many(finals_matches)

# 决赛页面
@core.app.route('/<key>/management/football/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_football_finals(key, event_id):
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
        # 更新比分
        for key_name in request.form:
            if key_name.startswith('score1_'):
                match_id = key_name.replace('score1_', '')
                score1 = int(request.form[f'score1_{match_id}'])
                score2 = int(request.form[f'score2_{match_id}'])
                female_goals1 = int(request.form.get(f'female_goals1_{match_id}', 0))
                female_goals2 = int(request.form.get(f'female_goals2_{match_id}', 0))

                match = core.db['football_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    total_score1 = score1 + female_goals1
                    total_score2 = score2 + female_goals2

                    winner_id = match['team1_id'] if total_score1 > total_score2 else match['team2_id']

                    core.db['football_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'score1': score1,
                            'score2': score2,
                            'female_goals1': female_goals1,
                            'female_goals2': female_goals2,
                            'total_score1': total_score1,
                            'total_score2': total_score2,
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )

        flash('Scores updated!', 'success')
        return redirect(url_for('management_football_finals', key=key, event_id=event_id))

    matches = list(core.db['football_matches'].find({'event_id': event_obj_id, 'round': 3}).sort('match_num', 1))

    # 计算排名
    rankings = []
    if all(m['status'] == 'completed' for m in matches):
        team_points = {}
        for match in matches:
            if match['total_score1'] > match['total_score2']:
                team_points[match['team1_id']] = team_points.get(match['team1_id'], 0) + 3
                team_points[match['team2_id']] = team_points.get(match['team2_id'], 0) + 0
            elif match['total_score1'] < match['total_score2']:
                team_points[match['team1_id']] = team_points.get(match['team1_id'], 0) + 0
                team_points[match['team2_id']] = team_points.get(match['team2_id'], 0) + 3
            else:
                team_points[match['team1_id']] = team_points.get(match['team1_id'], 0) + 1
                team_points[match['team2_id']] = team_points.get(match['team2_id'], 0) + 1

        rankings = sorted(team_points.items(), key=lambda x: x[1], reverse=True)

    return render_template('management_football_finals.html',
                         key=key,
                         event=event,
                         matches=matches,
                         rankings=rankings)

# ============= 接力赛 =============
@core.app.route('/<key>/management/relay/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_relay_teams(key, event_id):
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
        teams_data = []
        for i in range(1, 13):
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                players = []
                for j in range(1, 5):
                    name = request.form.get(f'team{i}_player{j}')
                    if name:
                        player = core.players_collection.find_one({'name': name})
                        if not player:
                            data = {
                                'name': name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = core.players_collection.insert_one(data)
                            player = {'_id': result.inserted_id, 'name': name, 'house_id1': house_id}
                        players.append({
                            'player_id': player['_id'],
                            'player_name': player['name'],
                            'position': j
                        })

                if len(players) == 4:
                    team_data = {
                        'event_id': event_obj_id,
                        'house_id': house_id,
                        'house_name': next((h['name'] for h in houses if h['_id'] == house_id), 'Unknown'),
                        'players': players,
                        'lane': request.form.get(f'team{i}_lane', i),
                        'heat': request.form.get(f'team{i}_heat', 1),
                        'result_time': None,
                        'disqualified': False,
                        'status': 'registered',
                        'created_at': datetime.utcnow()
                    }
                    teams_data.append(team_data)

        if teams_data:
            core.db['relay_teams'].delete_many({'event_id': event_obj_id})
            core.db['relay_teams'].insert_many(teams_data)
            flash(f'Registered {len(teams_data)} teams!', 'success')

        return redirect(url_for('management_relay_teams', key=key, event_id=event_id))

    teams = list(core.db['relay_teams'].find({'event_id': event_obj_id}))
    return render_template('management_relay_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=teams)


@core.app.route('/<key>/management/relay/<string:event_id>/results/', methods=['GET', 'POST'])
@login_required
def management_relay_results(key, event_id):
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
        for key_name in request.form:
            if key_name.startswith('minutes_') or key_name.startswith('seconds_'):
                team_id = key_name.replace('minutes_', '').replace('seconds_', '')
                minutes = request.form.get(f'minutes_{team_id}', '')
                seconds = request.form.get(f'seconds_{team_id}', '')

                total = None
                if seconds:
                    s = float(seconds)
                    m = float(minutes) if minutes else 0
                    total = m * 60 + s

                dq = request.form.get(f'dq_{team_id}') == 'on'

                update = {
                    'disqualified': dq,
                    'status': 'completed' if total else 'registered'
                }
                if total is not None:
                    update['result_time'] = total

                core.db['relay_teams'].update_one(
                    {'_id': ObjectId(team_id)},
                    {'$set': update}
                )

        teams = list(core.db['relay_teams'].find({
            'event_id': event_obj_id,
            'disqualified': False,
            'result_time': {'$ne': None}
        }))
        teams.sort(key=lambda x: x['result_time'])

        for idx, team in enumerate(teams):
            core.db['relay_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'rank': idx + 1}}
            )

        flash('Results recorded!', 'success')
        return redirect(url_for('management_relay_results', key=key, event_id=event_id))

    teams = list(core.db['relay_teams'].find({'event_id': event_obj_id}).sort('heat', 1).sort('lane', 1))
    return render_template('management_relay_results.html',
                         key=key,
                         event=event,
                         teams=teams)

# ============= Dodgeball 专属路由 =============

@core.app.route('/<key>/management/dodgeball/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_dodgeball_teams(key, event_id):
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
        teams_data = []
        for i in range(1, 13):
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                players = []
                # 收集20名队员（10男10女）
                for j in range(1, 21):
                    player_name = request.form.get(f'team{i}_player{j}')
                    gender = request.form.get(f'team{i}_gender{j}')
                    if player_name:
                        player = core.players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'gender': gender,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = core.players_collection.insert_one(player_data)
                            player = {'_id': result.inserted_id, 'name': player_name, 'house_id1': house_id, 'gender': gender}

                        players.append({
                            'player_id': player['_id'],
                            'player_name': player['name'],
                            'gender': gender,
                            'position': j
                        })

                # 验证男女各10人
                male_count = sum(1 for p in players if p['gender'] == 'male')
                female_count = sum(1 for p in players if p['gender'] == 'female')
                if male_count != 10 or female_count != 10:
                    flash(f'House {house_id} needs exactly 10 male and 10 female players', 'error')
                    return redirect(url_for('management_dodgeball_teams', key=key, event_id=event_id))

                team_data = {
                    'event_id': event_obj_id,
                    'house_id': house_id,
                    'house_name': next((h['name'] for h in houses if h['_id'] == house_id), 'Unknown'),
                    'players': players,
                    'var_challenges_left': 1,  # 每队每场1次VAR挑战
                    'status': 'registered',
                    'created_at': datetime.utcnow()
                }
                teams_data.append(team_data)

        if teams_data:
            core.db['dodgeball_teams'].delete_many({'event_id': event_obj_id})
            core.db['dodgeball_teams'].insert_many(teams_data)

            # 生成随机对阵
            generate_dodgeball_matches(event_obj_id, teams_data)

            flash(f'Successfully registered {len(teams_data)} teams!', 'success')

        return redirect(url_for('management_dodgeball_matches', key=key, event_id=event_id))

    registered_teams = list(core.db['dodgeball_teams'].find({'event_id': event_obj_id}))
    return render_template('management_dodgeball_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)


def generate_dodgeball_matches(event_id, teams):
    """生成 Dodgeball 比赛对阵"""
    import random
    shuffled = list(teams)
    random.shuffle(shuffled)

    matches = []
    for i in range(0, len(shuffled), 2):
        if i + 1 < len(shuffled):
            match = {
                'event_id': event_id,
                'round': 1,
                'team1_id': shuffled[i]['house_id'],
                'team1_name': shuffled[i]['house_name'],
                'team2_id': shuffled[i+1]['house_id'],
                'team2_name': shuffled[i+1]['house_name'],
                'score1': 0,
                'score2': 0,
                'players_left1': 20,
                'players_left2': 20,
                'baseline_position': 'white',  # 初始白线
                'var_used1': False,
                'var_used2': False,
                'winner_id': None,
                'status': 'scheduled',
                'created_at': datetime.utcnow()
            }
            matches.append(match)

    if matches:
        core.db['dodgeball_matches'].delete_many({'event_id': event_id, 'round': 1})
        core.db['dodgeball_matches'].insert_many(matches)

    return matches


@core.app.route('/<key>/management/dodgeball/<string:event_id>/matches/', methods=['GET', 'POST'])
@login_required
def management_dodgeball_matches(key, event_id):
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
        for key_name in request.form:
            if key_name.startswith('players1_'):
                match_id = key_name.replace('players1_', '')
                players_left1 = int(request.form[f'players1_{match_id}'])
                players_left2 = int(request.form[f'players2_{match_id}'])
                baseline = request.form.get(f'baseline_{match_id}', 'white')
                var_used1 = request.form.get(f'var1_{match_id}') == 'on'
                var_used2 = request.form.get(f'var2_{match_id}') == 'on'

                match = core.db['dodgeball_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 确定胜者（没有玩家的一方输）
                    if players_left1 == 0:
                        winner_id = match['team2_id']
                    elif players_left2 == 0:
                        winner_id = match['team1_id']
                    else:
                        winner_id = None

                    core.db['dodgeball_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'players_left1': players_left1,
                            'players_left2': players_left2,
                            'baseline_position': baseline,
                            'var_used1': var_used1,
                            'var_used2': var_used2,
                            'winner_id': winner_id,
                            'status': 'completed' if winner_id else 'in_progress'
                        }}
                    )

        flash('Match status updated!', 'success')
        return redirect(url_for('management_dodgeball_matches', key=key, event_id=event_id))

    matches = list(core.db['dodgeball_matches'].find({'event_id': event_obj_id, 'round': 1}))
    return render_template('management_dodgeball_matches.html',
                         key=key,
                         event=event,
                         matches=matches)


@core.app.route('/<key>/management/dodgeball/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_dodgeball_finals(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    # 获取半决赛胜者
    round1_winners = list(core.db['dodgeball_matches'].find({
        'event_id': event_obj_id,
        'round': 1,
        'winner_id': {'$ne': None}
    }))

    finalists = [m['winner_id'] for m in round1_winners]

    if request.method == 'POST':
        # 处理决赛
        for key_name in request.form:
            if key_name.startswith('final_winner_'):
                match_index = key_name.replace('final_winner_', '')
                winner_id = request.form[key_name]

                core.db['dodgeball_matches'].update_one(
                    {'event_id': event_obj_id, 'round': 2, 'match_index': int(match_index)},
                    {'$set': {
                        'winner_id': winner_id,
                        'status': 'completed'
                    }}
                )

        flash('Finals updated!', 'success')
        return redirect(url_for('management_dodgeball_finals', key=key, event_id=event_id))

    return render_template('management_dodgeball_finals.html',
                         key=key,
                         event=event,
                         finalists=finalists)

# ============= Tug of War 专属路由 =============

@core.app.route('/<key>/management/tugofwar/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_tugofwar_teams(key, event_id):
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
        teams_data = []
        for i in range(1, 13):
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                players = []
                female_count = 0
                # 收集15名队员（至少7女）
                for j in range(1, 16):
                    player_name = request.form.get(f'team{i}_player{j}')
                    gender = request.form.get(f'team{i}_gender{j}')
                    if player_name:
                        player = core.players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'gender': gender,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = core.players_collection.insert_one(player_data)
                            player = {'_id': result.inserted_id, 'name': player_name, 'house_id1': house_id, 'gender': gender}

                        players.append({
                            'player_id': player['_id'],
                            'player_name': player['name'],
                            'gender': gender,
                            'position': j
                        })
                        if gender == 'female':
                            female_count += 1

                if len(players) != 15:
                    flash(f'House {house_id} needs exactly 15 players', 'error')
                    return redirect(url_for('management_tugofwar_teams', key=key, event_id=event_id))

                if female_count < 7:
                    flash(f'House {house_id} needs at least 7 female players', 'error')
                    return redirect(url_for('management_tugofwar_teams', key=key, event_id=event_id))

                team_data = {
                    'event_id': event_obj_id,
                    'house_id': house_id,
                    'house_name': next((h['name'] for h in houses if h['_id'] == house_id), 'Unknown'),
                    'players': players,
                    'female_count': female_count,
                    'status': 'registered',
                    'created_at': datetime.utcnow()
                }
                teams_data.append(team_data)

        if teams_data:
            core.db['tugofwar_teams'].delete_many({'event_id': event_obj_id})
            core.db['tugofwar_teams'].insert_many(teams_data)

            # 生成淘汰赛对阵
            generate_tugofwar_bracket(event_obj_id, teams_data)

            flash(f'Successfully registered {len(teams_data)} teams!', 'success')

        return redirect(url_for('management_tugofwar_bracket', key=key, event_id=event_id))

    registered_teams = list(core.db['tugofwar_teams'].find({'event_id': event_obj_id}))
    return render_template('management_tugofwar_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)


def generate_tugofwar_bracket(event_id, teams):
    """生成拔河淘汰赛对阵"""
    import random
    shuffled = list(teams)
    random.shuffle(shuffled)

    # 计算轮次
    num_teams = len(shuffled)
    rounds = []
    current_round = shuffled

    round_num = 1
    while len(current_round) > 1:
        round_matches = []
        next_round = []

        for i in range(0, len(current_round), 2):
            if i + 1 < len(current_round):
                match = {
                    'event_id': event_id,
                    'round': round_num,
                    'team1_id': current_round[i]['house_id'],
                    'team1_name': current_round[i]['house_name'],
                    'team2_id': current_round[i+1]['house_id'],
                    'team2_name': current_round[i+1]['house_name'],
                    'winner_id': None,
                    'status': 'scheduled',
                    'created_at': datetime.utcnow()
                }
                round_matches.append(match)
                next_round.append(None)  # 胜者位置
            else:
                # 轮空
                next_round.append(current_round[i]['house_id'])

        if round_matches:
            core.db['tugofwar_matches'].insert_many(round_matches)

        current_round = next_round
        round_num += 1


@core.app.route('/<key>/management/tugofwar/<string:event_id>/bracket/', methods=['GET', 'POST'])
@login_required
def management_tugofwar_bracket(key, event_id):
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
        for key_name in request.form:
            if key_name.startswith('winner_'):
                match_id = key_name.replace('winner_', '')
                winner_id = request.form[key_name]

                match = core.db['tugofwar_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    core.db['tugofwar_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )

                    # 更新下一轮
                    next_round_matches = core.db['tugofwar_matches'].find({
                        'event_id': event_obj_id,
                        'round': match['round'] + 1
                    }).sort('_id', 1)

                    next_matches = list(next_round_matches)
                    match_index = list(core.db['tugofwar_matches'].find({
                        'event_id': event_obj_id,
                        'round': match['round']
                    }).sort('_id', 1)).index(match)

                    if match_index < len(next_matches):
                        next_match = next_matches[match_index // 2]
                        if match_index % 2 == 0:
                            core.db['tugofwar_matches'].update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'team1_id': winner_id}}
                            )
                        else:
                            core.db['tugofwar_matches'].update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'team2_id': winner_id}}
                            )

        flash('Bracket updated!', 'success')
        return redirect(url_for('management_tugofwar_bracket', key=key, event_id=event_id))

    matches = list(core.db['tugofwar_matches'].find({'event_id': event_obj_id}).sort('round', 1).sort('_id', 1))

    # 按轮次分组
    rounds = {}
    for match in matches:
        if match['round'] not in rounds:
            rounds[match['round']] = []
        rounds[match['round']].append(match)

    return render_template('management_tugofwar_bracket.html',
                         key=key,
                         event=event,
                         rounds=rounds)

# ============= Arm Wrestling 专属路由 =============

@core.app.route('/<key>/management/armwrestling/<string:event_id>/bracket/', methods=['GET', 'POST'])
@login_required
def management_armwrestling_bracket(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    # 获取所有选手
    gender = event.get('gender', 'male')
    players = list(core.players_collection.find({'gender': gender}))

    if request.method == 'POST':
        # 创建淘汰赛
        player_ids = []
        for i in range(1, 13):
            player_id = request.form.get(f'player{i}')
            if player_id:
                player_ids.append(ObjectId(player_id))

        if len(player_ids) != 12:
            flash('Please select all 12 players', 'error')
            return redirect(url_for('management_armwrestling_bracket', key=key, event_id=event_id))

        # 创建比赛
        matches = []
        # 第一轮
        for i in range(0, 12, 2):
            match = {
                'event_id': event_obj_id,
                'round': 1,
                'player1_id': player_ids[i],
                'player2_id': player_ids[i+1],
                'winner_id': None,
                'status': 'scheduled',
                'created_at': datetime.utcnow()
            }
            matches.append(match)

        # 第二轮
        for i in range(0, 3):
            match = {
                'event_id': event_obj_id,
                'round': 2,
                'player1_id': None,
                'player2_id': None,
                'winner_id': None,
                'status': 'scheduled',
                'created_at': datetime.utcnow()
            }
            matches.append(match)

        # 决赛
        match = {
            'event_id': event_obj_id,
            'round': 3,
            'player1_id': None,
            'player2_id': None,
            'winner_id': None,
            'status': 'scheduled',
            'created_at': datetime.utcnow()
        }
        matches.append(match)

        core.db['armwrestling_matches'].delete_many({'event_id': event_obj_id})
        core.db['armwrestling_matches'].insert_many(matches)

        flash('Bracket created!', 'success')
        return redirect(url_for('management_armwrestling_bracket', key=key, event_id=event_id))

    # GET 请求
    matches = list(core.db['armwrestling_matches'].find({'event_id': event_obj_id}).sort('round', 1))

    # 获取选手信息
    for match in matches:
        if match.get('player1_id'):
            player = core.players_collection.find_one({'_id': match['player1_id']})
            if player:
                match['player1_name'] = player['name']
                match['player1_house'] = player['house_id1']
        if match.get('player2_id'):
            player = core.players_collection.find_one({'_id': match['player2_id']})
            if player:
                match['player2_name'] = player['name']
                match['player2_house'] = player['house_id1']
        if match.get('winner_id'):
            winner = core.players_collection.find_one({'_id': match['winner_id']})
            if winner:
                match['winner_name'] = winner['name']

    # 按轮次分组
    rounds = {}
    for match in matches:
        if match['round'] not in rounds:
            rounds[match['round']] = []
        rounds[match['round']].append(match)

    return render_template('management_armwrestling_bracket.html',
                         key=key,
                         event=event,
                         rounds=rounds,
                         players=players)


# ============= Darts 专属路由 =============

@core.app.route('/<key>/management/darts/<string:event_id>/qualifying/', methods=['GET', 'POST'])
@login_required
def management_darts_qualifying(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    gender = event.get('gender', 'male')

    if request.method == 'POST':
        # 记录排位赛成绩
        for key_name in request.form:
            if key_name.startswith('score_'):
                player_id = key_name.replace('score_', '')
                score = int(request.form[key_name])

                core.db['darts_qualifying'].update_one(
                    {'event_id': event_obj_id, 'player_id': ObjectId(player_id)},
                    {'$set': {
                        'qualifying_score': score,
                        'status': 'completed'
                    }},
                    upsert=True
                )

        # 计算排名
        qualifiers = list(core.db['darts_qualifying'].find({
            'event_id': event_obj_id,
            'qualifying_score': {'$ne': None}
        }).sort('qualifying_score', -1))

        # 前4名晋级
        for idx, q in enumerate(qualifiers[:4]):
            core.db['darts_qualifying'].update_one(
                {'_id': q['_id']},
                {'$set': {'rank': idx + 1, 'qualified': True}}
            )

        # 生成决赛对阵
        if len(qualifiers) >= 4:
            finals_matches = [
                {
                    'event_id': event_obj_id,
                    'round': 'semi1',
                    'player1_id': qualifiers[0]['player_id'],
                    'player2_id': qualifiers[3]['player_id'],
                    'score1': 301,
                    'score2': 301,
                    'winner_id': None,
                    'status': 'scheduled'
                },
                {
                    'event_id': event_obj_id,
                    'round': 'semi2',
                    'player1_id': qualifiers[1]['player_id'],
                    'player2_id': qualifiers[2]['player_id'],
                    'score1': 301,
                    'score2': 301,
                    'winner_id': None,
                    'status': 'scheduled'
                }
            ]
            core.db['darts_finals'].delete_many({'event_id': event_obj_id})
            core.db['darts_finals'].insert_many(finals_matches)

        flash('Qualifying scores recorded!', 'success')
        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))

    # GET 请求
    players = list(core.players_collection.find({'gender': gender}))
    qualifying_scores = list(core.db['darts_qualifying'].find({'event_id': event_obj_id}))

    # 创建成绩字典
    scores_dict = {str(q['player_id']): q['qualifying_score'] for q in qualifying_scores}

    return render_template('management_darts_qualifying.html',
                         key=key,
                         event=event,
                         players=players,
                         scores=scores_dict)


@core.app.route('/<key>/management/darts/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_darts_finals(key, event_id):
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
        # 更新飞镖分数
        for key_name in request.form:
            if key_name.startswith('score1_'):
                match_id = key_name.replace('score1_', '')
                score1 = int(request.form[f'score1_{match_id}'])
                score2 = int(request.form[f'score2_{match_id}'])
                
                match = core.db['darts_finals'].find_one({'_id': ObjectId(match_id)})
                if match:
                    if score1 < 0 or score2 < 0 or score1 > 301 or score2 > 301:
                        flash('Scores must be between 0 and 301 (exact zero to win).', 'error')
                        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))
                    if score1 == 0 and score2 == 0:
                        flash('Scores cannot both be 0.', 'error')
                        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))

                    # 检查是否有人获胜（精确到0）
                    winner_id = None
                    if score1 == 0 and score2 > 0:
                        winner_id = match['player1_id']
                    elif score2 == 0 and score1 > 0:
                        winner_id = match['player2_id']
                    else:
                        flash('Finals require one side to reach exactly 0. No winner recorded.', 'error')
                        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))

                    core.db['darts_finals'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'score1': score1,
                            'score2': score2,
                            'winner_id': winner_id,
                            'status': 'completed' if winner_id else 'in_progress'
                        }}
                    )

                    # 如果是半决赛，更新决赛
                    if match['round'] in ['semi1', 'semi2'] and winner_id:
                        final_match = core.db['darts_finals'].find_one({
                            'event_id': event_obj_id,
                            'round': 'final'
                        })

                        if not final_match:
                            # 创建决赛
                            semi1 = core.db['darts_finals'].find_one({'event_id': event_obj_id, 'round': 'semi1'})
                            semi2 = core.db['darts_finals'].find_one({'event_id': event_obj_id, 'round': 'semi2'})

                            if semi1 and semi1.get('winner_id') and semi2 and semi2.get('winner_id'):
                                bronze_match = {
                                    'event_id': event_obj_id,
                                    'round': 'bronze',
                                    'player1_id': semi1['player1_id'] if semi1['winner_id'] == semi1['player2_id'] else semi1['player2_id'],
                                    'player2_id': semi2['player1_id'] if semi2['winner_id'] == semi2['player2_id'] else semi2['player2_id'],
                                    'score1': 301,
                                    'score2': 301,
                                    'winner_id': None,
                                    'status': 'scheduled'
                                }
                                gold_match = {
                                    'event_id': event_obj_id,
                                    'round': 'gold',
                                    'player1_id': semi1['winner_id'],
                                    'player2_id': semi2['winner_id'],
                                    'score1': 301,
                                    'score2': 301,
                                    'winner_id': None,
                                    'status': 'scheduled'
                                }
                                core.db['darts_finals'].insert_many([bronze_match, gold_match])

        flash('Scores updated!', 'success')
        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))

    finals = list(core.db['darts_finals'].find({'event_id': event_obj_id}))

    # 获取选手信息
    for match in finals:
        if match.get('player1_id'):
            player = core.players_collection.find_one({'_id': match['player1_id']})
            if player:
                match['player1_name'] = player['name']
                match['player1_house'] = player['house_id1']
        if match.get('player2_id'):
            player = core.players_collection.find_one({'_id': match['player2_id']})
            if player:
                match['player2_name'] = player['name']
                match['player2_house'] = player['house_id1']

    return render_template('management_darts_finals.html',
                         key=key,
                         event=event,
                         finals=finals)

# ============= Eating Contest 专属路由 =============

@core.app.route('/<key>/management/eating/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_eating_round1(key, event_id):
    return management_eating_round(key, event_id, 1)


@core.app.route('/<key>/management/eating/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_eating_round2(key, event_id):
    return management_eating_round(key, event_id, 2)


@core.app.route('/<key>/management/eating/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_eating_round3(key, event_id):
    return management_eating_round(key, event_id, 3)


def management_eating_round(key, event_id, round_num):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    # 获取所有学院（每个学院1名选手）
    houses = list(core.houses_collection.find().sort('name', 1))

    if request.method == 'POST':
        # 记录本轮成绩
        for key_name in request.form:
            if key_name.startswith('rank_'):
                house_id = key_name.replace('rank_', '')
                rank = int(request.form[key_name])

                # 计算得分（第一名12分，最后一名1分）
                points = 13 - rank  # 12 -> 1

                # 更新或创建本轮记录
                core.db['eating_rounds'].update_one(
                    {
                        'event_id': event_obj_id,
                        'round': round_num,
                        'house_id': house_id
                    },
                    {'$set': {
                        'rank': rank,
                        'points': points,
                        'status': 'completed'
                    }},
                    upsert=True
                )

        flash(f'Round {round_num} results recorded!', 'success')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    # 获取本轮已有成绩
    existing_results = list(core.db['eating_rounds'].find({
        'event_id': event_obj_id,
        'round': round_num
    }))

    results_dict = {r['house_id']: r['rank'] for r in existing_results}

    return render_template('management_eating_round.html',
                         key=key,
                         event=event,
                         round_num=round_num,
                         houses=houses,
                         results=results_dict)


@core.app.route('/<key>/management/eating/<string:event_id>/rankings/')
@login_required
def management_eating_rankings(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    # 计算总积分
    all_results = list(core.db['eating_rounds'].find({'event_id': event_obj_id}))

    house_points = {}
    for result in all_results:
        house_id = result['house_id']
        if house_id not in house_points:
            house_points[house_id] = 0
        house_points[house_id] += result.get('points', 0)

    # 获取学院信息并排序
    rankings = []
    for house_id, points in house_points.items():
        house = core.houses_collection.find_one({'_id': house_id})
        if house:
            rankings.append({
                'house_name': house['name'],
                'house_color': house['color'],
                'total_points': points
            })

    rankings.sort(key=lambda x: x['total_points'], reverse=True)

    return render_template('management_eating_rankings.html',
                         key=key,
                         event=event,
                         rankings=rankings)
