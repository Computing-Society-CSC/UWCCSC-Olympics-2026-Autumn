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
events_collection = db['events']  # 原 match_info
matches_collection = db['matches']

# ============= 第三天成绩发布时间配置 =============
# 在文件开头定义活动日期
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
        
        # 更新为进行中
        events_collection.update_many(
            {
                'start_time': {'$lte': current_time},
                'end_time': {'$gte': current_time},
                'status': 0
            },
            {'$set': {'status': 1}}
        )
        
        # 更新为已完成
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
    trigger=IntervalTrigger(minutes=1),  # 每分钟检查一次
    id='update_match_status',
    name='Update match status every minute',
    replace_existing=True
)

# 确保程序退出时关闭调度器
atexit.register(lambda: scheduler.shutdown())

def create_matches_from_ids(player_ids, info_id):
    """
    直接从选手ID列表创建比赛
    支持12名选手的完整淘汰赛，保持正确的比赛顺序
    """
    print(f"🎯 Creating tournament bracket with {len(player_ids)} players for event {info_id}")
    
    # 转换所有ID为ObjectId
    player_objects = []
    for pid in player_ids:
        if isinstance(pid, str):
            player_objects.append(ObjectId(pid))
        else:
            player_objects.append(pid)
    
    # ========== ROUND 0: 初始节点（按顺序创建） ==========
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
            'position': i,  # 添加位置信息，保持顺序
            'created_at': datetime.utcnow()
        }
        result = matches_collection.insert_one(match)
        round0_matches.append(result.inserted_id)
        print(f"  Round 0: Created node for player at position {i}")
    
    # ========== ROUND 1: 四分之一决赛（按顺序配对） ==========
    round1_matches = []
    
    # 确保按顺序配对： (0,1), (2,3), (4,5), (6,7), (8,9), (10,11)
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
                'match_number': i//2 + 1,  # 记录比赛编号 1-6
                'created_at': datetime.utcnow()
            }
            result = matches_collection.insert_one(match)
            round1_matches.append(result.inserted_id)
            print(f"  Round 1: Created QF {i//2 + 1}")
    
    # ========== ROUND 2: 半决赛 ==========
    round2_matches = []
    
    # 半决赛配对： (QF1, QF2), (QF3, QF4), (QF5, QF6)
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
                'match_number': pair_index + 1,  # 记录半决赛编号 1-3
                'created_at': datetime.utcnow()
            }
            result = matches_collection.insert_one(semi)
            round2_matches.append(result.inserted_id)
            print(f"  Round 2: Created SF {pair_index + 1}")
    
    # ========== ROUND 3: 循环赛（初始化空列表） ==========
    round3_matches = []  # 确保总是初始化
    
    # 只有当有3场半决赛时才创建循环赛
    if len(round2_matches) == 3:
        print(f"  Creating Round 3 round robin matches...")
        
        # 循环赛配对： SF1胜者 vs SF2胜者, SF1胜者 vs SF3胜者, SF2胜者 vs SF3胜者
        round3_match1 = {
            'event_id': info_id,
            'round': 3,
            'last_match1_id': round2_matches[0],  # SF1
            'last_match2_id': round2_matches[1],  # SF2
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
        print(f"  Round 3: Created Match A (SF1 winner vs SF2 winner)")
        
        round3_match2 = {
            'event_id': info_id,
            'round': 3,
            'last_match1_id': round2_matches[0],  # SF1
            'last_match2_id': round2_matches[2],  # SF3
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
        print(f"  Round 3: Created Match B (SF1 winner vs SF3 winner)")
        
        round3_match3 = {
            'event_id': info_id,
            'round': 3,
            'last_match1_id': round2_matches[1],  # SF2
            'last_match2_id': round2_matches[2],  # SF3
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
        print(f"  Round 3: Created Match C (SF2 winner vs SF3 winner)")
        
        print(f"✅ Round 3 created successfully: 3 round robin matches")
    else:
        print(f"⚠️ Warning: Not enough round 2 matches to create round 3. Found {len(round2_matches)} matches")
    
    print(f"✅ Tournament created successfully for event {info_id}!")
    print(f"   Round 1: {len(round1_matches)} matches (QF1-QF6)")
    print(f"   Round 2: {len(round2_matches)} matches (SF1-SF3)")
    print(f"   Round 3: {len(round3_matches)} matches (Final A-C)")
    
    # 返回所有轮次的比赛ID列表
    return round1_matches, round2_matches, round3_matches
# ============= 初始化默认数据 =============
def init_default_data():
    # 默认学院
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
    
    # 默认选手（每个学院一个代表）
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

# ============= 初始化新集合 =============
def init_collections():
    """初始化所有必要的集合"""
    # 检查并创建 team_matches 集合
    if 'team_matches' not in db.list_collection_names():
        db.create_collection('team_matches')
    
    # 检查并创建 individual_heats 集合
    if 'individual_heats' not in db.list_collection_names():
        db.create_collection('individual_heats')
    
    # 检查并创建 relay_teams 集合
    if 'relay_teams' not in db.list_collection_names():
        db.create_collection('relay_teams')
    
    # 检查并创建 mixed_teams 集合
    if 'mixed_teams' not in db.list_collection_names():
        db.create_collection('mixed_teams')
    
    print("✅ All collections initialized")

# 启动时初始化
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
    
    # 确保使用正确的 position
    base_points = points_table.get(category, points_table['Individual'])[position]
    
    # 特殊处理 Baile (B3) 和 Efie (C5)
    if house_id in ['B3', 'C5']:
        return int(base_points * 1.0)  # 保持相同，如果需要2倍可以改为2.0
    
    print(f"Calculating points: Category={category}, Position={position}, House={house_id}, Points={base_points}")
    return base_points

def calculate_total_points(house):
    """计算学院总积分 = 比赛积分 + 参与分"""
    competition_points = house.get('points', 0)
    participation_points = house.get('participation_points', 0)
    return competition_points + participation_points


# ============= 公开路由 =============
@app.route('/')
@app.route('/home')
def home():
    # 获取所有学院，按积分排序
    houses = list(houses_collection.find().sort('points', -1))
    
    # 计算每个学院的总积分（比赛积分 + 参与分）
    for house in houses:
        competition_points = house.get('points', 0)
        participation_points = house.get('participation_points', 0)
        house['total_points'] = competition_points + participation_points
        print(f"House {house['name']}: Comp={competition_points}, Part={participation_points}, Total={house['total_points']}")
    
    # 按总积分重新排序
    houses.sort(key=lambda x: x['total_points'], reverse=True)
    
    # 前三名学院（按总积分）
    top_3_houses = []
    for idx, house in enumerate(houses[:3]):
        top_3_houses.append({
            'rank': idx + 1,
            'name': house['name'],
            'points': house['total_points'],  # 使用总积分
            'competition_points': house.get('points', 0),
            'participation_points': house.get('participation_points', 0),
            'color_name': house.get('color_name', 'House')
        })
    
    # 获取当天日期
    today = datetime.now().strftime('%Y-%m-%d')
    today_display = datetime.now().strftime('%A, %B %d')
    
    # 判断今天是不是第三天
    is_third_day = today == EVENT_DATES['day3']
    third_day_released = is_third_day_released()
    
    # 获取当天赛事 - 根据时间控制显示
    if is_third_day and not third_day_released:
        # 如果是第三天但还没到发布时间，只显示进行中的比赛，不显示已完成的
        today_events = list(events_collection.find({
            'start_time': {'$regex': f'^{today}'},
            'status': {'$ne': 2}
        }).sort('start_time', 1))
        
        flash_message = "🏆 Third day results will be revealed at the closing ceremony tonight!"
    else:
        # 其他情况正常显示所有比赛
        today_events = list(events_collection.find({
            'start_time': {'$regex': f'^{today}'}
        }).sort('start_time', 1))
        flash_message = None
    
    # 统计数据
    total_matches = events_collection.count_documents({})
    ongoing_matches = events_collection.count_documents({'status': 1})
    completed_events = events_collection.count_documents({'status': 2})
    
    # 调试输出
    print("\n=== Top 3 Houses by Total Points ===")
    for h in top_3_houses:
        print(f"{h['rank']}. {h['name']}: {h['points']} points (Comp: {h['competition_points']}, Part: {h['participation_points']})")
    
    return render_template('home.html',
                         top_3_houses=top_3_houses,
                         today_date=today_display,
                         today_events=today_events,
                         total_matches=total_matches,
                         ongoing_matches=ongoing_matches,
                         completed_events=completed_events,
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
    # 获取所有学院
    houses = list(houses_collection.find().sort('points', -1))
    
    # 判断今天是不是第三天
    today = datetime.now().strftime('%Y-%m-%d')
    is_third_day = today == EVENT_DATES['day3']
    third_day_released = is_third_day_released()
    
    house_rankings = []
    color_map = {}
    
    # 如果是第三天但未发布，显示"待发布"状态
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
        # 正常显示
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
    
    # 获取前三名
    top_3 = []
    for pos in ['1st', '2nd', '3rd']:
        player_id = event.get(f'manual_{pos}_player_id')
        if player_id:
            player = players_collection.find_one({'_id': player_id})
            top_3.append(player)
        else:
            top_3.append(None)
    
    # 获取所有比赛，按轮次分组
    matches = list(matches_collection.find({'event_id': event_id}).sort('round', 1))
    rounds = {}
    for match in matches:
        round_num = match.get('round', 0)
        if round_num not in rounds:
            rounds[round_num] = []
        rounds[round_num].append(match)
    
    # 按轮次排序
    round_matches_list = [rounds[i] for i in sorted(rounds.keys()) if i > 0]
    
    context = {
        'event': event,
        'manual_3places': top_3,
        'round_matches_list': round_matches_list,
        'route': 'event_view',
        'is_football': 'Football' in event.get('name', '')
    }
    
    if 'Football' in event.get('name', ''):
        return render_template('football_match_view.html', **context)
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
        # 兼容旧版的创建赛事（如果有）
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
    
    # GET 请求：获取所有赛事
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
            'winner': winner_name,
            'qualification': event.get('qualification', None)
        })
    
    return render_template('management_events_list.html', key=key, events=events_summary)

# ============= 创建赛事页面（Mixed Team部分） =============
@app.route('/<key>/management/create-event/', methods=['GET', 'POST'])
@login_required
def management_create_event(key):
    if request.method == 'POST':
        # 获取基本字段
        name = request.form['name']
        start_time = request.form['start_time'].replace('T', ' ')
        end_time = request.form['end_time'].replace('T', ' ')
        status = int(request.form['status'])
        location = request.form.get('location', 'TBD')
        event_type = request.form['event_type']
        
        # 构建赛事数据
        new_event = {
            'name': name,
            'start_time': start_time,
            'end_time': end_time,
            'status': status,
            'location': location,
            'event_type': event_type,
            'category': request.form.get('category', 'Team'),  # Mixed Team 默认 Team 类别
            'description': request.form.get('description', ''),
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'created_at': datetime.utcnow()
        }
        
        # 根据赛事类型添加特定字段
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
            new_event.update({
                'mixed_type': mixed_type,
                'match_format': 'mixed_team'
            })
            
            # 射箭特定设置
            if mixed_type == 'archery_team':
                new_event.update({
                    'team_size': '2 participants',
                    'scoring_method': 'combined_score',
                    'qualification': 'top_4_advance',
                    'qualifying_arrows': 18,
                    'final_format': 'bronze_gold_finals',
                    'points_system': 'set_scoring',
                    'rules': {
                        'per_set_arrows': 3,
                        'set_win_points': 2,
                        'set_tie_points': 1,
                        'set_loss_points': 0,
                        'win_condition': 'first_to_6_points'
                    }
                })
            # 皮划艇特定设置
            elif mixed_type == 'kayak':
                new_event.update({
                    'team_size': '1 male + 1 female',
                    'scoring_method': 'race_time',
                    'distance': '1.5 km',
                    'rules': {
                        'requires_swimming_test': True,
                        'no_interference': True,
                        'safety_vests': True
                    }
                })
        
        events_collection.insert_one(new_event)
        flash(f'Event created successfully! Type: {event_type}', 'success')
        return redirect(url_for('management_events_list', key=key))
    
    return render_template('management_create_event.html', key=key)


# ============= Mixed Team 队伍注册页面（射箭） =============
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
    
    # 获取所有学院
    houses = list(houses_collection.find().sort('name', 1))
    
    if request.method == 'POST':
        teams_data = []
        
        for i in range(1, 13):  # 最多12个学院
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                # 收集2名队员
                players = []
                for j in range(1, 3):
                    player_name = request.form.get(f'team{i}_player{j}')
                    if player_name:
                        # 查找或创建选手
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
                
                if len(players) == 2:  # 确保有2名队员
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
            flash(f'Successfully registered {len(teams_data)} houses for {event["name"]}!', 'success')
        
        return redirect(url_for('management_mixed_teams', key=key, event_id=event_id))
    
    registered_teams = list(db['mixed_teams'].find({'event_id': event_obj_id}))
    
    return render_template('management_mixed_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)


# ============= Mixed Team 成绩录入页面（射箭排位赛） =============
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
        # 录入排位赛成绩
        for key_name in request.form:
            if key_name.startswith('score_'):
                team_id = key_name.replace('score_', '')
                score = int(request.form[key_name])
                
                db['mixed_teams'].update_one(
                    {'_id': ObjectId(team_id)},
                    {'$set': {'qualifying_score': score}}
                )
        
        # 计算排名
        teams = list(db['mixed_teams'].find({
            'event_id': event_obj_id,
            'qualifying_score': {'$gt': 0}
        }))
        
        # 按分数排序（分数高的排前面）
        teams.sort(key=lambda x: x['qualifying_score'], reverse=True)
        
        # 更新排名
        for idx, team in enumerate(teams):
            db['mixed_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'qualifying_rank': idx + 1}}
            )
        
        flash('Qualifying scores recorded and rankings calculated!', 'success')
        return redirect(url_for('management_mixed_qualifying', key=key, event_id=event_id))
    
    teams = list(db['mixed_teams'].find({'event_id': event_obj_id}).sort('house_name', 1))
    
    return render_template('management_mixed_qualifying.html',
                         key=key,
                         event=event,
                         teams=teams)

# ============= Mixed Team 成绩录入（皮划艇） =============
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
        # 更新比赛结果
        for key_name in request.form:
            if key_name.startswith('minutes_') or key_name.startswith('seconds_'):
                team_id = key_name.replace('minutes_', '').replace('seconds_', '')
                
                # 获取分钟和秒钟
                minutes_key = f'minutes_{team_id}'
                seconds_key = f'seconds_{team_id}'
                
                minutes_str = request.form.get(minutes_key, '')
                seconds_str = request.form.get(seconds_key, '')
                
                # 计算总时间（秒）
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
        
        # 计算排名（排除DQ的队伍）
        teams = list(db['mixed_teams'].find({
            'event_id': event_obj_id,
            'disqualified': False,
            'result_time': {'$ne': None}
        }))
        
        # 按时间排序（时间短的赢）
        teams.sort(key=lambda x: x['result_time'])
        
        # 更新排名
        for idx, team in enumerate(teams):
            db['mixed_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'rank': idx + 1}}
            )
        
        flash('Results recorded and rankings calculated!', 'success')
        return redirect(url_for('management_mixed_kayak_results', key=key, event_id=event_id))
    
    # GET 请求：获取所有队伍
    teams = list(db['mixed_teams'].find({'event_id': event_obj_id}).sort('house_name', 1))
    
    return render_template('management_mixed_kayak_results.html',
                         key=key,
                         event=event,
                         teams=teams)

# ============= 团队赛事赛程安排 =============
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

# ============= 团队比分上传 =============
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

# ============= 个人赛事预赛设置 =============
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
    
    # 转换 ObjectId 为字符串，以便 JSON 序列化
    players_json = []
    for player in players:
        player_dict = {
            '_id': str(player['_id']),
            'name': player['name'],
            'house_id1': player['house_id1'],
            'medals': player.get('medals', 0)
        }
        players_json.append(player_dict)
    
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
    
    # 转换 heats 中的 ObjectId 为字符串
    for heat in heats:
        heat['_id'] = str(heat['_id'])
        heat['players'] = [str(pid) for pid in heat.get('players', [])]
        for player_id in heat.get('players', []):
            player_info = players_collection.find_one({'_id': ObjectId(player_id)})
            if player_info:
                heat[f'player_{player_id}_name'] = player_info['name']
                heat[f'player_{player_id}_house'] = player_info['house_id1']
    
    return render_template('management_individual_heats.html',
                         key=key,
                         event=event,
                         players=players_json,  # 使用转换后的 players_json
                         heats=heats)

# ============= 个人成绩录入 =============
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
        
        flash('Times recorded successfully!', 'success')
        return redirect(url_for('management_individual_times', key=key, event_id=event_id))
    
    # 修复：按 heat_number 升序排序
    heats = list(db['individual_heats'].find({'event_id': event_obj_id}).sort('heat_number', 1))
    
    # 获取所有选手信息
    all_players = {str(p['_id']): p for p in players_collection.find()}
    
    for heat in heats:
        heat['_id'] = str(heat['_id'])
        # 转换players列表为字符串
        if 'players' in heat:
            heat['players'] = [str(pid) for pid in heat['players']]
        
        # 为每个选手添加名称和学院信息
        for player_id in heat.get('players', []):
            player = all_players.get(player_id)
            if player:
                heat[f'player_{player_id}_name'] = player['name']
                heat[f'player_{player_id}_house'] = player['house_id1']
        
        # 处理结果中的选手信息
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

# ============= 淘汰赛创建路由（修改为使用house） =============
@app.route('/<key>/management/matches/create/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def create_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    if request.method == 'POST':
        # 收集所有选中的house ID
        house_ids = []
        
        # 获取house_count
        house_count = int(request.form.get('house_count', 12))
        
        # 收集所有match中的house
        for i in range(1, 9):  # 最多8场比赛（16个house）
            house1 = request.form.get(f'match{i}_house1')
            house2 = request.form.get(f'match{i}_house2')
            
            if house1:
                house_ids.append(house1)
            if house2:
                house_ids.append(house2)
        
        # 检查是否有重复house
        if len(set(house_ids)) != len(house_ids):
            flash('Each house can only be used once!', 'error')
            return redirect(url_for('create_matches', key=key, event_id=event_id))
        
        # 检查选中的house数量是否与预期一致
        if len(house_ids) > house_count:
            flash(f'You can only select up to {house_count} houses', 'error')
            return redirect(url_for('create_matches', key=key, event_id=event_id))
        
        # 获取每个house的代表选手
        player_ids = []
        for house_id in house_ids:
            # 查找该house的代表选手
            player = players_collection.find_one({'house_id1': house_id})
            if player:
                player_ids.append(player['_id'])
            else:
                flash(f'No representative player found for house {house_id}', 'error')
                return redirect(url_for('create_matches', key=key, event_id=event_id))
        
        # 删除现有比赛
        matches_collection.delete_many({'event_id': event_obj_id})
        
        try:
            # 使用选手ID创建比赛
            create_matches_from_ids(player_ids, event_obj_id)
            
            # 获取选手名字用于显示
            match_pairs = []
            for i in range(0, len(player_ids), 2):
                if i + 1 < len(player_ids):
                    p1 = players_collection.find_one({'_id': player_ids[i]})
                    p2 = players_collection.find_one({'_id': player_ids[i+1]})
                    if p1 and p2:
                        # 显示house ID而不是选手名字
                        house1 = p1['house_id1']
                        house2 = p2['house_id1']
                        match_pairs.append((house1, house2))
            
            match_list = '<br>'.join([f'Match {i+1}: {p[0]} vs {p[1]}' for i, p in enumerate(match_pairs)])
            flash(f'Tournament created successfully!<br>{match_list}', 'success')
        except Exception as e:
            flash(f'Error creating tournament: {str(e)}', 'error')
            print(f"❌ Error: {str(e)}")
        
        return redirect(url_for('management_events_list', key=key))
    
    # GET 请求：获取所有学院及其代表选手
    houses = list(houses_collection.find().sort('name', 1))
    houses_json = []
    
    for house in houses:
        # 查找该学院的代表选手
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
                         houses=houses_json,  # 传递houses数据
                         event_id=event_id)

# 在 main.py 的管理路由区域添加这个临时重定向
# ============= 比分上传路由（支持轮空） =============
# ============= 比分上传路由（修复晋级逻辑） =============
@app.route('/<key>/management/matches/all/<string:event_id>/<string:match_id>/', methods=['GET', 'POST'])
@login_required
def management_upload_scores(key, event_id, match_id):
    try:
        match_obj_id = ObjectId(match_id)
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid ID format', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))
    
    # 获取比赛信息
    match = matches_collection.find_one({'_id': match_obj_id})
    if not match:
        flash('Match not found', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))
    
    # 获取当前轮次
    current_round = match.get('round', 1)
    
    # 初始化选手信息
    player1 = None
    player2 = None
    player1_name = 'TBD'
    player2_name = 'TBD'
    player1_house = 'TBD'
    player2_house = 'TBD'
    player1_id = None
    player2_id = None
    
    # 获取所有round 0节点
    round0_nodes = {}
    if current_round == 1:
        all_nodes = list(matches_collection.find({
            'event_id': event_obj_id,
            'round': 0
        }))
        for node in all_nodes:
            round0_nodes[str(node['_id'])] = node
    
    # 根据轮次获取选手信息
    if match['round'] == 1:
        # 第一轮：从 last_match 的 winner 获取
        if match.get('last_match1_id'):
            last_match1_id = str(match['last_match1_id'])
            if last_match1_id in round0_nodes and round0_nodes[last_match1_id].get('winner_id'):
                player1 = players_collection.find_one({'_id': round0_nodes[last_match1_id]['winner_id']})
                if player1:
                    player1_name = player1['name']
                    player1_house = player1['house_id1']
                    player1_id = str(round0_nodes[last_match1_id]['winner_id'])
                    match['player1_id'] = round0_nodes[last_match1_id]['winner_id']
        
        if match.get('last_match2_id'):
            last_match2_id = str(match['last_match2_id'])
            if last_match2_id in round0_nodes and round0_nodes[last_match2_id].get('winner_id'):
                player2 = players_collection.find_one({'_id': round0_nodes[last_match2_id]['winner_id']})
                if player2:
                    player2_name = player2['name']
                    player2_house = player2['house_id1']
                    player2_id = str(round0_nodes[last_match2_id]['winner_id'])
                    match['player2_id'] = round0_nodes[last_match2_id]['winner_id']
    else:
        # 后续轮次：直接从 player1_id/player2_id 获取
        if match.get('player1_id'):
            player1 = players_collection.find_one({'_id': match['player1_id']})
            if player1:
                player1_name = player1['name']
                player1_house = player1['house_id1']
                player1_id = str(match['player1_id'])
        
        if match.get('player2_id'):
            player2 = players_collection.find_one({'_id': match['player2_id']})
            if player2:
                player2_name = player2['name']
                player2_house = player2['house_id1']
                player2_id = str(match['player2_id'])
    
    if request.method == 'POST':
        score1 = int(request.form['score1'])
        score2 = int(request.form['score2'])
        winner_id = request.form.get('winner')
        
        # 验证分数
        if score1 == score2 and score1 > 0:
            flash('Scores cannot be tied!', 'error')
            return redirect(request.url)
        
        # 转换 winner_id 为 ObjectId
        winner_obj_id = None
        if winner_id:
            try:
                winner_obj_id = ObjectId(winner_id)
            except:
                flash('Invalid winner ID', 'error')
                return redirect(request.url)
        
        # 更新当前比赛
        update_data = {
            'score1': score1,
            'score2': score2,
            'winner_id': winner_obj_id
        }
        
        result = matches_collection.update_one(
            {'_id': match_obj_id},
            {'$set': update_data}
        )
        
        if result.modified_count > 0:
            flash('Scores updated successfully!', 'success')
            
            # ========== 自动晋级逻辑 ==========
            if winner_obj_id:
                winner_player = players_collection.find_one({'_id': winner_obj_id})
                winner_name = winner_player['name'] if winner_player else 'Unknown'
                
                # 根据当前轮次确定下一轮
                if match['round'] == 1:
                    # 第一轮结束后，更新到第二轮
                    next_round = 2
                    
                    # 找到所有第二轮的比赛
                    next_round_matches = matches_collection.find({
                        'event_id': event_obj_id,
                        'round': next_round
                    })
                    
                    for next_match in next_round_matches:
                        # 检查这个比赛是否由当前比赛决定
                        if next_match.get('last_match1_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player1_id': winner_obj_id}}
                            )
                            flash(f'✅ {winner_name} advances to Semi Finals!', 'success')
                            
                        elif next_match.get('last_match2_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player2_id': winner_obj_id}}
                            )
                            flash(f'✅ {winner_name} advances to Semi Finals!', 'success')
                
                elif match['round'] == 2:
                    # 第二轮结束后，更新到第三轮
                    next_round = 3
                    
                    # 找到所有第三轮的比赛
                    next_round_matches = matches_collection.find({
                        'event_id': event_obj_id,
                        'round': next_round
                    })
                    
                    for next_match in next_round_matches:
                        if next_match.get('last_match1_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player1_id': winner_obj_id}}
                            )
                            flash(f'✅ {winner_name} advances to Finals!', 'success')
                            
                        elif next_match.get('last_match2_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player2_id': winner_obj_id}}
                            )
                            flash(f'✅ {winner_name} advances to Finals!', 'success')
                
                elif match['round'] == 3:
                    flash(f'✅ Final match completed! Winner: {winner_name}', 'success')
        else:
            flash('No changes made', 'info')
        
        # 返回对应的页面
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

