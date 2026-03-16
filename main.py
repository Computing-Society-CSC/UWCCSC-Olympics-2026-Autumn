# main.py - CSC Olympics 2026 后端完整代码
from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
from functools import wraps
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import atexit

# 加载环境变量
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'your-secret-key')

# MongoDB 连接
MONGODB_URI = os.getenv('MONGODB_URI', 'mongodb+srv://Olympics:your-secret-key@cluster0.oxulaan.mongodb.net/olympics2026?retryWrites=true&w=majority')
client = MongoClient(MONGODB_URI)
db = client['olympics2026']

# 集合
houses_collection = db['houses']
players_collection = db['players']
events_collection = db['events']
matches_collection = db['matches']

# ============= 第三天成绩发布时间配置 =============
EVENT_DATES = {
    'day1': '2026-04-10',
    'day2': '2026-04-11', 
    'day3': '2026-04-12'
}

THIRD_DAY_RELEASE_TIME = os.getenv('THIRD_DAY_RELEASE_TIME', "2026-04-12 20:00:00")
RELEASE_TIME = datetime.strptime(THIRD_DAY_RELEASE_TIME, '%Y-%m-%d %H:%M:%S')

# ============= 定时更新比赛状态 =============
def update_match_status():
    with app.app_context():
        now = datetime.now()
        current_time = now.strftime('%Y-%m-%d %H:%M')
        
        events_collection.update_many(
            {
                'start_time': {'$lte': current_time},
                'end_time': {'$gte': current_time},
                'status': 0
            },
            {'$set': {'status': 1}}
        )
        
        events_collection.update_many(
            {
                'end_time': {'$lt': current_time},
                'status': {'$ne': 2}
            },
            {'$set': {'status': 2}}
        )
        
        print(f"[{now}] Match status updated automatically")

# 启动定时任务
scheduler = BackgroundScheduler()
scheduler.start()
scheduler.add_job(
    func=update_match_status,
    trigger=IntervalTrigger(minutes=1),
    id='update_match_status',
    name='Update match status every minute',
    replace_existing=True
)
atexit.register(lambda: scheduler.shutdown())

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
        result = matches_collection.insert_one(match)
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
            result = matches_collection.insert_one(match)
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
            result = matches_collection.insert_one(semi)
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
        result1 = matches_collection.insert_one(round3_match1)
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
        result2 = matches_collection.insert_one(round3_match2)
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
        result3 = matches_collection.insert_one(round3_match3)
        round3_matches.append(result3.inserted_id)
    
    return round1_matches, round2_matches, round3_matches

# ============= 初始化默认数据 =============
def init_default_data():
    default_houses = [
        {"_id": "A3", "name": "Bari", "color": "#FFD733", "points": 0, "participation_points": 0, "color_name": "Gold"},
        {"_id": "A4", "name": "Ikhaya", "color": "#FFFFFF", "points": 0, "participation_points": 0, "color_name": "White"},
        {"_id": "A5", "name": "Ruka", "color": "#14B4B7", "points": 0, "participation_points": 0, "color_name": "Teal"},
        {"_id": "A6", "name": "Meraki", "color": "#0B7FCF", "points": 0, "participation_points": 0, "color_name": "Blue"},
        {"_id": "B3", "name": "Baile", "color": "#0F5D10", "points": 0, "participation_points": 0, "color_name": "Green"},
        {"_id": "B4", "name": "Hogan", "color": "#7D0D0D", "points": 0, "participation_points": 0, "color_name": "Maroon"},
        {"_id": "B5", "name": "Heimat", "color": "#4F0606", "points": 0, "participation_points": 0, "color_name": "Burgundy"},
        {"_id": "C3", "name": "Bandele", "color": "#620071", "points": 0, "participation_points": 0, "color_name": "Purple"},
        {"_id": "C4", "name": "Bayt", "color": "#0B8FAD", "points": 0, "participation_points": 0, "color_name": "Cyan"},
        {"_id": "C5", "name": "Efie", "color": "#E78715", "points": 0, "participation_points": 0, "color_name": "Orange"},
        {"_id": "C6", "name": "Ohana", "color": "#EF5DC7", "points": 0, "participation_points": 0, "color_name": "Pink"},
        {"_id": "F0", "name": "Faculty Team", "color": "#000000", "points": 0, "participation_points": 0, "color_name": "Black"},
    ]
    
    for house in default_houses:
        if not houses_collection.find_one({"_id": house["_id"]}):
            houses_collection.insert_one(house)
    
    houses = houses_collection.find()
    for house in houses:
        if not players_collection.find_one({"house_id1": house["_id"]}):
            players_collection.insert_one({
                "name": f"{house['_id']} {house['name']}",
                "medals": 0,
                "house_id1": house["_id"],
                "house_id2": None,
                "created_at": datetime.utcnow()
            })

# 在 init_collections 函数中添加新集合
def init_collections():
    """初始化所有必要的集合"""
    collections = [
        'team_matches', 'individual_heats', 'relay_teams', 
        'mixed_teams', 'mixed_finals', 'football_teams', 
        'football_matches', 'dodgeball_teams', 'dodgeball_matches',
        'tugofwar_teams', 'tugofwar_matches', 'armwrestling_matches',
        'darts_qualifying', 'darts_finals', 'eating_rounds'
    ]
    for col in collections:
        if col not in db.list_collection_names():
            db.create_collection(col)
    print("✅ All collections initialized")

with app.app_context():
    init_default_data()
    init_collections()

# ============= 辅助函数 =============
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        key = kwargs.get('key')
        if key != app.secret_key:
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
    return datetime.now() >= RELEASE_TIME

# ============= 公开路由 =============
@app.route('/')
@app.route('/home')
def home():
    houses = list(houses_collection.find().sort('points', -1))
    for house in houses:
        house['total_points'] = house.get('points', 0) + house.get('participation_points', 0)
    houses.sort(key=lambda x: x['total_points'], reverse=True)
    
    top_3_houses = []
    for idx, house in enumerate(houses[:3]):
        top_3_houses.append({
            'rank': idx + 1,
            'name': house['name'],
            'points': house['total_points'],
            'competition_points': house.get('points', 0),
            'participation_points': house.get('participation_points', 0),
            'color_name': house.get('color_name', 'House')
        })
    
    today = datetime.now().strftime('%Y-%m-%d')
    today_display = datetime.now().strftime('%A, %B %d')
    is_third_day = today == EVENT_DATES['day3']
    third_day_released = is_third_day_released()
    
    if is_third_day and not third_day_released:
        today_events = list(events_collection.find({
            'start_time': {'$regex': f'^{today}'},
            'status': {'$ne': 2}
        }).sort('start_time', 1))
        flash_message = "🏆 Third day results will be revealed at the closing ceremony tonight!"
    else:
        today_events = list(events_collection.find({
            'start_time': {'$regex': f'^{today}'}
        }).sort('start_time', 1))
        flash_message = None
    
    return render_template('home.html',
                         top_3_houses=top_3_houses,
                         today_date=today_display,
                         today_events=today_events,
                         flash_message=flash_message,
                         is_third_day=is_third_day,
                         third_day_released=third_day_released)

