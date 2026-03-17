# helpers.py - shared helpers and decorators
from functools import wraps
from datetime import datetime
from bson import ObjectId
from flask import redirect, url_for
import core

# ============= 淘汰赛创建函数 =============
def create_matches_from_ids(player_ids, info_id):
    """创建淘汰赛对阵"""
    print(f"🎯 Creating tournament bracket with {len(player_ids)} players for event {info_id}")

    player_objects = []
    for pid in player_ids:
        if isinstance(pid, str):
            player_objects.append(ObjectId(pid))
        else:
            player_objects.append(pid)

    # ROUND 0: 初始节点
    round0_matches = []
    for i, player_id in enumerate(player_objects):
        match = {
            'event_id': info_id,
            'round': 0,
            'winner_id': player_id,
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'last_match1_id': None,
            'last_match2_id': None,
            'position': i,
            'created_at': datetime.utcnow()
        }
        result = core.matches_collection.insert_one(match)
        round0_matches.append(result.inserted_id)

    # ROUND 1: 四分之一决赛
    round1_matches = []
    for i in range(0, len(round0_matches), 2):
        if i + 1 < len(round0_matches):
            match = {
                'event_id': info_id,
                'round': 1,
                'last_match1_id': round0_matches[i],
                'last_match2_id': round0_matches[i + 1],
                'player1_id': None,
                'player2_id': None,
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'match_number': i//2 + 1,
                'created_at': datetime.utcnow()
            }
            result = core.matches_collection.insert_one(match)
            round1_matches.append(result.inserted_id)

    # ROUND 2: 半决赛
    round2_matches = []
    semi_pairs = [(0,1), (2,3), (4,5)]
    for pair_index, (idx1, idx2) in enumerate(semi_pairs):
        if idx1 < len(round1_matches) and idx2 < len(round1_matches):
            semi = {
                'event_id': info_id,
                'round': 2,
                'last_match1_id': round1_matches[idx1],
                'last_match2_id': round1_matches[idx2],
                'player1_id': None,
                'player2_id': None,
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'match_type': f'semi_final_{pair_index + 1}',
                'match_number': pair_index + 1,
                'created_at': datetime.utcnow()
            }
            result = core.matches_collection.insert_one(semi)
            round2_matches.append(result.inserted_id)

    # ROUND 3: 循环赛
    round3_matches = []
    if len(round2_matches) == 3:
        round3_match1 = {
            'event_id': info_id,
            'round': 3,
            'last_match1_id': round2_matches[0],
            'last_match2_id': round2_matches[1],
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'winner_id': None,
            'match_type': 'round_robin_1',
            'match_display': 'Final A',
            'created_at': datetime.utcnow()
        }
        result1 = core.matches_collection.insert_one(round3_match1)
        round3_matches.append(result1.inserted_id)

        round3_match2 = {
            'event_id': info_id,
            'round': 3,
            'last_match1_id': round2_matches[0],
            'last_match2_id': round2_matches[2],
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'winner_id': None,
            'match_type': 'round_robin_2',
            'match_display': 'Final B',
            'created_at': datetime.utcnow()
        }
        result2 = core.matches_collection.insert_one(round3_match2)
        round3_matches.append(result2.inserted_id)

        round3_match3 = {
            'event_id': info_id,
            'round': 3,
            'last_match1_id': round2_matches[1],
            'last_match2_id': round2_matches[2],
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'winner_id': None,
            'match_type': 'round_robin_3',
            'match_display': 'Final C',
            'created_at': datetime.utcnow()
        }
        result3 = core.matches_collection.insert_one(round3_match3)
        round3_matches.append(result3.inserted_id)

    return round1_matches, round2_matches, round3_matches

# ============= 辅助函数 =============
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        key = kwargs.get('key')
        if key != core.app.secret_key:
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function


def calculate_points(category, position, house_id):
    """计算积分"""
    points_table = {
        'Individual': {'1st': 25, '2nd': 20, '3rd': 15},
        'Team': {'1st': 50, '2nd': 45, '3rd': 40},
        'House': {'1st': 75, '2nd': 65, '3rd': 55}
    }
    base_points = points_table.get(category, points_table['Individual'])[position]
    return base_points


def calculate_total_points(house):
    return house.get('points', 0) + house.get('participation_points', 0)


def is_third_day_released():
    return datetime.now() >= core.RELEASE_TIME