# ============= 轮次管理路由 =============
# ============= 轮次管理路由（修复） =============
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
    
    # 获取赛事信息，判断应该有多少场比赛
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    # 根据选手数量计算应该有多少场比赛
    knockout_players = event.get('knockout_players', 12)
    
    # 获取该轮次的所有比赛
    all_matches = list(matches_collection.find({
        'event_id': event_obj_id,
        'round': round_num
    }).sort('_id', 1))
    
    # 根据选手数量过滤掉多余的比赛
    expected_matches = {
        1: knockout_players // 2,  # Round 1: 选手数/2
        2: knockout_players // 4,  # Round 2: 选手数/4
        3: 3 if knockout_players == 12 else knockout_players // 8  # Round 3: 12人时为3场，否则为选手数/8
    }
    
    expected_count = expected_matches.get(round_num, 0)
    matches = all_matches[:expected_count]  # 只取前expected_count场比赛
    
    print(f"Round {round_num}: Found {len(all_matches)} matches, showing {expected_count}")
    
    # 获取所有round 0节点
    round0_nodes = {}
    if round_num == 1:
        all_nodes = list(matches_collection.find({
            'event_id': event_obj_id,
            'round': 0
        }).sort('position', 1))  # 按position排序
        
        for i, node in enumerate(all_nodes):
            node_id = str(node['_id'])
            round0_nodes[node_id] = node
            # 如果没有position字段，添加一个
            if 'position' not in node:
                matches_collection.update_one(
                    {'_id': node['_id']},
                    {'$set': {'position': i}}
                )
                node['position'] = i
    
    match_list = []
    completed = 0
    
    for match in matches:
        player1 = None
        player2 = None
        winner = None
        
        if round_num == 1:
            # 第一轮从 last_match 获取
            if match.get('last_match1_id'):
                last_match1_id = str(match['last_match1_id'])
                if last_match1_id in round0_nodes and round0_nodes[last_match1_id].get('winner_id'):
                    player1 = players_collection.find_one({'_id': round0_nodes[last_match1_id]['winner_id']})
            
            if match.get('last_match2_id'):
                last_match2_id = str(match['last_match2_id'])
                if last_match2_id in round0_nodes and round0_nodes[last_match2_id].get('winner_id'):
                    player2 = players_collection.find_one({'_id': round0_nodes[last_match2_id]['winner_id']})
        else:
            # 第二、三轮直接从 player_id 获取，或者从last_match的胜者获取
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                # 查找上一轮的胜者
                prev_match = matches_collection.find_one({'_id': match['last_match1_id']})
                if prev_match and prev_match.get('winner_id'):
                    player1 = players_collection.find_one({'_id': prev_match['winner_id']})
                    # 更新当前比赛的player1_id
                    matches_collection.update_one(
                        {'_id': match['_id']},
                        {'$set': {'player1_id': prev_match['winner_id']}}
                    )
            
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                prev_match = matches_collection.find_one({'_id': match['last_match2_id']})
                if prev_match and prev_match.get('winner_id'):
                    player2 = players_collection.find_one({'_id': prev_match['winner_id']})
                    matches_collection.update_one(
                        {'_id': match['_id']},
                        {'$set': {'player2_id': prev_match['winner_id']}}
                    )
        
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
    
    # 计算其他轮次的完成情况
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
    
    total = len(match_list) if match_list else 1
    
    return render_template('management_round_matches.html',
                         key=key,
                         event_id=event_id,
                         round_num=round_num,
                         matches=match_list,
                         completed=completed,
                         total=total,
                         round1_completed=round1_completed,
                         round2_completed=round2_completed)