@app.route('/about/')
def about():
    return render_template('about.html', route='about')

@app.route('/show-key')
def show_key():
    return f"Current secret key is: {app.secret_key}"

@app.route('/timetable/')
def timetable():
    events = list(events_collection.find().sort('start_time', 1))
    timetable_data = {}
    for event in events:
        date = event.get('start_time', '').split(' ')[0]
        if date not in timetable_data:
            timetable_data[date] = []
        timetable_data[date].append(event)
    return render_template('timetable.html', timetable_data=timetable_data, route='timetable')

@app.route('/houses_status/')
def houses_status():
    houses = list(houses_collection.find().sort('points', -1))
    today = datetime.now().strftime('%Y-%m-%d')
    is_third_day = today == EVENT_DATES['day3']
    third_day_released = is_third_day_released()
    
    house_rankings = []
    color_map = {}
    
    if is_third_day and not third_day_released:
        for idx, house in enumerate(houses):
            house_rankings.append({
                'rank': '?',
                'name': house['name'],
                'points': '🔒 TBD',
                'total_points': '🔒 TBD',
                'participation_points': house.get('participation_points', 0)
            })
            color_map[house['name']] = house['color']
        flash_message = "🏆 Final house rankings will be revealed at the closing ceremony tonight!"
    else:
        for idx, house in enumerate(houses):
            total_points = calculate_total_points(house)
            house_rankings.append({
                'rank': idx + 1,
                'name': house['name'],
                'points': house['points'],
                'participation_points': house.get('participation_points', 0),
                'total_points': total_points
            })
            color_map[house['name']] = house['color']
        flash_message = None
    
    return render_template('houses_status.html', 
                         house_rankings=house_rankings, 
                         color_map=color_map,
                         flash_message=flash_message)

@app.route('/<int:event_id>/')
def event_view(event_id):
    event = events_collection.find_one({'_id': event_id})
    if not event:
        return render_template('404.html'), 404
    
    top_3 = []
    for pos in ['1st', '2nd', '3rd']:
        player_id = event.get(f'manual_{pos}_player_id')
        if player_id:
            player = players_collection.find_one({'_id': player_id})
            top_3.append(player)
        else:
            top_3.append(None)
    
    matches = list(matches_collection.find({'event_id': event_id}).sort('round', 1))
    rounds = {}
    for match in matches:
        round_num = match.get('round', 0)
        if round_num not in rounds:
            rounds[round_num] = []
        rounds[round_num].append(match)
    
    round_matches_list = [rounds[i] for i in sorted(rounds.keys()) if i > 0]
    
    context = {
        'event': event,
        'manual_3places': top_3,
        'round_matches_list': round_matches_list,
        'route': 'event_view',
        'is_football': 'Football' in event.get('name', '')
    }
    
    return render_template('match_view.html', **context)

# ============= API 路由 =============
@app.route('/autocomplete/players', methods=['GET'])
def autocomplete_players():
    query = request.args.get('q', '')
    players = list(players_collection.find(
        {'name': {'$regex': query, '$options': 'i'}}
    ).limit(5))
    return jsonify([p['name'] for p in players])

# ============= 管理路由 =============
@app.route('/<key>/management/')
@login_required
def management_home(key):
    return render_template('management_home.html', key=key)

# ============= 赛事列表页面 =============
@app.route('/<key>/management/events/', methods=['GET', 'POST'])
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
        events_collection.insert_one(new_event)
        flash('Match created successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))
    
    events = list(events_collection.find().sort('start_time', -1))
    events_summary = []
    for event in events:
        winner_name = None
        if event.get('manual_1st_player_id'):
            winner = players_collection.find_one({'_id': event['manual_1st_player_id']})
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
            'winner': winner_name,
            'qualification': event.get('qualification', None)
        })
    
    return render_template('management_events_list.html', key=key, events=events_summary)

