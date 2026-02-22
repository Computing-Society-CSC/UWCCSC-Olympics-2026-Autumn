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
    支持12名选手的完整淘汰赛：
    Round 0: 12个初始节点
    Round 1: 6场四分之一决赛
    Round 2: 3场半决赛
    Round 3: 循环赛（3个胜者两两对决）
    """
    print(f"🎯 Creating tournament bracket with {len(player_ids)} players for event {info_id}")
    
    # 转换所有ID为ObjectId
    player_objects = []
    for pid in player_ids:
        if isinstance(pid, str):
            player_objects.append(ObjectId(pid))
        else:
            player_objects.append(pid)
    
    # ========== ROUND 0: 初始节点 ==========
    round0_matches = []
    for player_id in player_objects:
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
            'created_at': datetime.utcnow()
        }
        result = matches_collection.insert_one(match)
        round0_matches.append(result.inserted_id)
        print(f"  Round 0: Created node {result.inserted_id}")
    
    # ========== ROUND 1: 四分之一决赛 (6场) ==========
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
                'created_at': datetime.utcnow()
            }
            result = matches_collection.insert_one(match)
            round1_matches.append(result.inserted_id)
            print(f"  Round 1: Created QF {result.inserted_id}")
    
    # ========== ROUND 2: 半决赛 (3场) ==========
    round2_matches = []
    
    # 半决赛 1: 由 QF1 和 QF2 的胜者对决
    if len(round1_matches) >= 2:
        semi1 = {
            'event_id': info_id,
            'round': 2,
            'last_match1_id': round1_matches[0],
            'last_match2_id': round1_matches[1],
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'winner_id': None,
            'match_type': 'semi_final_1',
            'created_at': datetime.utcnow()
        }
        result1 = matches_collection.insert_one(semi1)
        round2_matches.append(result1.inserted_id)
        print(f"  Round 2: Created SF1 {result1.inserted_id}")
    
    # 半决赛 2: 由 QF3 和 QF4 的胜者对决
    if len(round1_matches) >= 4:
        semi2 = {
            'event_id': info_id,
            'round': 2,
            'last_match1_id': round1_matches[2],
            'last_match2_id': round1_matches[3],
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'winner_id': None,
            'match_type': 'semi_final_2',
            'created_at': datetime.utcnow()
        }
        result2 = matches_collection.insert_one(semi2)
        round2_matches.append(result2.inserted_id)
        print(f"  Round 2: Created SF2 {result2.inserted_id}")
    
    # 半决赛 3: 由 QF5 和 QF6 的胜者对决
    if len(round1_matches) >= 6:
        semi3 = {
            'event_id': info_id,
            'round': 2,
            'last_match1_id': round1_matches[4],
            'last_match2_id': round1_matches[5],
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'winner_id': None,
            'match_type': 'semi_final_3',
            'created_at': datetime.utcnow()
        }
        result3 = matches_collection.insert_one(semi3)
        round2_matches.append(result3.inserted_id)
        print(f"  Round 2: Created SF3 {result3.inserted_id}")
    
    # ========== ROUND 3: 循环赛 (3个胜者两两对决) ==========
    if len(round2_matches) == 3:
        print(f"  Creating Round 3 round robin matches...")
        
        # 比赛1: SF1胜者 vs SF2胜者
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
            'created_at': datetime.utcnow()
        }
        result1 = matches_collection.insert_one(round3_match1)
        print(f"  Round 3: Created Match 1 (SF1 winner vs SF2 winner) {result1.inserted_id}")
        
        # 比赛2: SF1胜者 vs SF3胜者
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
            'created_at': datetime.utcnow()
        }
        result2 = matches_collection.insert_one(round3_match2)
        print(f"  Round 3: Created Match 2 (SF1 winner vs SF3 winner) {result2.inserted_id}")
        
        # 比赛3: SF2胜者 vs SF3胜者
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
            'created_at': datetime.utcnow()
        }
        result3 = matches_collection.insert_one(round3_match3)
        print(f"  Round 3: Created Match 3 (SF2 winner vs SF3 winner) {result3.inserted_id}")
        
        print(f"✅ Round 3 created successfully: 3 round robin matches")
    else:
        print(f"⚠️ Warning: Not enough round 2 matches to create round 3. Found {len(round2_matches)} matches")
    
    print(f"✅ Tournament created successfully for event {info_id}!")
    print(f"   Round 1: {len(round1_matches)} matches")
    print(f"   Round 2: {len(round2_matches)} matches")
    print(f"   Round 3: {len(round2_matches) == 3 and '3' or '0'} matches (round robin)")

def is_third_day_released():
    """检查第三天成绩是否到了发布时间"""
    now = datetime.now()
    return now >= RELEASE_TIME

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

# 启动时初始化
with app.app_context():
    init_default_data()

# ============= 辅助函数 =============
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

@app.route('/<key>/management/matches/all/', methods=['GET', 'POST'])
@login_required
def management_matches_all(key):
    if request.method == 'POST':
        # 转换时间格式：把 "T" 替换成空格
        start_time = request.form['start_time'].replace('T', ' ')
        end_time = request.form['end_time'].replace('T', ' ')
        
        # 创建新赛事
        new_event = {
            'name': request.form['name'],
            'start_time': start_time,
            'end_time': end_time,
            'status': int(request.form['status']),
            'category': request.form['category'],
            'description': request.form['description'],
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'hex_icon': None,
            'location': request.form.get('location', 'TBD'),
            'created_at': datetime.utcnow()
        }
        events_collection.insert_one(new_event)
        flash('Match created successfully!', 'success')
        return redirect(url_for('management_matches_all', key=key))
    
    events = list(events_collection.find().sort('status', -1))
    
    events_summary = []
    for event in events:
        winner_name = None
        if event.get('manual_1st_player_id'):
            winner = players_collection.find_one({'_id': event['manual_1st_player_id']})
            if winner:
                winner_name = winner['name']
        
        events_summary.append({
            'id': str(event['_id']),
            'name': event['name'],
            'status': event['status'],
            'start_time': event['start_time'],
            'end_time': event['end_time'],
            'winner': winner_name
        })
    
    return render_template('management_matches.html', matches=events_summary, key=key)

@app.route('/<key>/management/matches/edit/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def edit_match(key, event_id):
    # 获取比赛信息
    try:
        event = events_collection.find_one({'_id': ObjectId(event_id)})
    except:
        event = None
    
    if not event:
        flash('Match not found!', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    if request.method == 'POST':
        # 检查是否是删除操作
        if 'delete' in request.form:
            # ========== 1. 先扣除这个比赛产生的积分 ==========
            # 获取比赛的前三名
            first_player_id = event.get('manual_1st_player_id')
            second_player_id = event.get('manual_2nd_player_id')
            third_player_id = event.get('manual_3rd_player_id')
            
            if first_player_id or second_player_id or third_player_id:
                category = event.get('category', 'Individual')
                
                # 处理第一名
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
                
                # 处理第二名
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
                
                # 处理第三名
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
            
            # ========== 2. 删除比赛 ==========
            events_collection.delete_one({'_id': ObjectId(event_id)})
            
            # ========== 3. 删除相关的所有比赛记录 ==========
            matches_collection.delete_many({'event_id': ObjectId(event_id)})
            
            flash('Match deleted successfully! All associated points have been removed.', 'success')
            return redirect(url_for('management_matches_all', key=key))
        
        # ========== 保存更改 ==========
        # 获取表单数据
        name = request.form.get('name', '').strip()
        start_time = request.form.get('start_time', '').strip()
        end_time = request.form.get('end_time', '').strip()
        status = request.form.get('status')
        category = request.form.get('category')
        description = request.form.get('description', '').strip()
        location = request.form.get('location', 'TBD').strip()
        
        # 验证必填字段
        if not name or not start_time or not end_time or not status or not category:
            flash('Please fill in all required fields', 'error')
            return redirect(request.url)
        
        # 转换时间格式（如果有T的话）
        if 'T' in start_time:
            start_time = start_time.replace('T', ' ')
        if 'T' in end_time:
            end_time = end_time.replace('T', ' ')
        
        # 确保时间格式正确
        if len(start_time.split(' ')) == 1:
            start_time = start_time + ' 00:00'
        if len(end_time.split(' ')) == 1:
            end_time = end_time + ' 00:00'
        
        # 更新比赛信息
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
        
        return redirect(url_for('management_matches_all', key=key))
    
    # GET 请求：显示编辑表单
    # 为datetime-local输入框准备显示格式
    if event.get('start_time'):
        # 如果时间格式是 "YYYY-MM-DD HH:MM"，转换为 "YYYY-MM-DDTHH:MM"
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



# ============= 比赛创建路由 =============
@app.route('/<key>/management/matches/create/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def create_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    if request.method == 'POST':
        # 收集6场比赛的选手ID
        participant_ids = []
        
        for i in range(1, 7):
            player1_id = request.form.get(f'match{i}_player1')
            player2_id = request.form.get(f'match{i}_player2')
            
            if not player1_id or not player2_id:
                flash(f'Match {i} is incomplete!', 'error')
                return redirect(url_for('create_matches', key=key, event_id=event_id))
            
            participant_ids.append(player1_id)
            participant_ids.append(player2_id)
        
        # 检查是否有重复选手（12个学院不能重复）
        if len(set(participant_ids)) != 12:
            flash('Each house can only be used once!', 'error')
            return redirect(url_for('create_matches', key=key, event_id=event_id))
        
        # 删除现有比赛
        matches_collection.delete_many({'event_id': event_obj_id})
        
        try:
            # 使用ID创建比赛
            create_matches_from_ids(participant_ids, event_obj_id)
            
            # 检查是否创建了 Round 3
            round3_count = matches_collection.count_documents({
                'event_id': event_obj_id,
                'round': 3
            })
            print(f"🔍 DEBUG: After creation, Round 3 matches count: {round3_count}")
            
            # 获取选手名字用于显示
            match_pairs = []
            for i in range(0, 12, 2):
                p1 = players_collection.find_one({'_id': ObjectId(participant_ids[i])})
                p2 = players_collection.find_one({'_id': ObjectId(participant_ids[i+1])})
                if p1 and p2:
                    match_pairs.append((p1['name'], p2['name']))
            
            match_list = '<br>'.join([f'Match {i+1}: {p[0]} vs {p[1]}' for i, p in enumerate(match_pairs)])
            flash(f'Matches created successfully!<br>{match_list}', 'success')
        except Exception as e:
            flash(f'Error creating matches: {str(e)}', 'error')
            print(f"❌ Error: {str(e)}")
        
        return redirect(url_for('management_matches_all', key=key))
    
    # GET 请求：获取所有选手
    players = list(players_collection.find().sort('name', 1))
    players_json = []
    for player in players:
        players_json.append({
            '_id': str(player['_id']),
            'name': player['name'],
            'house_id1': player['house_id1'],
            'medals': player['medals']
        })
    
    event = events_collection.find_one({'_id': event_obj_id})
    
    return render_template('create_matches.html', 
                         key=key, 
                         event=event, 
                         players=players_json,
                         event_id=event_id)

# ============= 比分上传路由 =============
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
    
    # 根据轮次获取选手信息
    if match['round'] == 1:
        # 第一轮：从 last_match 的 winner 获取
        if match.get('last_match1_id'):
            last_match1 = matches_collection.find_one({'_id': match['last_match1_id']})
            if last_match1 and last_match1.get('winner_id'):
                player1 = players_collection.find_one({'_id': last_match1['winner_id']})
                if player1:
                    player1_name = player1['name']
                    player1_house = player1['house_id1']
                    player1_id = str(last_match1['winner_id'])
                    match['player1_id'] = last_match1['winner_id']
        
        if match.get('last_match2_id'):
            last_match2 = matches_collection.find_one({'_id': match['last_match2_id']})
            if last_match2 and last_match2.get('winner_id'):
                player2 = players_collection.find_one({'_id': last_match2['winner_id']})
                if player2:
                    player2_name = player2['name']
                    player2_house = player2['house_id1']
                    player2_id = str(last_match2['winner_id'])
                    match['player2_id'] = last_match2['winner_id']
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
        
        # 验证分数不能相同（除非都是0）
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
        
        # 更新当前比赛
        result = matches_collection.update_one(
            {'_id': match_obj_id},
            {'$set': update_data}
        )
        
        if result.modified_count > 0:
            flash('Scores updated successfully!', 'success')
            
            # ========== 自动晋级逻辑 ==========
            if winner_obj_id:
                # 获取胜者信息用于显示
                winner_player = players_collection.find_one({'_id': winner_obj_id})
                winner_name = winner_player['name'] if winner_player else 'Unknown'
                
                # 根据当前轮次确定下一轮
                if match['round'] == 1:
                    # 第一轮结束后，更新到第二轮（半决赛）
                    next_round = 2
                    
                    # 找到所有第二轮的比赛
                    next_round_matches = matches_collection.find({
                        'event_id': event_obj_id,
                        'round': next_round
                    })
                    
                    updated_count = 0
                    for next_match in next_round_matches:
                        # 检查这个半决赛是否由当前比赛决定
                        if next_match.get('last_match1_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player1_id': winner_obj_id}}
                            )
                            updated_count += 1
                            flash(f'✅ {winner_name} advances to Semi Finals!', 'success')
                            
                        elif next_match.get('last_match2_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player2_id': winner_obj_id}}
                            )
                            updated_count += 1
                            flash(f'✅ {winner_name} advances to Semi Finals!', 'success')
                
                elif match['round'] == 2:
                    # 第二轮结束后，更新到第三轮（循环赛）
                    next_round = 3
                    
                    # 找到所有第三轮的比赛
                    next_round_matches = matches_collection.find({
                        'event_id': event_obj_id,
                        'round': next_round
                    })
                    
                    updated_count = 0
                    for next_match in next_round_matches:
                        # 检查这个循环赛是否由当前半决赛决定
                        if next_match.get('last_match1_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player1_id': winner_obj_id}}
                            )
                            updated_count += 1
                            flash(f'✅ {winner_name} advances to Round Robin!', 'success')
                            
                        elif next_match.get('last_match2_id') == match_obj_id:
                            matches_collection.update_one(
                                {'_id': next_match['_id']},
                                {'$set': {'player2_id': winner_obj_id}}
                            )
                            updated_count += 1
                            flash(f'✅ {winner_name} advances to Round Robin!', 'success')
                
                elif match['round'] == 3:
                    # 第三轮比赛，记录胜者用于最终排名
                    flash(f'✅ Round Robin match completed! Winner: {winner_name}', 'success')
        else:
            flash('No changes made', 'info')
        
        # ========== 返回当前轮次的页面 ==========
        if current_round in [1, 2]:
            # 如果是 Round 1 或 Round 2，返回对应的轮次页面
            return redirect(url_for('management_round_matches_view', key=key, event_id=event_id, round_num=current_round))
        else:
            # 如果是 Round 3，返回 overview 页面
            return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))
    
    # GET 请求：渲染模板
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
@app.route('/<key>/management/matches/round/<string:event_id>/<int:round_num>/')
@login_required
def management_round_matches_view(key, event_id, round_num):
    # 只允许 round 1, 2, 3
    if round_num not in [1, 2, 3]:
        flash('Invalid round number', 'error')
        return redirect(url_for('management_view_game_matches', key=key, event_id=event_id))
    
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    # 获取该轮次的所有比赛
    matches = list(matches_collection.find({
        'event_id': event_obj_id,
        'round': round_num
    }).sort('_id', 1))
    
    match_list = []
    completed = 0
    
    for match in matches:
        # 获取选手信息
        player1 = None
        player2 = None
        winner = None
        
        if round_num == 1:
            # 第一轮从 last_match 获取
            if match.get('last_match1_id'):
                last_match1 = matches_collection.find_one({'_id': match['last_match1_id']})
                if last_match1 and last_match1.get('winner_id'):
                    player1 = players_collection.find_one({'_id': last_match1['winner_id']})
            if match.get('last_match2_id'):
                last_match2 = matches_collection.find_one({'_id': match['last_match2_id']})
                if last_match2 and last_match2.get('winner_id'):
                    player2 = players_collection.find_one({'_id': last_match2['winner_id']})
        else:
            # 第二、三轮直接从 player_id 获取
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
        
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
    
    # 获取完成统计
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
    
    total = len(matches) if len(matches) > 0 else 1
    
    return render_template('management_round_matches.html',
                         key=key,
                         event_id=event_id,
                         round_num=round_num,
                         matches=match_list,
                         completed=completed,
                         total=total,
                         round1_completed=round1_completed,
                         round2_completed=round2_completed)

# ============= 比赛概览路由 =============
@app.route('/<key>/management/matches/all/<string:event_id>/')
@login_required
def management_view_game_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    # 获取所有比赛，按轮次排序
    all_matches = list(matches_collection.find({'event_id': event_obj_id}).sort('round', 1))
    
    print(f"\n=== DEBUG: Found {len(all_matches)} matches for event {event_id} ===")
    rounds_count = {}
    for m in all_matches:
        round_num = m['round']
        rounds_count[round_num] = rounds_count.get(round_num, 0) + 1
    print(f"Matches by round: {rounds_count}")
    
    match_list = []
    round1_completed = 0
    round2_completed = 0
    round3_matches = []
    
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
            if match.get('last_match1_id'):
                last_match1 = matches_collection.find_one({'_id': match['last_match1_id']})
                if last_match1 and last_match1.get('winner_id'):
                    player1 = players_collection.find_one({'_id': last_match1['winner_id']})
            if match.get('last_match2_id'):
                last_match2 = matches_collection.find_one({'_id': match['last_match2_id']})
                if last_match2 and last_match2.get('winner_id'):
                    player2 = players_collection.find_one({'_id': last_match2['winner_id']})
        else:
            # 第二、三轮：直接从 player1_id/player2_id 获取
            if match.get('player1_id'):
                player1 = players_collection.find_one({'_id': match['player1_id']})
            if match.get('player2_id'):
                player2 = players_collection.find_one({'_id': match['player2_id']})
        
        if match.get('winner_id'):
            winner = players_collection.find_one({'_id': match['winner_id']})
            if match['round'] == 1:
                round1_completed += 1
            elif match['round'] == 2:
                round2_completed += 1
        
        match_data = {
            'round_number': match['round'],
            'match_id': event_id,
            'match_uni_id': str(match['_id']),
            'player1_name': player1['name'] if player1 else 'TBD',
            'player1_house': player1['house_id1'] if player1 else 'TBD',
            'player2_name': player2['name'] if player2 else 'TBD',
            'player2_house': player2['house_id1'] if player2 else 'TBD',
            'score1': match.get('score1', '-'),
            'score2': match.get('score2', '-'),
            'winner_name': winner['name'] if winner else 'TBD',
            'match_type': match.get('match_type', 'regular')
        }
        
        match_list.append(match_data)
        
        # 收集 Round 3 的比赛
        if match['round'] == 3:
            round3_matches.append(match_data)
    
    print(f"Round 1 completed: {round1_completed}/6")
    print(f"Round 2 completed: {round2_completed}/3")
    print(f"Round 3 matches found: {len(round3_matches)}")
    for i, m in enumerate(round3_matches):
        print(f"  Round 3 match {i+1}: {m['player1_name']} vs {m['player2_name']}")
    
    # 获取赛事信息
    event = events_collection.find_one({'_id': event_obj_id})
    
    return render_template('management_view_game_matches.html', 
                         key=key, 
                         matches=match_list, 
                         round3_matches=round3_matches,
                         event_id=event_id,
                         event=event,
                         round1_completed=round1_completed,
                         round2_completed=round2_completed)

# ============= 胜者提交路由 =============
@app.route('/<key>/management/matches/all/<string:event_id>/win/', methods=['GET', 'POST'])
@login_required
def management_save_winner(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    event = events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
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
            # 打印调试信息
            print(f"\n=== Updating winners for event {event['name']} ===")
            print(f"1st: {first['name']} ({first['house_id1']})")
            print(f"2nd: {second['name']} ({second['house_id1']})")
            print(f"3rd: {third['name']} ({third['house_id1']})")
            
            # 检查是否已有前三名记录，如果有则先扣除旧积分
            old_1st_id = event.get('manual_1st_player_id')
            old_2nd_id = event.get('manual_2nd_player_id')
            old_3rd_id = event.get('manual_3rd_player_id')
            
            # 如果有旧记录，先扣除这些学院的积分
            if old_1st_id or old_2nd_id or old_3rd_id:
                category = event.get('category', 'Individual')
                print(f"Removing old points for category: {category}")
                
                # 获取旧的选手信息并扣除积分
                old_players = []
                if old_1st_id:
                    old_player = players_collection.find_one({'_id': old_1st_id})
                    if old_player:
                        old_players.append((old_player, '1st'))
                        print(f"Old 1st: {old_player['name']} ({old_player['house_id1']})")
                
                if old_2nd_id:
                    old_player = players_collection.find_one({'_id': old_2nd_id})
                    if old_player:
                        old_players.append((old_player, '2nd'))
                        print(f"Old 2nd: {old_player['name']} ({old_player['house_id1']})")
                
                if old_3rd_id:
                    old_player = players_collection.find_one({'_id': old_3rd_id})
                    if old_player:
                        old_players.append((old_player, '3rd'))
                        print(f"Old 3rd: {old_player['name']} ({old_player['house_id1']})")
                
                # 扣除旧的积分
                for old_player, position in old_players:
                    house_id = old_player['house_id1']
                    old_points = calculate_points(category, position, house_id)
                    
                    result = houses_collection.update_one(
                        {'_id': house_id},
                        {'$inc': {'points': -old_points}}
                    )
                    if result.modified_count > 0:
                        print(f"Removed {old_points} points from {house_id} for {position}")
            
            # 更新赛事前三名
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
            
            # 计算并添加新积分 - 确保顺序正确
            category = event.get('category', 'Individual')
            print(f"\nAdding new points for category: {category}")
            
            # 第一名
            points1 = calculate_points(category, '1st', first['house_id1'])
            result1 = houses_collection.update_one(
                {'_id': first['house_id1']},
                {'$inc': {'points': points1}}
            )
            print(f"Added {points1} points to {first['house_id1']} for 1st place")
            
            # 第二名
            points2 = calculate_points(category, '2nd', second['house_id1'])
            result2 = houses_collection.update_one(
                {'_id': second['house_id1']},
                {'$inc': {'points': points2}}
            )
            print(f"Added {points2} points to {second['house_id1']} for 2nd place")
            
            # 第三名
            points3 = calculate_points(category, '3rd', third['house_id1'])
            result3 = houses_collection.update_one(
                {'_id': third['house_id1']},
                {'$inc': {'points': points3}}
            )
            print(f"Added {points3} points to {third['house_id1']} for 3rd place")
            
            flash('Winners and house points updated successfully!', 'success')
        else:
            missing = []
            if not first: missing.append(first_name)
            if not second: missing.append(second_name)
            if not third: missing.append(third_name)
            flash(f'Players not found: {", ".join(missing)}', 'error')
        
        return redirect(url_for('management_matches_all', key=key))
    
    return render_template('management_commit_winner.html', key=key, event=event)


# ============= 学院排名路由 =============
@app.route('/<key>/management/house_rankings/', methods=['GET', 'POST'])
@login_required
def house_rankings(key):
    if request.method == 'POST':
        house_id = request.form['house_id']
        
        # 获取participation points值，如果是空字符串则设为0
        points_str = request.form.get('participation_points', '0')
        try:
            participation_points = int(points_str) if points_str.strip() else 0
        except ValueError:
            participation_points = 0
            flash('Invalid points value, set to 0', 'warning')
        
        # 更新参与分，保持比赛积分不变
        result = houses_collection.update_one(
            {'_id': house_id},
            {'$set': {'participation_points': participation_points}}
        )
        
        if result.modified_count > 0:
            flash(f'Participation points updated for house!', 'success')
        else:
            flash('No changes made', 'info')
            
        return redirect(url_for('house_rankings', key=key))
    
    # GET 请求：获取所有学院
    houses = list(houses_collection.find().sort('points', -1))
    
    # 确保每个house都有participation_points字段
    for house in houses:
        if 'participation_points' not in house:
            house['participation_points'] = 0
        # 计算总积分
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
            # 转换 datetime-local 格式 (YYYY-MM-DDTHH:MM) 到数据库格式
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
                         release_time=RELEASE_TIME)  # 传递 datetime 对象

# ============= 错误处理 =============
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

# ============= 模板上下文处理器 =============
@app.context_processor
def utility_processor():
    return dict(now=datetime.now)

if __name__ == '__main__':
    # 获取本机IP地址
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
    
    # 运行在0.0.0.0上，允许所有网络接口访问
    # debug=False 可以提高性能，但开发时可以用True
    app.run(host='0.0.0.0', port=5000, debug=True, threaded=True)