# ============= 比赛概览路由（修复排序和显示） =============
# ============= 比赛概览路由（修复round3_matches未定义错误） =============
@app.route('/<key>/management/matches/all/<string:event_id>/')
@login_required
def management_view_game_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    
    # 获取所有比赛
    all_matches = list(matches_collection.find({'event_id': event_obj_id}))
    
    print(f"\n=== DEBUG: Found {len(all_matches)} matches for event {event_id} ===")
    
    # 初始化变量，确保它们总是被定义
    round3_matches = []  # 确保这里初始化
    match_list = []
    round1_completed = 0
    round2_completed = 0
    
    # 如果没有比赛，直接返回
    if not all_matches:
        event = events_collection.find_one({'_id': event_obj_id})
        return render_template('management_view_game_matches.html', 
                             key=key, 
                             matches=match_list, 
                             round3_matches=round3_matches,
                             event_id=event_id,
                             event=event,
                             round1_completed=0,
                             round2_completed=0,
                             expected_qf=0,
                             expected_sf=0)
    
    # 首先获取所有round 0的节点，建立映射
    round0_nodes = {}
    round0_positions = {}  # 记录每个round0节点的位置
    
    for match in all_matches:
        if match['round'] == 0:
            node_id = str(match['_id'])
            round0_nodes[node_id] = match
            # 如果有position字段就用，没有就用索引
            if 'position' in match:
                round0_positions[node_id] = match['position']
    
    # 为每个比赛添加排序键
    for match in all_matches:
        if match['round'] == 0:
            continue
            
        # Round 1: 根据last_match的位置确定顺序
        if match['round'] == 1:
            sort_key = 999
            if match.get('last_match1_id'):
                last_id = str(match['last_match1_id'])
                if last_id in round0_positions:
                    # 两个last_match的位置决定这个QF的编号
                    pos = round0_positions[last_id]
                    sort_key = pos // 2  # 0,1 -> 0; 2,3 -> 1; 4,5 -> 2; 等等
            match['sort_key'] = sort_key
            
        # Round 2: 根据last_match的match_number确定顺序
        elif match['round'] == 2:
            sort_key = 999
            if match.get('last_match1_id'):
                # 查找对应的QF比赛
                qf_match = None
                for m in all_matches:
                    if str(m['_id']) == str(match['last_match1_id']):
                        qf_match = m
                        break
                if qf_match and 'sort_key' in qf_match:
                    sort_key = qf_match['sort_key'] // 2
            match['sort_key'] = sort_key
            
        # Round 3: 根据match_type确定顺序
        elif match['round'] == 3:
            type_order = {
                'round_robin_1': 1,
                'round_robin_2': 2, 
                'round_robin_3': 3
            }
            match['sort_key'] = type_order.get(match.get('match_type'), 999)
    
    # 按round和sort_key排序
    all_matches.sort(key=lambda x: (x['round'], x.get('sort_key', 999)))
    
    # 为每个round创建计数器
    qf_counter = 0
    sf_counter = 0
    
    for match in all_matches:
        # 跳过 round 0
        if match['round'] == 0:
            continue
            
        # 获取选手信息
        player1 = None
        player2 = None
        winner = None
        
        # 根据轮次获取选手信息
        if match['round'] == 1:
            # 第一轮：从 last_match 的 winner 获取
            qf_counter += 1
            
            if match.get('last_match1_id'):
                last_match1_id = str(match['last_match1_id'])
                if last_match1_id in round0_nodes and round0_nodes[last_match1_id].get('winner_id'):
                    player1 = players_collection.find_one({'_id': round0_nodes[last_match1_id]['winner_id']})
            
            if match.get('last_match2_id'):
                last_match2_id = str(match['last_match2_id'])
                if last_match2_id in round0_nodes and round0_nodes[last_match2_id].get('winner_id'):
                    player2 = players_collection.find_one({'_id': round0_nodes[last_match2_id]['winner_id']})
                    
        elif match['round'] == 2:
            # 第二轮：从 player1_id/player2_id 获取，或者从last_match的胜者获取
            sf_counter += 1
            
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                # 查找对应的QF比赛的胜者
                qf_match = None
                for m in all_matches:
                    if str(m['_id']) == str(match['last_match1_id']):
                        qf_match = m
                        break
                if qf_match and qf_match.get('winner_id'):
                    player1 = players_collection.find_one({'_id': qf_match['winner_id']})
                    # 更新player1_id
                    matches_collection.update_one(
                        {'_id': match['_id']},
                        {'$set': {'player1_id': qf_match['winner_id']}}
                    )
            
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                qf_match = None
                for m in all_matches:
                    if str(m['_id']) == str(match['last_match2_id']):
                        qf_match = m
                        break
                if qf_match and qf_match.get('winner_id'):
                    player2 = players_collection.find_one({'_id': qf_match['winner_id']})
                    matches_collection.update_one(
                        {'_id': match['_id']},
                        {'$set': {'player2_id': qf_match['winner_id']}}
                    )
                    
        elif match['round'] == 3:
            # 第三轮：从 player1_id/player2_id 获取，或者从last_match的胜者获取
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            elif match.get('last_match1_id'):
                sf_match = None
                for m in all_matches:
                    if str(m['_id']) == str(match['last_match1_id']):
                        sf_match = m
                        break
                if sf_match and sf_match.get('winner_id'):
                    player1 = players_collection.find_one({'_id': sf_match['winner_id']})
                    matches_collection.update_one(
                        {'_id': match['_id']},
                        {'$set': {'player1_id': sf_match['winner_id']}}
                    )
            
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
            elif match.get('last_match2_id'):
                sf_match = None
                for m in all_matches:
                    if str(m['_id']) == str(match['last_match2_id']):
                        sf_match = m
                        break
                if sf_match and sf_match.get('winner_id'):
                    player2 = players_collection.find_one({'_id': sf_match['winner_id']})
                    matches_collection.update_one(
                        {'_id': match['_id']},
                        {'$set': {'player2_id': sf_match['winner_id']}}
                    )
        
        # 获取胜者
        if match.get('winner_id'):
            winner = players_collection.find_one({'_id': match['winner_id']})
            if match['round'] == 1:
                round1_completed += 1
            elif match['round'] == 2:
                round2_completed += 1
        
        # 确定比赛的显示名称
        if match['round'] == 1:
            match_display = f"QF {qf_counter}"
        elif match['round'] == 2:
            match_display = f"SF {sf_counter}"
        elif match['round'] == 3:
            if match.get('match_type') == 'round_robin_1':
                match_display = "Final A"
            elif match.get('match_type') == 'round_robin_2':
                match_display = "Final B"
            elif match.get('match_type') == 'round_robin_3':
                match_display = "Final C"
            else:
                match_display = f"Final {len(round3_matches) + 1}"
        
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
            'winner_name': winner['name'] if winner else 'TBD',
            'match_type': match.get('match_type', 'regular'),
            'sort_key': match.get('sort_key', 999)
        }
        
        match_list.append(match_data)
        
        # 收集 Round 3 的比赛
        if match['round'] == 3:
            round3_matches.append(match_data)
    
    # 确保Round 3的比赛按正确顺序显示
    if round3_matches:
        round3_matches.sort(key=lambda x: x['match_display'])
    
    # 计算应该有多少场比赛
    total_players = len(round0_nodes)
    expected_qf = total_players // 2 if total_players > 0 else 0
    expected_sf = expected_qf // 2 if expected_qf > 0 else 0
    
    print(f"Total players: {total_players}")
    print(f"Expected QF: {expected_qf}, Actual QF: {qf_counter}")
    print(f"Expected SF: {expected_sf}, Actual SF: {sf_counter}")
    print(f"Round 1 completed: {round1_completed}/{expected_qf}")
    print(f"Round 2 completed: {round2_completed}/{expected_sf}")
    print(f"Round 3 matches: {len(round3_matches)}")
    
    # 获取赛事信息
    event = events_collection.find_one({'_id': event_obj_id})
    
    return render_template('management_view_game_matches.html', 
                         key=key, 
                         matches=match_list, 
                         round3_matches=round3_matches,  # 这里确保round3_matches被传递
                         event_id=event_id,
                         event=event,
                         round1_completed=round1_completed,
                         round2_completed=round2_completed,
                         expected_qf=expected_qf,
                         expected_sf=expected_sf)

