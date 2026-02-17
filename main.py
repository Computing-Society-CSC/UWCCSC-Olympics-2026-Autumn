# main.py - CSC Olympics 2026 后端完整代码
from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
from functools import wraps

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
THIRD_DAY_RELEASE_TIME = os.getenv('THIRD_DAY_RELEASE_TIME', '2026-03-16 20:00:00')
RELEASE_TIME = datetime.strptime(THIRD_DAY_RELEASE_TIME, '%Y-%m-%d %H:%M:%S')

def is_third_day_released():
    """检查第三天成绩是否到了发布时间"""
    now = datetime.now()
    return now >= RELEASE_TIME

# ============= 初始化默认数据 =============
def init_default_data():
    # 默认学院
    default_houses = [
        {"_id": "A3", "name": "Bari", "color": "#FFD733", "points": 0, "color_name": "Gold"},
        {"_id": "A4", "name": "Ikhaya", "color": "#FFFFFF", "points": 0, "color_name": "White"},
        {"_id": "A5", "name": "Ruka", "color": "#14B4B7", "points": 0, "color_name": "Teal"},
        {"_id": "A6", "name": "Meraki", "color": "#0B7FCF", "points": 0, "color_name": "Blue"},
        {"_id": "B3", "name": "Baile", "color": "#0F5D10", "points": 0, "color_name": "Green"},
        {"_id": "B4", "name": "Hogan", "color": "#7D0D0D", "points": 0, "color_name": "Maroon"},
        {"_id": "B5", "name": "Heimat", "color": "#4F0606", "points": 0, "color_name": "Burgundy"},
        {"_id": "C3", "name": "Bandele", "color": "#620071", "points": 0, "color_name": "Purple"},
        {"_id": "C4", "name": "Bayt", "color": "#0B8FAD", "points": 0, "color_name": "Cyan"},
        {"_id": "C5", "name": "Efie", "color": "#E78715", "points": 0, "color_name": "Orange"},
        {"_id": "C6", "name": "Ohana", "color": "#EF5DC7", "points": 0, "color_name": "Pink"},
        {"_id": "F0", "name": "Faculty Team", "color": "#000000", "points": 0, "color_name": "Black"},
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
    
    # 特殊处理 Baile (B3) 和 Efie (C5)
    if house_id in ['B3', 'C5']:
        return int(base_points * 1.0)  # 目前是1倍，可以改为2倍
    
    return base_points

def create_next_round(event_id, previous_match_ids, round_num):
    """递归创建下一轮比赛"""
    if len(previous_match_ids) <= 1:
        return
    
    next_round_matches = []
    for i in range(0, len(previous_match_ids), 2):
        if i + 1 < len(previous_match_ids):
            match = {
                'event_id': event_id,
                'round': round_num,
                'last_match1_id': previous_match_ids[i],
                'last_match2_id': previous_match_ids[i + 1],
                'player1_id': None,
                'player2_id': None,
                'score1': 0,
                'score2': 0,
                'winner_id': None
            }
            result = matches_collection.insert_one(match)
            next_round_matches.append(result.inserted_id)
    
    # 处理奇数情况
    if len(previous_match_ids) % 2 == 1:
        next_round_matches.append(previous_match_ids[-1])
    
    # 继续创建下一轮
    create_next_round(event_id, next_round_matches, round_num + 1)

def create_matches_from_names(participant_names, info_id):
    """
    从选手名单创建比赛
    """
    # 获取选手ID
    player_ids = []
    for name in participant_names:
        player = players_collection.find_one({'name': name.strip()})
        if player:
            player_ids.append(player['_id'])
        else:
            raise ValueError(f"Player '{name}' not found.")
    
    # 创建第一轮比赛（每个选手作为胜者，round 0）
    round0_matches = []
    for player_id in player_ids:
        match = {
            'event_id': info_id,
            'round': 0,
            'winner_id': player_id,
            'player1_id': None,
            'player2_id': None,
            'score1': 0,
            'score2': 0,
            'last_match1_id': None,
            'last_match2_id': None
        }
        result = matches_collection.insert_one(match)
        round0_matches.append(result.inserted_id)
    
    # 创建后续轮次
    create_next_round(info_id, round0_matches, 1)

# ============= 公开路由 =============
@app.route('/')
@app.route('/home')
def home():
    # 获取所有学院，按积分排序
    houses = list(houses_collection.find().sort('points', -1))
    
    # 前三名学院
    top_3_houses = []
    for idx, house in enumerate(houses[:3]):
        top_3_houses.append({
            'rank': idx + 1,
            'name': house['name'],
            'points': house['points'],
            'color_name': house.get('color_name', 'House')
        })
    
    # 获取当天日期
    today = datetime.now().strftime('%Y-%m-%d')
    today_display = datetime.now().strftime('%A, %B %d')
    
    # 判断今天是不是第三天（假设第三天是2026-03-16）
    is_third_day = today == '2026-03-16'
    third_day_released = is_third_day_released()
    
    # 获取当天赛事 - 根据时间控制显示
    if is_third_day and not third_day_released:
        # 如果是第三天但还没到发布时间，只显示进行中的比赛，不显示已完成的
        today_events = list(events_collection.find({
            'start_time': {'$regex': f'^{today}'},
            'status': {'$ne': 2}  # 不显示已完成的比赛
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
    is_third_day = today == '2026-03-16'
    third_day_released = is_third_day_released()
    
    house_rankings = []
    color_map = {}
    
    # 如果是第三天但未发布，显示"待发布"状态
    if is_third_day and not third_day_released:
        for idx, house in enumerate(houses):
            house_rankings.append({
                'rank': '?',
                'name': house['name'],
                'points': '🔒 TBD'
            })
            color_map[house['name']] = house['color']
        
        flash_message = "🏆 Final house rankings will be revealed at the closing ceremony tonight!"
    else:
        # 正常显示
        for idx, house in enumerate(houses):
            house_rankings.append({
                'rank': idx + 1,
                'name': house['name'],
                'points': house['points']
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
            'id': str(event['_id']),  # 转换为字符串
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
            # 删除比赛
            events_collection.delete_one({'_id': ObjectId(event_id)})
            # 删除相关的所有比赛记录
            matches_collection.delete_many({'event_id': ObjectId(event_id)})
            flash('Match deleted successfully!', 'success')
            return redirect(url_for('management_matches_all', key=key))
        
        # 转换时间格式
        start_time = request.form['start_time'].replace('T', ' ')
        end_time = request.form['end_time'].replace('T', ' ')
        
        # 更新比赛信息
        events_collection.update_one(
            {'_id': ObjectId(event_id)},
            {'$set': {
                'name': request.form['name'],
                'start_time': start_time,
                'end_time': end_time,
                'status': int(request.form['status']),
                'category': request.form['category'],
                'description': request.form['description'],
                'location': request.form.get('location', 'TBD')
            }}
        )
        flash('Match updated successfully!', 'success')
        return redirect(url_for('management_matches_all', key=key))
    
    # 为datetime-local输入框准备显示格式
    if event.get('start_time'):
        event['start_time_display'] = event['start_time'].replace(' ', 'T')
    if event.get('end_time'):
        event['end_time_display'] = event['end_time'].replace(' ', 'T')
    
    return render_template('edit_match.html', event=event, key=key)

@app.route('/<key>/management/players/', methods=['GET', 'POST'])
@login_required
def manage_players(key):
    if request.method == 'POST':
        if 'delete_player' in request.form:
            player_id = request.form['delete_player']  # 先不要转 int
            try:
                # 尝试作为 ObjectId 删除
                from bson.objectid import ObjectId
                result = players_collection.delete_one({'_id': ObjectId(player_id)})
                if result.deleted_count > 0:
                    flash('Player deleted successfully!', 'success')
                else:
                    flash('Player not found!', 'error')
            except:
                # 如果失败，尝试作为整数删除
                try:
                    result = players_collection.delete_one({'_id': int(player_id)})
                    if result.deleted_count > 0:
                        flash('Player deleted successfully!', 'success')
                    else:
                        flash('Player not found!', 'error')
                except:
                    flash('Invalid player ID!', 'error')
            
            return redirect(url_for('manage_players', key=key))
        
        # 添加新选手
        new_player = {
            'name': request.form['name'],
            'medals': int(request.form['medals']),
            'house_id1': request.form['house1'],
            'house_id2': request.form.get('house2') if request.form.get('house2') != '0' else None,
            'created_at': datetime.utcnow()
        }
        players_collection.insert_one(new_player)
        flash('Player added successfully!', 'success')
        return redirect(url_for('manage_players', key=key))
    
    players = list(players_collection.find().sort('name', 1))
    houses = list(houses_collection.find())
    
    # 转换 ID 为字符串，方便模板使用
    for player in players:
        player['_id_str'] = str(player['_id'])
    
    return render_template('manage_players.html', players=players, houses=houses, key=key)

@app.route('/<key>/management/players/edit/<string:player_id>/', methods=['GET', 'POST'])
@login_required
def edit_player(key, player_id):
    # 尝试用不同方式查找选手
    player = None
    
    # 先尝试作为 ObjectId
    try:
        from bson.objectid import ObjectId
        player = players_collection.find_one({'_id': ObjectId(player_id)})
    except:
        pass
    
    # 如果没找到，尝试作为整数
    if not player:
        try:
            player = players_collection.find_one({'_id': int(player_id)})
        except:
            pass
    
    if not player:
        flash('Player not found!', 'error')
        return redirect(url_for('manage_players', key=key))
    
    if request.method == 'POST':
        # 更新选手信息
        update_data = {
            'name': request.form['name'],
            'medals': int(request.form['medals']),
            'house_id1': request.form['house1'],
            'house_id2': request.form.get('house2') if request.form.get('house2') != '0' else None
        }
        
        players_collection.update_one(
            {'_id': player['_id']},
            {'$set': update_data}
        )
        flash('Player updated successfully!', 'success')
        return redirect(url_for('manage_players', key=key))
    
    houses = list(houses_collection.find())
    return render_template('edit_player.html', player=player, houses=houses, key=key)

# ============= 修复后的管理路由 =============

@app.route('/<key>/management/matches/create/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def create_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    if request.method == 'POST':
        # 从隐藏字段获取选手ID列表
        participant_ids = request.form['participant_ids'].split(',')
        
        # 获取选手名字（用于显示）
        participant_names = []
        for pid in participant_ids:
            player = players_collection.find_one({'_id': int(pid)})
            if player:
                participant_names.append(player['name'])
            else:
                flash(f'Player with ID {pid} not found!', 'error')
                return redirect(url_for('create_matches', key=key, event_id=event_id))
        
        # 删除现有比赛
        matches_collection.delete_many({'event_id': event_obj_id})
        
        try:
            # 创建比赛
            create_matches_from_names(participant_names, event_obj_id)
            flash('Matches created successfully!', 'success')
        except ValueError as e:
            flash(str(e), 'error')
        except Exception as e:
            flash(f'An error occurred: {str(e)}', 'error')
        
        return redirect(url_for('management_matches_all', key=key))
    
    # GET 请求：获取所有选手供选择
    players = list(players_collection.find().sort('name', 1))
    
    # 将 ObjectId 转换为字符串
    players_json = []
    for player in players:
        players_json.append({
            '_id': str(player['_id']),  # 转换 ObjectId 为字符串
            'name': player['name'],
            'house_id1': player['house_id1'],
            'medals': player['medals']
        })
    
    event = events_collection.find_one({'_id': event_obj_id})
    
    return render_template('create_matches.html', 
                         key=key, 
                         event=event, 
                         players=players_json,  # 使用转换后的列表
                         event_id=event_id)

@app.route('/<key>/management/matches/all/<string:event_id>/')
@login_required
def management_view_game_matches(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_matches_all', key=key))
    
    matches = list(matches_collection.find({'event_id': event_obj_id, 'round': {'$gt': 0}}).sort('round', 1))
    
    match_list = []
    for match in matches:
        player1 = players_collection.find_one({'_id': match.get('player1_id')}) if match.get('player1_id') else None
        player2 = players_collection.find_one({'_id': match.get('player2_id')}) if match.get('player2_id') else None
        winner = players_collection.find_one({'_id': match.get('winner_id')}) if match.get('winner_id') else None
        
        match_list.append({
            'round_number': match['round'],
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
    
    return render_template('management_view_game_matches.html', key=key, matches=match_list, event_id=event_id)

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
        first_name = request.form['first_place']
        second_name = request.form['second_place']
        third_name = request.form['third_place']
        
        first = players_collection.find_one({'name': first_name})
        second = players_collection.find_one({'name': second_name})
        third = players_collection.find_one({'name': third_name})
        
        if first and second and third:
            # 检查是否已有前三名记录，如果有则先扣除旧积分
            old_1st_id = event.get('manual_1st_player_id')
            old_2nd_id = event.get('manual_2nd_player_id')
            old_3rd_id = event.get('manual_3rd_player_id')
            
            # 如果有旧记录，先扣除这些学院的积分
            if old_1st_id or old_2nd_id or old_3rd_id:
                category = event.get('category', 'Individual')
                
                # 获取旧的选手信息并扣除积分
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
                
                # 扣除旧的积分
                for old_player, position in old_players:
                    house_id = old_player['house_id1']
                    old_points = calculate_points(category, position, house_id)
                    
                    houses_collection.update_one(
                        {'_id': house_id},
                        {'$inc': {'points': -old_points}}
                    )
            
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
            
            # 计算并添加新积分
            category = event.get('category', 'Individual')
            
            for player, position in [(first, '1st'), (second, '2nd'), (third, '3rd')]:
                house_id = player['house_id1']
                points = calculate_points(category, position, house_id)
                
                houses_collection.update_one(
                    {'_id': house_id},
                    {'$inc': {'points': points}}
                )
            
            flash('Winners and house points updated successfully! (Previous points overwritten)', 'success')
        else:
            flash('One or more players not found!', 'error')
        
        return redirect(url_for('management_matches_all', key=key))
    
    return render_template('management_commit_winner.html', key=key, event=event)

@app.route('/<key>/management/house_rankings/', methods=['GET', 'POST'])
@login_required
def house_rankings(key):
    if request.method == 'POST':
        house_id = request.form['house_id']
        points = int(request.form['points'])
        
        houses_collection.update_one(
            {'_id': house_id},
            {'$set': {'points': points}}
        )
        flash('House points updated!', 'success')
        return redirect(url_for('house_rankings', key=key))
    
    houses = list(houses_collection.find().sort('points', -1))
    return render_template('management_house_rankings.html', key=key, houses=houses)

@app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    global RELEASE_TIME
    
    if request.method == 'POST':
        new_time = request.form['release_time']
        try:
            RELEASE_TIME = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
            # 可以选择保存到环境变量或数据库
            flash(f'Release time updated to {new_time}', 'success')
        except ValueError:
            flash('Invalid time format. Use YYYY-MM-DD HH:MM:SS', 'error')
        
        return redirect(url_for('management_release_time', key=key))
    
    current_time = RELEASE_TIME.strftime('%Y-%m-%d %H:%M:%S')
    return render_template('management_release_time.html', 
                         key=key, 
                         current_time=current_time)

# ============= 错误处理 =============
@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

if __name__ == '__main__':
    app.run(debug=True)