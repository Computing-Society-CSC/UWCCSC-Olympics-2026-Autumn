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

def init_collections():
    """初始化所有必要的集合"""
    collections = ['team_matches', 'individual_heats', 'relay_teams', 'mixed_teams', 'mixed_finals']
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
        
        if event_type == 'knockout':
            new_event.update({
                'knockout_players': int(request.form.get('knockout_players', 12)),
                'knockout_format': request.form.get('knockout_format', '11_points'),
                'final_type': request.form.get('final_type', 'round_robin'),
                'match_format': 'single_elimination'
            })
        elif event_type == 'team':
            new_event.update({
                'team_sport': request.form.get('team_sport', 'basketball'),
                'game_duration': '10 mins or 15 points',
                'players_on_court': '3 (min 1 female)',
                'substitutions': 'unlimited',
                'match_format': 'team_vs_team'
            })
        elif event_type == 'individual':
            new_event.update({
                'individual_type': request.form.get('individual_type', 'sprint'),
                'gender': request.form.get('gender', 'male'),
                'qualification': request.form.get('qualification', 'heat_winners'),
                'finalists': int(request.form.get('finalists', 6)),
                'match_format': 'individual_time'
            })
        elif event_type == 'relay':
            new_event.update({
                'relay_type': request.form.get('relay_type', '4x100'),
                'team_comp': '4 participants',
                'relay_qualification': request.form.get('relay_qualification', 'heat_winners'),
                'match_format': 'relay'
            })
        elif event_type == 'mixed':
            mixed_type = request.form.get('mixed_type')
            if not mixed_type:
                flash('Please select a Mixed Team event type', 'error')
                return redirect(url_for('management_create_event', key=key))
            
            new_event.update({
                'mixed_type': mixed_type,
                'match_format': 'mixed_team'
            })
            
            if mixed_type == 'archery_team':
                new_event.update({
                    'team_size': '2 participants',
                    'scoring_method': 'combined_score',
                    'qualification': 'top_4_advance',
                    'qualifying_arrows': 18,
                    'final_format': 'bronze_gold_finals',
                    'points_system': 'set_scoring'
                })
            elif mixed_type == 'kayak':
                new_event.update({
                    'team_size': '1 male + 1 female',
                    'scoring_method': 'race_time',
                    'distance': '1.5 km'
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