# ============= 编辑赛事路由 =============
# ============= 编辑赛事路由（修改删除部分） =============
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
            # ========== 1. 先扣除这个比赛产生的积分 ==========
            first_player_id = event.get('manual_1st_player_id')
            second_player_id = event.get('manual_2nd_player_id')
            third_player_id = event.get('manual_3rd_player_id')
            
            if first_player_id or second_player_id or third_player_id:
                category = event.get('category', 'Individual')
                
                if first_player_id:
                    first_player = players_collection.find_one({'_id': first_player_id})
                    if first_player:
                        house_id = first_player['house_id1']
                        points = calculate_points(category, '1st', house_id)
                        houses_collection.update_one(
                            {'_id': house_id},
                            {'$inc': {'points': -points}}
                        )
                        print(f"Removed {points} points from {house_id} for 1st place")
                
                if second_player_id:
                    second_player = players_collection.find_one({'_id': second_player_id})
                    if second_player:
                        house_id = second_player['house_id1']
                        points = calculate_points(category, '2nd', house_id)
                        houses_collection.update_one(
                            {'_id': house_id},
                            {'$inc': {'points': -points}}
                        )
                        print(f"Removed {points} points from {house_id} for 2nd place")
                
                if third_player_id:
                    third_player = players_collection.find_one({'_id': third_player_id})
                    if third_player:
                        house_id = third_player['house_id1']
                        points = calculate_points(category, '3rd', house_id)
                        houses_collection.update_one(
                            {'_id': house_id},
                            {'$inc': {'points': -points}}
                        )
                        print(f"Removed {points} points from {house_id} for 3rd place")
            
            # ========== 2. 删除所有相关数据 ==========
            event_obj_id = ObjectId(event_id)
            
            # 删除主赛事
            events_collection.delete_one({'_id': event_obj_id})
            print(f"Deleted event: {event_id}")
            
            # 删除淘汰赛相关的比赛记录
            matches_result = matches_collection.delete_many({'event_id': event_obj_id})
            print(f"Deleted {matches_result.deleted_count} knockout matches")
            
            # 删除团队赛相关的比赛记录
            team_matches_result = db['team_matches'].delete_many({'event_id': event_obj_id})
            print(f"Deleted {team_matches_result.deleted_count} team matches")
            
            # 删除个人赛相关的 heats 记录
            individual_heats_result = db['individual_heats'].delete_many({'event_id': event_obj_id})
            print(f"Deleted {individual_heats_result.deleted_count} individual heats")
            
            # 删除接力赛相关的记录
            relay_teams_result = db['relay_teams'].delete_many({'event_id': event_obj_id})
            print(f"Deleted {relay_teams_result.deleted_count} relay teams")
            
            # 删除混合团体赛相关的记录
            mixed_teams_result = db['mixed_teams'].delete_many({'event_id': event_obj_id})
            print(f"Deleted {mixed_teams_result.deleted_count} mixed teams")
            
            flash(f'Event deleted successfully! Removed all associated data.', 'success')
            return redirect(url_for('management_events_list', key=key))
        
        # ========== 保存更改（非删除操作） ==========
        name = request.form.get('name', '').strip()
        start_time = request.form.get('start_time', '').strip()
        end_time = request.form.get('end_time', '').strip()
        status = request.form.get('status')
        category = request.form.get('category')
        description = request.form.get('description', '').strip()
        location = request.form.get('location', 'TBD').strip()
        
        if not name or not start_time or not end_time or not status or not category:
            flash('Please fill in all required fields', 'error')
            return redirect(request.url)
        
        if 'T' in start_time:
            start_time = start_time.replace('T', ' ')
        if 'T' in end_time:
            end_time = end_time.replace('T', ' ')
        
        if len(start_time.split(' ')) == 1:
            start_time = start_time + ' 00:00'
        if len(end_time.split(' ')) == 1:
            end_time = end_time + ' 00:00'
        
        update_data = {
            'name': name,
            'start_time': start_time,
            'end_time': end_time,
            'status': int(status),
            'category': category,
            'description': description,
            'location': location
        }
        
        print(f"Updating match {event_id} with data: {update_data}")
        
        result = events_collection.update_one(
            {'_id': ObjectId(event_id)},
            {'$set': update_data}
        )
        
        if result.modified_count > 0:
            flash('Match updated successfully!', 'success')
        else:
            flash('No changes were made', 'info')
        
        return redirect(url_for('management_events_list', key=key))
    
    # GET 请求：显示编辑表单
    if event.get('start_time'):
        if ' ' in event['start_time']:
            event['start_time_display'] = event['start_time'].replace(' ', 'T')
        else:
            event['start_time_display'] = event['start_time']
    else:
        event['start_time_display'] = ''
    
    if event.get('end_time'):
        if ' ' in event['end_time']:
            event['end_time_display'] = event['end_time'].replace(' ', 'T')
        else:
            event['end_time_display'] = event['end_time']
    else:
        event['end_time_display'] = ''
    
    return render_template('edit_match.html', event=event, key=key)