# ============= 创建赛事页面 =============
@app.route('/<key>/management/create-event/', methods=['GET', 'POST'])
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
        
        events_collection.insert_one(new_event)
        flash('Event created successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))
    
    return render_template('management_create_event.html', key=key)

# ============= Mixed Team 队伍注册 =============
@app.route('/<key>/management/mixed/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_mixed_teams(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    
    if request.method == 'POST':
        teams_data = []
        for i in range(1, 13):
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                players = []
                for j in range(1, 3):
                    player_name = request.form.get(f'team{i}_player{j}')
                    if player_name:
                        player = players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = players_collection.insert_one(player_data)
                            player = {'_id': result.inserted_id, 'name': player_name, 'house_id1': house_id}
                        
                        players.append({
                            'player_id': player['_id'],
                            'player_name': player['name'],
                            'position': j
                        })
                
                if len(players) == 2:
                    team_data = {
                        'event_id': event_obj_id,
                        'house_id': house_id,
                        'house_name': next((h['name'] for h in houses if h['_id'] == house_id), 'Unknown'),
                        'players': players,
                        'qualifying_score': 0,
                        'qualifying_rank': None,
                        'status': 'registered',
                        'created_at': datetime.utcnow()
                    }
                    teams_data.append(team_data)
        
        if teams_data:
            db['mixed_teams'].delete_many({'event_id': event_obj_id})
            db['mixed_teams'].insert_many(teams_data)
            flash(f'Successfully registered {len(teams_data)} houses!', 'success')
        
        return redirect(url_for('management_mixed_teams', key=key, event_id=event_id))
    
    registered_teams = list(db['mixed_teams'].find({'event_id': event_obj_id}))
    return render_template('management_mixed_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)

# ============= 射箭排位赛 =============
@app.route('/<key>/management/mixed/<string:event_id>/qualifying/', methods=['GET', 'POST'])
@login_required
def management_mixed_qualifying(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if event.get('mixed_type') != 'archery_team':
        flash('This page is only for Archery events', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if request.method == 'POST':
        for key_name in request.form:
            if key_name.startswith('score_'):
                team_id = key_name.replace('score_', '')
                score = int(request.form[key_name])
                db['mixed_teams'].update_one(
                    {'_id': ObjectId(team_id)},
                    {'$set': {'qualifying_score': score}}
                )
        
        teams = list(db['mixed_teams'].find({
            'event_id': event_obj_id,
            'qualifying_score': {'$gt': 0}
        }))
        teams.sort(key=lambda x: x['qualifying_score'], reverse=True)
        
        for idx, team in enumerate(teams):
            db['mixed_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'qualifying_rank': idx + 1}}
            )
        
        flash('Qualifying scores recorded!', 'success')
        return redirect(url_for('management_mixed_qualifying', key=key, event_id=event_id))
    
    teams = list(db['mixed_teams'].find({'event_id': event_obj_id}).sort('house_name', 1))
    return render_template('management_mixed_qualifying.html',
                         key=key,
                         event=event,
                         teams=teams)

# ============= 皮划艇成绩 =============
@app.route('/<key>/management/mixed/<string:event_id>/kayak-results/', methods=['GET', 'POST'])
@login_required
def management_mixed_kayak_results(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if event.get('mixed_type') != 'kayak':
        flash('This page is only for Kayak events', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if request.method == 'POST':
        for key_name in request.form:
            if key_name.startswith('minutes_') or key_name.startswith('seconds_'):
                team_id = key_name.replace('minutes_', '').replace('seconds_', '')
                minutes_key = f'minutes_{team_id}'
                seconds_key = f'seconds_{team_id}'
                
                minutes_str = request.form.get(minutes_key, '')
                seconds_str = request.form.get(seconds_key, '')
                
                total_seconds = None
                if seconds_str:
                    seconds = float(seconds_str)
                    minutes = float(minutes_str) if minutes_str else 0
                    total_seconds = minutes * 60 + seconds
                
                disqualified = request.form.get(f'dq_{team_id}') == 'on'
                
                update_data = {
                    'disqualified': disqualified,
                    'status': 'completed' if total_seconds else 'registered'
                }
                
                if total_seconds is not None:
                    update_data['result_time'] = total_seconds
                
                db['mixed_teams'].update_one(
                    {'_id': ObjectId(team_id)},
                    {'$set': update_data}
                )
        
        teams = list(db['mixed_teams'].find({
            'event_id': event_obj_id,
            'disqualified': False,
            'result_time': {'$ne': None}
        }))
        teams.sort(key=lambda x: x['result_time'])
        
        for idx, team in enumerate(teams):
            db['mixed_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'rank': idx + 1}}
            )
        
        flash('Results recorded!', 'success')
        return redirect(url_for('management_mixed_kayak_results', key=key, event_id=event_id))
    
    teams = list(db['mixed_teams'].find({'event_id': event_obj_id}).sort('house_name', 1))
    return render_template('management_mixed_kayak_results.html',
                         key=key,
                         event=event,
                         teams=teams)

# ============= 射箭决赛 =============
@app.route('/<key>/management/mixed/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_mixed_finals(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if event.get('mixed_type') != 'archery_team':
        flash('This page is only for Archery events', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    qualified_teams = list(db['mixed_teams'].find({
        'event_id': event_obj_id,
        'qualifying_rank': {'$lte': 4}
    }).sort('qualifying_rank', 1))
    
    if request.method == 'POST':
        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))
        
        db['mixed_finals'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {
                'score1': score1,
                'score2': score2,
                'status': 'completed'
            }}
        )
        
        match = db['mixed_finals'].find_one({'_id': ObjectId(match_id)})
        winner_id = match['team1_id'] if score1 > score2 else match['team2_id']
        
        db['mixed_finals'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {'winner_id': winner_id}}
        )
        
        if match['round'] in ['semi_final_1', 'semi_final_2']:
            winner_team = db['mixed_teams'].find_one({'_id': winner_id})
            loser_id = match['team2_id'] if winner_id == match['team1_id'] else match['team1_id']
            loser_team = db['mixed_teams'].find_one({'_id': loser_id})
            
            if match['round'] == 'semi_final_1':
                db['mixed_finals'].update_one(
                    {'event_id': event_obj_id, 'round': 'gold_final'},
                    {'$set': {
                        'team1_id': winner_id,
                        'team1_name': winner_team['house_name'] if winner_team else 'TBD',
                        'status': 'scheduled'
                    }}
                )
                db['mixed_finals'].update_one(
                    {'event_id': event_obj_id, 'round': 'bronze_final'},
                    {'$set': {
                        'team1_id': loser_id,
                        'team1_name': loser_team['house_name'] if loser_team else 'TBD',
                        'status': 'scheduled'
                    }}
                )
            else:
                db['mixed_finals'].update_one(
                    {'event_id': event_obj_id, 'round': 'gold_final'},
                    {'$set': {
                        'team2_id': winner_id,
                        'team2_name': winner_team['house_name'] if winner_team else 'TBD',
                        'status': 'scheduled'
                    }}
                )
                db['mixed_finals'].update_one(
                    {'event_id': event_obj_id, 'round': 'bronze_final'},
                    {'$set': {
                        'team2_id': loser_id,
                        'team2_name': loser_team['house_name'] if loser_team else 'TBD',
                        'status': 'scheduled'
                    }}
                )
        
        flash('Score updated successfully!', 'success')
        return redirect(url_for('management_mixed_finals', key=key, event_id=event_id))
    
    finals = list(db['mixed_finals'].find({'event_id': event_obj_id}))
    
    if not finals and len(qualified_teams) == 4:
        finals_data = [
            {
                'event_id': event_obj_id,
                'round': 'semi_final_1',
                'team1_id': qualified_teams[0]['_id'],
                'team1_name': qualified_teams[0]['house_name'],
                'team2_id': qualified_teams[3]['_id'],
                'team2_name': qualified_teams[3]['house_name'],
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'status': 'scheduled'
            },
            {
                'event_id': event_obj_id,
                'round': 'semi_final_2',
                'team1_id': qualified_teams[1]['_id'],
                'team1_name': qualified_teams[1]['house_name'],
                'team2_id': qualified_teams[2]['_id'],
                'team2_name': qualified_teams[2]['house_name'],
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'status': 'scheduled'
            },
            {
                'event_id': event_obj_id,
                'round': 'bronze_final',
                'team1_id': None,
                'team1_name': 'TBD',
                'team2_id': None,
                'team2_name': 'TBD',
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'status': 'scheduled'
            },
            {
                'event_id': event_obj_id,
                'round': 'gold_final',
                'team1_id': None,
                'team1_name': 'TBD',
                'team2_id': None,
                'team2_name': 'TBD',
                'score1': 0,
                'score2': 0,
                'winner_id': None,
                'status': 'scheduled'
            }
        ]
        db['mixed_finals'].insert_many(finals_data)
        finals = finals_data
    
    return render_template('management_mixed_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         teams=qualified_teams)

# ============= 团队赛事 =============
@app.route('/<key>/management/team/<string:event_id>/schedule/', methods=['GET', 'POST'])
@login_required
def management_team_schedule(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    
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
            db['team_matches'].insert_many(matches_data)
            flash(f'Scheduled {len(matches_data)} matches', 'success')
        
        return redirect(url_for('management_team_schedule', key=key, event_id=event_id))
    
    scheduled_matches = list(db['team_matches'].find({'event_id': event_obj_id}))
    for match in scheduled_matches:
        if match.get('team1_id'):
            team1 = houses_collection.find_one({'_id': match['team1_id']})
            match['team1_name'] = team1['name'] if team1 else 'Unknown'
        if match.get('team2_id'):
            team2 = houses_collection.find_one({'_id': match['team2_id']})
            match['team2_name'] = team2['name'] if team2 else 'Unknown'
    
    return render_template('management_team_schedule.html',
                         key=key,
                         event=event,
                         houses=houses,
                         matches=scheduled_matches)

@app.route('/<key>/management/team/<string:event_id>/scores/', methods=['GET', 'POST'])
@login_required
def management_team_scores(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
        
        db['team_matches'].update_one(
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
    
    matches = list(db['team_matches'].find({'event_id': event_obj_id}))
    for match in matches:
        if match.get('team1_id'):
            team1 = houses_collection.find_one({'_id': match['team1_id']})
            match['team1_name'] = team1['name'] if team1 else 'Unknown'
        if match.get('team2_id'):
            team2 = houses_collection.find_one({'_id': match['team2_id']})
            match['team2_name'] = team2['name'] if team2 else 'Unknown'
        if match.get('winner_id'):
            winner = houses_collection.find_one({'_id': match['winner_id']})
            match['winner_name'] = winner['name'] if winner else 'Unknown'
    
    return render_template('management_team_scores.html',
                         key=key,
                         event=event,
                         matches=matches)

# ============= 个人赛事 =============
@app.route('/<key>/management/individual/<string:event_id>/heats/', methods=['GET', 'POST'])
@login_required
def management_individual_heats(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    players = list(players_collection.find().sort('name', 1))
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
            db['individual_heats'].insert_many(heats_data)
            flash(f'Created {len(heats_data)} heats', 'success')
        
        return redirect(url_for('management_individual_heats', key=key, event_id=event_id))
    
    heats = list(db['individual_heats'].find({'event_id': event_obj_id}))
    for heat in heats:
        heat['_id'] = str(heat['_id'])
        heat['players'] = [str(pid) for pid in heat.get('players', [])]
        for player_id in heat['players']:
            player = players_collection.find_one({'_id': ObjectId(player_id)})
            if player:
                heat[f'player_{player_id}_name'] = player['name']
                heat[f'player_{player_id}_house'] = player['house_id1']
    
    return render_template('management_individual_heats.html',
                         key=key,
                         event=event,
                         players=players_json,
                         heats=heats)

@app.route('/<key>/management/individual/<string:event_id>/times/', methods=['GET', 'POST'])
@login_required
def management_individual_times(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
        
        db['individual_heats'].update_one(
            {'_id': ObjectId(heat_id)},
            {'$set': {
                'results': results,
                'status': 'completed'
            }}
        )
        
        flash('Times recorded!', 'success')
        return redirect(url_for('management_individual_times', key=key, event_id=event_id))
    
    heats = list(db['individual_heats'].find({'event_id': event_obj_id}).sort('heat_number', 1))
    all_players = {str(p['_id']): p for p in players_collection.find()}
    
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
                         players=list(players_collection.find()))

# ============= 淘汰赛 =============
@app.route('/<key>/management/matches/create/<string:event_id>/', methods=['GET', 'POST'])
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
            player = players_collection.find_one({'house_id1': house_id})
            if player:
                player_ids.append(player['_id'])
            else:
                flash(f'No representative player found for house {house_id}', 'error')
                return redirect(url_for('create_matches', key=key, event_id=event_id))
        
        matches_collection.delete_many({'event_id': event_obj_id})
        
        try:
            create_matches_from_ids(player_ids, event_obj_id)
            flash('Tournament created successfully!', 'success')
        except Exception as e:
            flash(f'Error creating tournament: {str(e)}', 'error')
        
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    houses_json = []
    for house in houses:
        player = players_collection.find_one({'house_id1': house['_id']})
        houses_json.append({
            '_id': house['_id'],
            'name': house['name'],
            'color': house.get('color', '#000000'),
            'player_name': player['name'] if player else f"{house['_id']} {house['name']}",
            'player_id': str(player['_id']) if player else None
        })
    
    event = events_collection.find_one({'_id': ObjectId(event_id)})
    return render_template('create_matches.html', 
                         key=key, 
                         event=event, 
                         houses=houses_json,
                         event_id=event_id)

@app.route('/<key>/management/matches/all/<string:event_id>/<string:match_id>/', methods=['GET', 'POST'])
@login_required
def management_upload_scores(key, event_id, match_id):
    try:
        match_obj_id = ObjectId(match_id)
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid ID format', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))
    
    match = matches_collection.find_one({'_id': match_obj_id})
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
        all_nodes = list(matches_collection.find({
            'event_id': event_obj_id,
            'round': 0
        }))
        for node in all_nodes:
            round0_nodes[str(node['_id'])] = node
    
    if match['round'] == 1:
        if match.get('last_match1_id'):
            last_id = str(match['last_match1_id'])
            if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                player = players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
                if player:
                    player1_name = player['name']
                    player1_house = player['house_id1']
                    player1_id = str(round0_nodes[last_id]['winner_id'])
                    match['player1_id'] = round0_nodes[last_id]['winner_id']
        
        if match.get('last_match2_id'):
            last_id = str(match['last_match2_id'])
            if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                player = players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
                if player:
                    player2_name = player['name']
                    player2_house = player['house_id1']
                    player2_id = str(round0_nodes[last_id]['winner_id'])
                    match['player2_id'] = round0_nodes[last_id]['winner_id']
    else:
        if match.get('player1_id'):
            player = players_collection.find_one({'_id': match['player1_id']})
            if player:
                player1_name = player['name']
                player1_house = player['house_id1']
                player1_id = str(match['player1_id'])
        
        if match.get('player2_id'):
            player = players_collection.find_one({'_id': match['player2_id']})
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
        
        result = matches_collection.update_one(
            {'_id': match_obj_id},
            {'$set': update_data}
        )
        
        if result.modified_count > 0 and winner_obj_id:
            winner = players_collection.find_one({'_id': winner_obj_id})
            winner_name = winner['name'] if winner else 'Unknown'
            
            if match['round'] == 1:
                next_round_matches = matches_collection.find({
                    'event_id': event_obj_id,
                    'round': 2
                })
                for nm in next_round_matches:
                    if nm.get('last_match1_id') == match_obj_id:
                        matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player1_id': winner_obj_id}}
                        )
                    elif nm.get('last_match2_id') == match_obj_id:
                        matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player2_id': winner_obj_id}}
                        )
            elif match['round'] == 2:
                next_round_matches = matches_collection.find({
                    'event_id': event_obj_id,
                    'round': 3
                })
                for nm in next_round_matches:
                    if nm.get('last_match1_id') == match_obj_id:
                        matches_collection.update_one(
                            {'_id': nm['_id']},
                            {'$set': {'player1_id': winner_obj_id}}
                        )
                    elif nm.get('last_match2_id') == match_obj_id:
                        matches_collection.update_one(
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

@app.route('/<key>/management/matches/round/<string:event_id>/<int:round_num>/')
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
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    knockout_players = event.get('knockout_players', 12)
    all_matches = list(matches_collection.find({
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
        all_nodes = list(matches_collection.find({
            'event_id': event_obj_id,
            'round': 0
        }).sort('position', 1))
        for i, node in enumerate(all_nodes):
            node_id = str(node['_id'])
            round0_nodes[node_id] = node
            if 'position' not in node:
                matches_collection.update_one(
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
                    player1 = players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
            if match.get('last_match2_id'):
                last_id = str(match['last_match2_id'])
                if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                    player2 = players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
        else:
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                prev = matches_collection.find_one({'_id': match['last_match1_id']})
                if prev and prev.get('winner_id'):
                    player1 = players_collection.find_one({'_id': prev['winner_id']})
            
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                prev = matches_collection.find_one({'_id': match['last_match2_id']})
                if prev and prev.get('winner_id'):
                    player2 = players_collection.find_one({'_id': prev['winner_id']})
        
        if match.get('winner_id'):
            winner = players_collection.find_one({'_id': match['winner_id']})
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
    
    round1_completed = matches_collection.count_documents({
        'event_id': event_obj_id,
        'round': 1,
        'winner_id': {'$ne': None}
    })
    round2_completed = matches_collection.count_documents({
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

@app.route('/<key>/management/matches/all/<string:event_id>/')
@login_required
def management_view_game_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    all_matches = list(matches_collection.find({'event_id': event_obj_id}))
    round3_matches = []
    match_list = []
    round1_completed = round2_completed = 0
    
    if not all_matches:
        event = events_collection.find_one({'_id': event_obj_id})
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
                    player1 = players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
            if match.get('last_match2_id'):
                last_id = str(match['last_match2_id'])
                if last_id in round0_nodes and round0_nodes[last_id].get('winner_id'):
                    player2 = players_collection.find_one({'_id': round0_nodes[last_id]['winner_id']})
        elif match['round'] == 2:
            sf_counter += 1
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                qf = matches_collection.find_one({'_id': match['last_match1_id']})
                if qf and qf.get('winner_id'):
                    player1 = players_collection.find_one({'_id': qf['winner_id']})
            
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                qf = matches_collection.find_one({'_id': match['last_match2_id']})
                if qf and qf.get('winner_id'):
                    player2 = players_collection.find_one({'_id': qf['winner_id']})
        elif match['round'] == 3:
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                sf = matches_collection.find_one({'_id': match['last_match1_id']})
                if sf and sf.get('winner_id'):
                    player1 = players_collection.find_one({'_id': sf['winner_id']})
            
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                sf = matches_collection.find_one({'_id': match['last_match2_id']})
                if sf and sf.get('winner_id'):
                    player2 = players_collection.find_one({'_id': sf['winner_id']})
        
        if match.get('winner_id'):
            winner = players_collection.find_one({'_id': match['winner_id']})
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
    
    event = events_collection.find_one({'_id': event_obj_id})
    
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
@app.route('/<key>/management/matches/edit/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def edit_match(key, event_id):
    try:
        event = events_collection.find_one({'_id': ObjectId(event_id)})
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
                        player = players_collection.find_one({'_id': pid})
                        if player:
                            points = calculate_points(category, pos, player['house_id1'])
                            houses_collection.update_one(
                                {'_id': player['house_id1']},
                                {'$inc': {'points': -points}}
                            )
            
            event_obj_id = ObjectId(event_id)
            events_collection.delete_one({'_id': event_obj_id})
            
            for col in ['matches', 'team_matches', 'individual_heats', 'relay_teams', 'mixed_teams', 'mixed_finals']:
                db[col].delete_many({'event_id': event_obj_id})
            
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
        
        events_collection.update_one(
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
        db['football_matches'].delete_many({'event_id': event_id, 'round': 1})
        result = db['football_matches'].insert_many(matches)
    
    return matches

@app.route('/<key>/management/fix-football/<string:event_id>/')
@login_required
def fix_football_event(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
        # 查看当前值
        event = events_collection.find_one({'_id': event_obj_id})
        
        # 强制设置为 football
        result = events_collection.update_one(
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
@app.route('/<key>/management/football/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_football_teams(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    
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
                        player = players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'gender': gender,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = players_collection.insert_one(player_data)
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
            db['football_teams'].delete_many({'event_id': event_obj_id})
            db['football_teams'].insert_many(teams_data)
            
            # 自动生成 Round 1 的对阵（随机配对）
            generate_football_round1_matches(event_obj_id, teams_data)
            
            flash(f'Successfully registered {len(teams_data)} teams! Round 1 matches generated.', 'success')
        
        return redirect(url_for('management_football_round1', key=key, event_id=event_id))
    
    registered_teams = list(db['football_teams'].find({'event_id': event_obj_id}))
    return render_template('management_football_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)



# Round 1 页面
@app.route('/<key>/management/football/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_football_round1(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                match = db['football_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 计算女生进球（假设有记录）
                    female_goals1 = int(request.form.get(f'female_goals1_{match_id}', 0))
                    female_goals2 = int(request.form.get(f'female_goals2_{match_id}', 0))
                    
                    # 女生进球双倍
                    total_score1 = score1 + female_goals1  # 女生进球已经计入score1？
                    total_score2 = score2 + female_goals2
                    
                    winner_id = match['team1_id'] if total_score1 > total_score2 else match['team2_id']
                    
                    db['football_matches'].update_one(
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
        all_completed = db['football_matches'].count_documents({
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
    
    matches = list(db['football_matches'].find({'event_id': event_obj_id, 'round': 1}))
    return render_template('management_football_round1.html',
                         key=key,
                         event=event,
                         matches=matches)

def generate_football_round2_matches(event_id):
    """生成 Round 2 的对阵（分开成独立house，5v5）"""
    # 获取所有晋级的house
    qualified_houses = list(db['football_teams'].find({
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
        db['football_matches'].delete_many({'event_id': event_id, 'round': 2})
        # 插入新的比赛
        db['football_matches'].insert_many(matches)
    
    return matches

# Round 2 页面
@app.route('/<key>/management/football/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_football_round2(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                match = db['football_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 女生进球双倍
                    total_score1 = score1 + female_goals1
                    total_score2 = score2 + female_goals2
                    
                    winner_id = match['team1_id'] if total_score1 > total_score2 else match['team2_id']
                    
                    db['football_matches'].update_one(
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
        
        all_completed = db['football_matches'].count_documents({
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
    
    matches = list(db['football_matches'].find({'event_id': event_obj_id, 'round': 2}))
    return render_template('management_football_round2.html',
                         key=key,
                         event=event,
                         matches=matches)

def generate_football_finals(event_id):
    """生成决赛（3队循环赛）"""
    # 获取 Round 2 的胜者
    round2_matches = list(db['football_matches'].find({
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
        team = db['football_teams'].find_one({'house_id': team_id, 'event_id': event_id})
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
    
    db['football_matches'].insert_many(finals_matches)

# 决赛页面
@app.route('/<key>/management/football/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_football_finals(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                match = db['football_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    total_score1 = score1 + female_goals1
                    total_score2 = score2 + female_goals2
                    
                    winner_id = match['team1_id'] if total_score1 > total_score2 else match['team2_id']
                    
                    db['football_matches'].update_one(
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
    
    matches = list(db['football_matches'].find({'event_id': event_obj_id, 'round': 3}).sort('match_num', 1))
    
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
@app.route('/<key>/management/relay/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_relay_teams(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    
    if request.method == 'POST':
        teams_data = []
        for i in range(1, 13):
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                players = []
                for j in range(1, 5):
                    name = request.form.get(f'team{i}_player{j}')
                    if name:
                        player = players_collection.find_one({'name': name})
                        if not player:
                            data = {
                                'name': name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = players_collection.insert_one(data)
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
            db['relay_teams'].delete_many({'event_id': event_obj_id})
            db['relay_teams'].insert_many(teams_data)
            flash(f'Registered {len(teams_data)} teams!', 'success')
        
        return redirect(url_for('management_relay_teams', key=key, event_id=event_id))
    
    teams = list(db['relay_teams'].find({'event_id': event_obj_id}))
    return render_template('management_relay_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=teams)

@app.route('/<key>/management/relay/<string:event_id>/results/', methods=['GET', 'POST'])
@login_required
def management_relay_results(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                db['relay_teams'].update_one(
                    {'_id': ObjectId(team_id)},
                    {'$set': update}
                )
        
        teams = list(db['relay_teams'].find({
            'event_id': event_obj_id,
            'disqualified': False,
            'result_time': {'$ne': None}
        }))
        teams.sort(key=lambda x: x['result_time'])
        
        for idx, team in enumerate(teams):
            db['relay_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'rank': idx + 1}}
            )
        
        flash('Results recorded!', 'success')
        return redirect(url_for('management_relay_results', key=key, event_id=event_id))
    
    teams = list(db['relay_teams'].find({'event_id': event_obj_id}).sort('heat', 1).sort('lane', 1))
    return render_template('management_relay_results.html',
                         key=key,
                         event=event,
                         teams=teams)

# ============= Dodgeball 专属路由 =============

@app.route('/<key>/management/dodgeball/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_dodgeball_teams(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    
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
                        player = players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'gender': gender,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = players_collection.insert_one(player_data)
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
            db['dodgeball_teams'].delete_many({'event_id': event_obj_id})
            db['dodgeball_teams'].insert_many(teams_data)
            
            # 生成随机对阵
            generate_dodgeball_matches(event_obj_id, teams_data)
            
            flash(f'Successfully registered {len(teams_data)} teams!', 'success')
        
        return redirect(url_for('management_dodgeball_matches', key=key, event_id=event_id))
    
    registered_teams = list(db['dodgeball_teams'].find({'event_id': event_obj_id}))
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
        db['dodgeball_matches'].delete_many({'event_id': event_id, 'round': 1})
        db['dodgeball_matches'].insert_many(matches)
    
    return matches

@app.route('/<key>/management/dodgeball/<string:event_id>/matches/', methods=['GET', 'POST'])
@login_required
def management_dodgeball_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                match = db['dodgeball_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 确定胜者（没有玩家的一方输）
                    if players_left1 == 0:
                        winner_id = match['team2_id']
                    elif players_left2 == 0:
                        winner_id = match['team1_id']
                    else:
                        winner_id = None
                    
                    db['dodgeball_matches'].update_one(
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
    
    matches = list(db['dodgeball_matches'].find({'event_id': event_obj_id, 'round': 1}))
    return render_template('management_dodgeball_matches.html',
                         key=key,
                         event=event,
                         matches=matches)

@app.route('/<key>/management/dodgeball/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_dodgeball_finals(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    # 获取半决赛胜者
    round1_winners = list(db['dodgeball_matches'].find({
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
                
                db['dodgeball_matches'].update_one(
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

@app.route('/<key>/management/tugofwar/<string:event_id>/teams/', methods=['GET', 'POST'])
@login_required
def management_tugofwar_teams(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    houses = list(houses_collection.find().sort('name', 1))
    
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
                        player = players_collection.find_one({'name': player_name})
                        if not player:
                            player_data = {
                                'name': player_name,
                                'house_id1': house_id,
                                'house_id2': None,
                                'gender': gender,
                                'medals': 0,
                                'created_at': datetime.utcnow()
                            }
                            result = players_collection.insert_one(player_data)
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
            db['tugofwar_teams'].delete_many({'event_id': event_obj_id})
            db['tugofwar_teams'].insert_many(teams_data)
            
            # 生成淘汰赛对阵
            generate_tugofwar_bracket(event_obj_id, teams_data)
            
            flash(f'Successfully registered {len(teams_data)} teams!', 'success')
        
        return redirect(url_for('management_tugofwar_bracket', key=key, event_id=event_id))
    
    registered_teams = list(db['tugofwar_teams'].find({'event_id': event_obj_id}))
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
            db['tugofwar_matches'].insert_many(round_matches)
        
        current_round = next_round
        round_num += 1

@app.route('/<key>/management/tugofwar/<string:event_id>/bracket/', methods=['GET', 'POST'])
@login_required
def management_tugofwar_bracket(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if request.method == 'POST':
        for key_name in request.form:
            if key_name.startswith('winner_'):
                match_id = key_name.replace('winner_', '')
                winner_id = request.form[key_name]
                
                match = db['tugofwar_matches'].find_one({'_id': ObjectId(match_id)})
                if match:
                    db['tugofwar_matches'].update_one(
                        {'_id': ObjectId(match_id)},
                        {'$set': {
                            'winner_id': winner_id,
                            'status': 'completed'
                        }}
                    )
                    
                    # 更新下一轮
                    next_round_matches = db['tugofwar_matches'].find({
                        'event_id': event_obj_id,
                        'round': match['round'] + 1
                    }).sort('_id', 1)
                    
                    next_matches = list(next_round_matches)
                    match_index = list(db['tugofwar_matches'].find({
                        'event_id': event_obj_id,
                        'round': match['round']
                    }).sort('_id', 1)).index(match)
                    
                    if match_index < len(next_matches):
                        next_match = next_matches[match_index // 2]
                        if match_index % 2 == 0:
                            db['tugofwar_matches'].update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'team1_id': winner_id}}
                            )
                        else:
                            db['tugofwar_matches'].update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'team2_id': winner_id}}
                            )
        
        flash('Bracket updated!', 'success')
        return redirect(url_for('management_tugofwar_bracket', key=key, event_id=event_id))
    
    matches = list(db['tugofwar_matches'].find({'event_id': event_obj_id}).sort('round', 1).sort('_id', 1))
    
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

@app.route('/<key>/management/armwrestling/<string:event_id>/bracket/', methods=['GET', 'POST'])
@login_required
def management_armwrestling_bracket(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    # 获取所有选手
    gender = event.get('gender', 'male')
    players = list(players_collection.find({'gender': gender}))
    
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
        
        db['armwrestling_matches'].delete_many({'event_id': event_obj_id})
        db['armwrestling_matches'].insert_many(matches)
        
        flash('Bracket created!', 'success')
        return redirect(url_for('management_armwrestling_bracket', key=key, event_id=event_id))
    
    # GET 请求
    matches = list(db['armwrestling_matches'].find({'event_id': event_obj_id}).sort('round', 1))
    
    # 获取选手信息
    for match in matches:
        if match.get('player1_id'):
            player = players_collection.find_one({'_id': match['player1_id']})
            if player:
                match['player1_name'] = player['name']
                match['player1_house'] = player['house_id1']
        if match.get('player2_id'):
            player = players_collection.find_one({'_id': match['player2_id']})
            if player:
                match['player2_name'] = player['name']
                match['player2_house'] = player['house_id1']
        if match.get('winner_id'):
            winner = players_collection.find_one({'_id': match['winner_id']})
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

@app.route('/<key>/management/darts/<string:event_id>/qualifying/', methods=['GET', 'POST'])
@login_required
def management_darts_qualifying(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                db['darts_qualifying'].update_one(
                    {'event_id': event_obj_id, 'player_id': ObjectId(player_id)},
                    {'$set': {
                        'qualifying_score': score,
                        'status': 'completed'
                    }},
                    upsert=True
                )
        
        # 计算排名
        qualifiers = list(db['darts_qualifying'].find({
            'event_id': event_obj_id,
            'qualifying_score': {'$ne': None}
        }).sort('qualifying_score', -1))
        
        # 前4名晋级
        for idx, q in enumerate(qualifiers[:4]):
            db['darts_qualifying'].update_one(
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
            db['darts_finals'].delete_many({'event_id': event_obj_id})
            db['darts_finals'].insert_many(finals_matches)
        
        flash('Qualifying scores recorded!', 'success')
        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))
    
    # GET 请求
    players = list(players_collection.find({'gender': gender}))
    qualifying_scores = list(db['darts_qualifying'].find({'event_id': event_obj_id}))
    
    # 创建成绩字典
    scores_dict = {str(q['player_id']): q['qualifying_score'] for q in qualifying_scores}
    
    return render_template('management_darts_qualifying.html',
                         key=key,
                         event=event,
                         players=players,
                         scores=scores_dict)

@app.route('/<key>/management/darts/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_darts_finals(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
                
                match = db['darts_finals'].find_one({'_id': ObjectId(match_id)})
                if match:
                    # 检查是否有人获胜（精确到0）
                    winner_id = None
                    if score1 == 0:
                        winner_id = match['player1_id']
                    elif score2 == 0:
                        winner_id = match['player2_id']
                    
                    db['darts_finals'].update_one(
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
                        final_match = db['darts_finals'].find_one({
                            'event_id': event_obj_id,
                            'round': 'final'
                        })
                        
                        if not final_match:
                            # 创建决赛
                            semi1 = db['darts_finals'].find_one({'event_id': event_obj_id, 'round': 'semi1'})
                            semi2 = db['darts_finals'].find_one({'event_id': event_obj_id, 'round': 'semi2'})
                            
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
                                db['darts_finals'].insert_many([bronze_match, gold_match])
        
        flash('Scores updated!', 'success')
        return redirect(url_for('management_darts_finals', key=key, event_id=event_id))
    
    finals = list(db['darts_finals'].find({'event_id': event_obj_id}))
    
    # 获取选手信息
    for match in finals:
        if match.get('player1_id'):
            player = players_collection.find_one({'_id': match['player1_id']})
            if player:
                match['player1_name'] = player['name']
                match['player1_house'] = player['house_id1']
        if match.get('player2_id'):
            player = players_collection.find_one({'_id': match['player2_id']})
            if player:
                match['player2_name'] = player['name']
                match['player2_house'] = player['house_id1']
    
    return render_template('management_darts_finals.html',
                         key=key,
                         event=event,
                         finals=finals)

# ============= Eating Contest 专属路由 =============

@app.route('/<key>/management/eating/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_eating_round1(key, event_id):
    return management_eating_round(key, event_id, 1)

@app.route('/<key>/management/eating/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_eating_round2(key, event_id):
    return management_eating_round(key, event_id, 2)

@app.route('/<key>/management/eating/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_eating_round3(key, event_id):
    return management_eating_round(key, event_id, 3)

def management_eating_round(key, event_id, round_num):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    # 获取所有学院（每个学院1名选手）
    houses = list(houses_collection.find().sort('name', 1))
    
    if request.method == 'POST':
        # 记录本轮成绩
        for key_name in request.form:
            if key_name.startswith('rank_'):
                house_id = key_name.replace('rank_', '')
                rank = int(request.form[key_name])
                
                # 计算得分（第一名12分，最后一名1分）
                points = 13 - rank  # 12 -> 1
                
                # 更新或创建本轮记录
                db['eating_rounds'].update_one(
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
    existing_results = list(db['eating_rounds'].find({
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

@app.route('/<key>/management/eating/<string:event_id>/rankings/')
@login_required
def management_eating_rankings(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    # 计算总积分
    all_results = list(db['eating_rounds'].find({'event_id': event_obj_id}))
    
    house_points = {}
    for result in all_results:
        house_id = result['house_id']
        if house_id not in house_points:
            house_points[house_id] = 0
        house_points[house_id] += result.get('points', 0)
    
    # 获取学院信息并排序
    rankings = []
    for house_id, points in house_points.items():
        house = houses_collection.find_one({'_id': house_id})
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

# ============= 紧急修复路由 =============
@app.route('/<key>/management/fix-event-type/<string:event_id>/')
@login_required
def fix_event_type(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
        result = events_collection.update_one(
            {'_id': event_obj_id},
            {
                '$set': {
                    'event_type': 'mixed',
                    'mixed_type': 'archery_team',
                    'name': 'Archery (Mixed Team)'
                }
            }
        )
        flash('✅ Event fixed to Archery!' if result.modified_count > 0 else 'No changes needed', 
              'success' if result.modified_count > 0 else 'info')
        return redirect(url_for('management_events_list', key=key))
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('management_events_list', key=key))

# ============= 胜者提交 =============
@app.route('/<key>/management/matches/all/<string:event_id>/win/', methods=['GET', 'POST'])
@login_required
def management_save_winner(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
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
        
        p1 = players_collection.find_one({'name': first})
        p2 = players_collection.find_one({'name': second})
        p3 = players_collection.find_one({'name': third})
        
        if p1 and p2 and p3:
            old_ids = [event.get('manual_1st_player_id'), 
                      event.get('manual_2nd_player_id'), 
                      event.get('manual_3rd_player_id')]
            category = event.get('category', 'Individual')
            
            for old_id, pos in zip(old_ids, ['1st', '2nd', '3rd']):
                if old_id:
                    old = players_collection.find_one({'_id': old_id})
                    if old:
                        points = calculate_points(category, pos, old['house_id1'])
                        houses_collection.update_one(
                            {'_id': old['house_id1']},
                            {'$inc': {'points': -points}}
                        )
            
            events_collection.update_one(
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
                houses_collection.update_one(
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
@app.route('/<key>/management/house_rankings/', methods=['GET', 'POST'])
@login_required
def house_rankings(key):
    if request.method == 'POST':
        house_id = request.form['house_id']
        points = request.form.get('participation_points', '0')
        try:
            points = int(points) if points.strip() else 0
        except:
            points = 0
        
        houses_collection.update_one(
            {'_id': house_id},
            {'$set': {'participation_points': points}}
        )
        flash('Participation points updated!', 'success')
        return redirect(url_for('house_rankings', key=key))
    
    houses = list(houses_collection.find().sort('points', -1))
    for h in houses:
        h['total_points'] = h.get('points', 0) + h.get('participation_points', 0)
    
    return render_template('management_house_rankings.html', key=key, houses=houses)

# ============= 发布时间设置 =============
@app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    global RELEASE_TIME
    if request.method == 'POST':
        new_time = request.form['release_time'].replace('T', ' ') + ':00'
        RELEASE_TIME = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
        flash(f'Release time updated!', 'success')
        return redirect(url_for('management_release_time', key=key))
    
    return render_template('management_release_time.html', 
                         key=key, 
                         current_time=RELEASE_TIME.strftime('%Y-%m-%d %H:%M:%S'),
                         now=datetime.now(),
                         release_time=RELEASE_TIME)

# ============= 调试路由 =============
@app.route('/debug/check-event/<string:event_id>')
def debug_check_event(event_id):
    try:
        event = events_collection.find_one({'_id': ObjectId(event_id)})
        if event:
            return {
                'id': str(event['_id']),
                'name': event.get('name'),
                'event_type': event.get('event_type'),
                'mixed_type': event.get('mixed_type'),
                'status': event.get('status')
            }
        return {'error': 'Event not found'}
    except Exception as e:
        return {'error': str(e)}

# ============= 错误处理 =============
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

@app.context_processor
def utility_processor():
    return dict(now=datetime.now)

if __name__ == '__main__':
    import socket
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
    except:
        local_ip = "无法获取IP"
    
    print("\n" + "="*60)
    print("🚀 CSC Olympics 2026 Server is running!")
    print("="*60)
    print(f"📱 本地访问: http://127.0.0.1:5000")
    print(f"🌐 局域网访问: http://{local_ip}:5000")
    print(f"🔑 管理密钥: {app.secret_key}")
    print("="*60 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)