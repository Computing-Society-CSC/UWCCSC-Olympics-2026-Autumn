# core.py - app setup, db connection, scheduler, and bootstrapping
from flask import Flask
from pymongo import MongoClient
from datetime import datetime
import os
from dotenv import load_dotenv
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import atexit

# 加载环境变量
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'your-secret-key')

# MongoDB 连接
MONGODB_URI = os.getenv(
    'MONGODB_URI',
    'mongodb+srv://Olympics:your-secret-key@cluster0.oxulaan.mongodb.net/olympics2026?retryWrites=true&w=majority'
)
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
        'darts_qualifying', 'darts_finals', 'eating_rounds',
        'archery_darts_qualifying', 'archery_darts_finals',
        'general_matches'
    ]
    for col in collections:
        if col not in db.list_collection_names():
            db.create_collection(col)
    print("✅ All collections initialized")

with app.app_context():
    init_default_data()
    init_collections()