# ============= 接力赛队伍注册 =============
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
    
    # 获取所有学院作为队伍
    houses = list(houses_collection.find().sort('name', 1))
    
    if request.method == 'POST':
        teams_data = []
        
        # 收集表单提交的队伍信息
        for i in range(1, 13):  # 最多12个学院
            house_id = request.form.get(f'team{i}_house')
            if house_id:
                # 收集4名队员
                players = []
                for j in range(1, 5):
                    player_name = request.form.get(f'team{i}_player{j}')
                    if player_name:
                        # 查找或创建选手
                        player = players_collection.find_one({'name': player_name})
                        if not player:
                            # 如果选手不存在，创建新选手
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
                
                if len(players) == 4:  # 确保有4名队员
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
            # 删除旧的队伍记录
            db['relay_teams'].delete_many({'event_id': event_obj_id})
            # 插入新队伍
            db['relay_teams'].insert_many(teams_data)
            flash(f'Successfully registered {len(teams_data)} relay teams!', 'success')
        
        return redirect(url_for('management_relay_teams', key=key, event_id=event_id))
    
    # GET 请求：获取已注册的队伍
    registered_teams = list(db['relay_teams'].find({'event_id': event_obj_id}))
    
    return render_template('management_relay_teams.html',
                         key=key,
                         event=event,
                         houses=houses,
                         teams=registered_teams)


# ============= 接力赛成绩录入（修改时间处理） =============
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
        # 更新比赛结果
        for key_name in request.form:
            if key_name.startswith('minutes_') or key_name.startswith('seconds_'):
                team_id = key_name.replace('minutes_', '').replace('seconds_', '')
                
                # 获取分钟和秒钟
                minutes_key = f'minutes_{team_id}'
                seconds_key = f'seconds_{team_id}'
                
                minutes_str = request.form.get(minutes_key, '')
                seconds_str = request.form.get(seconds_key, '')
                
                # 计算总时间（秒）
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
                
                db['relay_teams'].update_one(
                    {'_id': ObjectId(team_id)},
                    {'$set': update_data}
                )
        
        # 计算排名（排除DQ的队伍）
        teams = list(db['relay_teams'].find({
            'event_id': event_obj_id,
            'disqualified': False,
            'result_time': {'$ne': None}
        }))
        
        # 按时间排序（时间短的赢）
        teams.sort(key=lambda x: x['result_time'])
        
        # 更新排名
        for idx, team in enumerate(teams):
            db['relay_teams'].update_one(
                {'_id': team['_id']},
                {'$set': {'rank': idx + 1}}
            )
        
        flash('Results recorded and rankings calculated!', 'success')
        return redirect(url_for('management_relay_results', key=key, event_id=event_id))
    
    # GET 请求：获取所有队伍
    teams = list(db['relay_teams'].find({'event_id': event_obj_id}).sort('heat', 1).sort('lane', 1))
    
    return render_template('management_relay_results.html',
                         key=key,
                         event=event,
                         teams=teams)



# ============= Mixed Team 决赛成绩录入 =============
@app.route('/<key>/management/mixed/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_mixed_archery_finals(key, event_id):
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
    
    # 确保 mixed_finals 集合存在
    if 'mixed_finals' not in db.list_collection_names():
        db.create_collection('mixed_finals')
    
    # 获取决赛数据
    finals = list(db['mixed_finals'].find({'event_id': event_obj_id}))
    
    if request.method == 'POST':
        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))
        
        # 更新比赛成绩
        db['mixed_finals'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {
                'score1': score1,
                'score2': score2,
                'status': 'completed'
            }}
        )
        
        # 获取更新的比赛
        match = db['mixed_finals'].find_one({'_id': ObjectId(match_id)})
        
        # 确定胜者
        winner_id = match['team1_id'] if score1 > score2 else match['team2_id']
        
        db['mixed_finals'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {'winner_id': winner_id}}
        )
        
        # 如果是半决赛，更新相应的决赛
        if match['round'] in ['semi_final_1', 'semi_final_2']:
            winner_team = db['mixed_teams'].find_one({'_id': winner_id})
            loser_id = match['team2_id'] if winner_id == match['team1_id'] else match['team1_id']
            loser_team = db['mixed_teams'].find_one({'_id': loser_id})
            
            if match['round'] == 'semi_final_1':
                # 胜者进金牌赛，败者进铜牌赛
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
            else:  # semi_final_2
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
        
        # 如果所有决赛都完成了，更新event的胜者
        all_finals = list(db['mixed_finals'].find({'event_id': event_obj_id}))
        gold_final = next((m for m in all_finals if m['round'] == 'gold_final'), None)
        bronze_final = next((m for m in all_finals if m['round'] == 'bronze_final'), None)
        
        if gold_final and gold_final.get('winner_id') and bronze_final and bronze_final.get('winner_id'):
            # 获取前三名
            gold_winner = db['mixed_teams'].find_one({'_id': gold_final['winner_id']})
            gold_loser_id = gold_final['team2_id'] if gold_final['winner_id'] == gold_final['team1_id'] else gold_final['team1_id']
            silver = db['mixed_teams'].find_one({'_id': gold_loser_id})
            bronze_winner = db['mixed_teams'].find_one({'_id': bronze_final['winner_id']})
            
            # 这里需要找到对应house的代表选手来记录个人胜者
            # 简化处理：先不记录个人胜者，只更新event状态
            events_collection.update_one(
                {'_id': event_obj_id},
                {'$set': {
                    'status': 2,
                    'finals_completed': True,
                    'gold_winner': gold_final['winner_id'],
                    'silver_winner': gold_loser_id,
                    'bronze_winner': bronze_final['winner_id']
                }}
            )
            
            flash('🎉 All finals completed!', 'success')
        
        flash('Score updated successfully!', 'success')
        return redirect(url_for('management_mixed_archery_finals', key=key, event_id=event_id))
    
    return render_template('management_mixed_archery_finals.html',
                         key=key,
                         event=event,
                         finals=finals)

# ============= Mixed Team 决赛成绩录入页面 =============
@app.route('/<key>/management/mixed/<string:event_id>/finals/scores/', methods=['GET', 'POST'])
@login_required
def management_mixed_finals_scores(key, event_id):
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
    
    # 获取决赛数据
    finals = list(db['mixed_finals'].find({'event_id': event_obj_id}))
    
    if request.method == 'POST':
        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))
        
        # 更新比赛成绩
        db['mixed_finals'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {
                'score1': score1,
                'score2': score2,
                'status': 'completed'
            }}
        )
        
        # 获取更新的比赛
        match = db['mixed_finals'].find_one({'_id': ObjectId(match_id)})
        
        # 确定胜者
        winner_id = match['team1_id'] if score1 > score2 else match['team2_id']
        
        db['mixed_finals'].update_one(
            {'_id': ObjectId(match_id)},
            {'$set': {'winner_id': winner_id}}
        )
        
        # 如果是半决赛，更新相应的决赛
        if match['round'] in ['semi_final_1', 'semi_final_2']:
            winner_team = db['mixed_teams'].find_one({'_id': winner_id})
            loser_id = match['team2_id'] if winner_id == match['team1_id'] else match['team1_id']
            loser_team = db['mixed_teams'].find_one({'_id': loser_id})
            
            if match['round'] == 'semi_final_1':
                # 胜者进金牌赛，败者进铜牌赛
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
            else:  # semi_final_2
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
        return redirect(url_for('management_mixed_finals_scores', key=key, event_id=event_id))
    
    return render_template('management_mixed_finals_scores.html',
                         key=key,
                         event=event,
                         finals=finals)

# ============= 紧急修复：将赛事改为Archery =============
@app.route('/<key>/management/fix-to-archery/<string:event_id>/')
@login_required
def fix_to_archery(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
        
        # 更新赛事为Archery
        result = events_collection.update_one(
            {'_id': event_obj_id},
            {
                '$set': {
                    'mixed_type': 'archery_team',
                    'name': 'Archery (Mixed Team)',  # 修正名称
                    'team_size': '2 participants',
                    'scoring_method': 'combined_score',
                    'qualification': 'top_4_advance',
                    'qualifying_arrows': 18,
                    'final_format': 'bronze_gold_finals',
                    'points_system': 'set_scoring'
                }
            }
        )
        
        if result.modified_count > 0:
            flash('✅ Event successfully fixed to Archery!', 'success')
        else:
            flash('No changes needed', 'info')
            
        return redirect(url_for('management_events_list', key=key))
    except Exception as e:
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('management_events_list', key=key))

# ============= 胜者提交路由 =============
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
        first_name = request.form.get('first_place', '')
        second_name = request.form.get('second_place', '')
        third_name = request.form.get('third_place', '')
        
        if not first_name or not second_name or not third_name:
            flash('Please fill in all three places', 'error')
            return redirect(request.url)
        
        first = players_collection.find_one({'name': first_name})
        second = players_collection.find_one({'name': second_name})
        third = players_collection.find_one({'name': third_name})
        
        if first and second and third:
            old_1st_id = event.get('manual_1st_player_id')
            old_2nd_id = event.get('manual_2nd_player_id')
            old_3rd_id = event.get('manual_3rd_player_id')
            
            if old_1st_id or old_2nd_id or old_3rd_id:
                category = event.get('category', 'Individual')
                
                old_players = []
                if old_1st_id:
                    old_player = players_collection.find_one({'_id': old_1st_id})
                    if old_player:
                        old_players.append((old_player, '1st'))
                
                if old_2nd_id:
                    old_player = players_collection.find_one({'_id': old_2nd_id})
                    if old_player:
                        old_players.append((old_player, '2nd'))
                
                if old_3rd_id:
                    old_player = players_collection.find_one({'_id': old_3rd_id})
                    if old_player:
                        old_players.append((old_player, '3rd'))
                
                for old_player, position in old_players:
                    house_id = old_player['house_id1']
                    old_points = calculate_points(category, position, house_id)
                    
                    houses_collection.update_one(
                        {'_id': house_id},
                        {'$inc': {'points': -old_points}}
                    )
            
            events_collection.update_one(
                {'_id': event_obj_id},
                {'$set': {
                    'manual_1st_player_id': first['_id'],
                    'manual_2nd_player_id': second['_id'],
                    'manual_3rd_player_id': third['_id'],
                    'status': 2,
                    'winner_updated_at': datetime.utcnow()
                }}
            )
            
            category = event.get('category', 'Individual')
            
            points1 = calculate_points(category, '1st', first['house_id1'])
            houses_collection.update_one(
                {'_id': first['house_id1']},
                {'$inc': {'points': points1}}
            )
            
            points2 = calculate_points(category, '2nd', second['house_id1'])
            houses_collection.update_one(
                {'_id': second['house_id1']},
                {'$inc': {'points': points2}}
            )
            
            points3 = calculate_points(category, '3rd', third['house_id1'])
            houses_collection.update_one(
                {'_id': third['house_id1']},
                {'$inc': {'points': points3}}
            )
            
            flash('Winners and house points updated successfully!', 'success')
        else:
            missing = []
            if not first: missing.append(first_name)
            if not second: missing.append(second_name)
            if not third: missing.append(third_name)
            flash(f'Players not found: {", ".join(missing)}', 'error')
        
        return redirect(url_for('management_events_list', key=key))
    
    return render_template('management_commit_winner.html', key=key, event=event)



# ============= 学院排名路由 =============
@app.route('/<key>/management/house_rankings/', methods=['GET', 'POST'])
@login_required
def house_rankings(key):
    if request.method == 'POST':
        house_id = request.form['house_id']
        
        points_str = request.form.get('participation_points', '0')
        try:
            participation_points = int(points_str) if points_str.strip() else 0
        except ValueError:
            participation_points = 0
            flash('Invalid points value, set to 0', 'warning')
        
        result = houses_collection.update_one(
            {'_id': house_id},
            {'$set': {'participation_points': participation_points}}
        )
        
        if result.modified_count > 0:
            flash(f'Participation points updated for house!', 'success')
        else:
            flash('No changes made', 'info')
            
        return redirect(url_for('house_rankings', key=key))
    
    houses = list(houses_collection.find().sort('points', -1))
    
    for house in houses:
        if 'participation_points' not in house:
            house['participation_points'] = 0
        house['total_points'] = house.get('points', 0) + house.get('participation_points', 0)
    
    return render_template('management_house_rankings.html', key=key, houses=houses)

# ============= 发布时间设置路由 =============
@app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    global RELEASE_TIME
    
    if request.method == 'POST':
        new_time = request.form['release_time']
        try:
            new_time = new_time.replace('T', ' ') + ':00'
            RELEASE_TIME = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
            flash(f'Release time updated to {new_time}', 'success')
        except ValueError as e:
            flash(f'Invalid time format. Use YYYY-MM-DD HH:MM:SS', 'error')
        
        return redirect(url_for('management_release_time', key=key))
    
    current_time = RELEASE_TIME.strftime('%Y-%m-%d %H:%M:%S')
    now = datetime.now()
    
    return render_template('management_release_time.html', 
                         key=key, 
                         current_time=current_time,
                         now=now,
                         release_time=RELEASE_TIME)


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

# ============= 模板上下文处理器 =============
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
    print("="*60)
    print("\n⚠️  确保你的防火墙允许端口5000的入站连接")
    print("📝 其他设备需要连接到同一个WiFi网络")
    print("="*60 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)