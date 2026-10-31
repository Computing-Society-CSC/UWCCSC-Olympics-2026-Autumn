# core.py - app setup, MySQL connection, scheduler, and bootstrapping
from datetime import datetime
import atexit
import os
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from flask import Flask
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import and_
from sqlalchemy.exc import SQLAlchemyError
from pathlib import Path

# 所有可变配置（密钥、MySQL 账号密码、端口、赛事时间）统一来自 .env，见 config.py
from .config import (  # noqa: F401
    DATABASE_URL,
    DEBUG,
    EVENT_DATES,
    RELEASE_TIME,
    SECRET_KEY,
    THIRD_DAY_RELEASE_TIME,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
app = Flask(
    __name__,
    template_folder=str(PROJECT_ROOT / 'frontend'),
    static_folder=str(PROJECT_ROOT / 'assets'),
    static_url_path='/assets',
)
app.secret_key = SECRET_KEY

app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_pre_ping': True,
    'pool_recycle': 280,
}

db = SQLAlchemy(app)
migrate = Migrate(app, db)


class House(db.Model):
    __tablename__ = 'houses'

    id = db.Column(db.String(8), primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    color = db.Column(db.String(16), nullable=False, default='#133a55')
    points = db.Column(db.Float, nullable=False, default=0)
    participation_points = db.Column(db.Float, nullable=False, default=0)
    color_name = db.Column(db.String(40), nullable=False, default='House')


class Player(db.Model):
    __tablename__ = 'players'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    name = db.Column(db.String(120), nullable=False, index=True)
    medals = db.Column(db.Integer, nullable=False, default=0)
    house_id1 = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=False, index=True)
    house_id2 = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    house1 = db.relationship('House', foreign_keys=[house_id1])
    house2 = db.relationship('House', foreign_keys=[house_id2])


class Event(db.Model):
    __tablename__ = 'events'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False, index=True)
    end_time = db.Column(db.DateTime, nullable=False, index=True)
    status = db.Column(db.Integer, nullable=False, default=0, index=True)
    category = db.Column(db.String(40), nullable=False, default='Individual')
    location = db.Column(db.String(120), nullable=False, default='TBD')
    event_type = db.Column(db.String(40), nullable=False, default='general', index=True)
    mixed_type = db.Column(db.String(40), nullable=True)
    archery_darts_type = db.Column(db.String(40), nullable=True)
    general_type = db.Column(db.String(40), nullable=True)
    track_field_type = db.Column(db.String(40), nullable=True)
    qualification = db.Column(db.String(120), nullable=True)
    manual_1st_player_id = db.Column(db.String(36), db.ForeignKey('players.id'), nullable=True)
    manual_2nd_player_id = db.Column(db.String(36), db.ForeignKey('players.id'), nullable=True)
    manual_3rd_player_id = db.Column(db.String(36), db.ForeignKey('players.id'), nullable=True)
    extra = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Setting(db.Model):
    __tablename__ = 'settings'

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=True)


class TimedLaneResultMixin:
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    heat_number = db.Column(db.Integer, nullable=True)
    lane_number = db.Column(db.Integer, nullable=False)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    minutes = db.Column(db.Integer, nullable=True)
    seconds = db.Column(db.Float, nullable=True)
    time_total = db.Column(db.Float, nullable=True)
    rank = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='pending')
    extra = db.Column(db.JSON, nullable=True)


class TrackFieldHeat(db.Model, TimedLaneResultMixin):
    __tablename__ = 'track_field_heats'

    id = db.Column(db.Integer, primary_key=True)


class TrackFieldFinal(db.Model, TimedLaneResultMixin):
    __tablename__ = 'track_field_finals'

    id = db.Column(db.Integer, primary_key=True)


class SwimmingHeat(db.Model, TimedLaneResultMixin):
    __tablename__ = 'swimming_heats'

    id = db.Column(db.Integer, primary_key=True)


class SwimmingFinal(db.Model, TimedLaneResultMixin):
    __tablename__ = 'swimming_finals'

    id = db.Column(db.Integer, primary_key=True)


class KayakingResult(db.Model, TimedLaneResultMixin):
    __tablename__ = 'kayaking_results'

    id = db.Column(db.Integer, primary_key=True)


class TrackFieldLongJump(db.Model):
    __tablename__ = 'track_field_long_jump'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    attempt1 = db.Column(db.Float, nullable=True)
    attempt2 = db.Column(db.Float, nullable=True)
    attempt3 = db.Column(db.Float, nullable=True)
    best = db.Column(db.Float, nullable=True)
    rank = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='pending')
    extra = db.Column(db.JSON, nullable=True)


class MatchMixin:
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    match_number = db.Column(db.Integer, nullable=False)
    round = db.Column(db.String(20), nullable=True)
    house1_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    house2_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    house1_name = db.Column(db.String(80), nullable=True)
    house2_name = db.Column(db.String(80), nullable=True)
    score1 = db.Column(db.Integer, nullable=True)
    score2 = db.Column(db.Integer, nullable=True)
    left1 = db.Column(db.Integer, nullable=True)
    left2 = db.Column(db.Integer, nullable=True)
    winner_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    set_scores = db.Column(db.JSON, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='pending')
    extra = db.Column(db.JSON, nullable=True)


class GeneralMatch(db.Model, MatchMixin):
    __tablename__ = 'general_matches'

    id = db.Column(db.Integer, primary_key=True)


class FootballRound1Match(db.Model, MatchMixin):
    __tablename__ = 'football_round1_matches'

    id = db.Column(db.Integer, primary_key=True)
    team1_houses = db.Column(db.JSON, nullable=True)
    team2_houses = db.Column(db.JSON, nullable=True)


class FootballRound2Match(db.Model, MatchMixin):
    __tablename__ = 'football_round2_matches'

    id = db.Column(db.Integer, primary_key=True)


class FootballRound3Match(db.Model, MatchMixin):
    __tablename__ = 'football_round3_matches'

    id = db.Column(db.Integer, primary_key=True)


class EatingRound(db.Model):
    __tablename__ = 'eating_rounds'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    result_type = db.Column(db.String(40), nullable=True, index=True)
    round = db.Column(db.Integer, nullable=True)
    rank = db.Column(db.Integer, nullable=False)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=False, index=True)
    points = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='completed')
    extra = db.Column(db.JSON, nullable=True)


class ArcheryDartsQualifying(db.Model):
    __tablename__ = 'archery_darts_qualifying'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=False, index=True)
    score = db.Column(db.Float, nullable=True)
    rank = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='pending')
    extra = db.Column(db.JSON, nullable=True)


class ArcheryDartsFinal(db.Model, MatchMixin):
    __tablename__ = 'archery_darts_finals'

    id = db.Column(db.Integer, primary_key=True)


class MixedTeam(db.Model):
    __tablename__ = 'mixed_teams'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=True, index=True)
    name = db.Column(db.String(120), nullable=True)
    payload = db.Column(db.JSON, nullable=True)


class MixedFinal(db.Model):
    __tablename__ = 'mixed_finals'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=True, index=True)
    payload = db.Column(db.JSON, nullable=True)


@app.context_processor
def inject_house_order():
    try:
        house_ids = [row[0] for row in db.session.query(House.id).order_by(House.id).all()]
    except SQLAlchemyError:
        app.logger.exception("Unable to load house order for template rendering")
        house_ids = []
    return {'house_order': house_ids}


# EVENT_DATES（赛程日期）、RELEASE_TIME（Final-day 解锁时间）已由 config.py
# 从 .env 读取，并在文件顶部导入，因此这里不再硬编码。


def update_match_status():
    with app.app_context():
        now = datetime.now()

        Event.query.filter(
            and_(Event.start_time <= now, Event.end_time >= now, Event.status == 0)
        ).update({'status': 1}, synchronize_session=False)

        Event.query.filter(
            and_(Event.end_time < now, Event.status != 2)
        ).update({'status': 2}, synchronize_session=False)

        db.session.commit()
        print(f"[{now}] Match status updated automatically")


scheduler = BackgroundScheduler()

# RELOADER 守卫：DEBUG=True 且启用 Werkzeug 重载器时，本模块会被导入两次——先被
# 执行 app.run() 的重载父进程导入，再被重载子进程导入；两者各启动一个调度器将导致
# 任务重复执行。Werkzeug 仅在重载子进程中设置 WERKZEUG_RUN_MAIN='true'，故据此在
# 非重载子进程时跳过启动：即“非 DEBUG 时始终启动；DEBUG=True 时仅在重载子进程启动”。
# 注意：DEBUG=True 但未启用重载器（如 flask run --no-reload）时本进程也不会启动调度器，
# 生产环境应保持 DEBUG=false；多进程/无重载器场景的调度单例保护见后续方案。
# 跳过时打印日志，便于排查调度任务未生效的问题。
_is_reloader_parent = DEBUG and os.environ.get('WERKZEUG_RUN_MAIN') != 'true'
_scheduler_started = not _is_reloader_parent

if _scheduler_started:
    scheduler.start()
    scheduler.add_job(
        func=update_match_status,
        trigger=IntervalTrigger(minutes=1),
        id='update_match_status',
        name='Update match status every minute',
        replace_existing=True
    )
    # 仅在调度器确实启动后注册清理，避免对未启动的调度器调用 shutdown() 抛错
    atexit.register(lambda: scheduler.shutdown())
else:
    print("[core] DEBUG=true 且当前非重载子进程，跳过调度器启动（避免任务重复执行）")


def init_default_data():
    default_houses = [
        {"id": "A3", "name": "Bari", "color": "#FFD733", "points": 0, "participation_points": 0, "color_name": "Gold"},
        {"id": "A4", "name": "Ikhaya", "color": "#FFFFFF", "points": 0, "participation_points": 0, "color_name": "White"},
        {"id": "A5", "name": "Ruka", "color": "#14B4B7", "points": 0, "participation_points": 0, "color_name": "Teal"},
        {"id": "A6", "name": "Meraki", "color": "#0B7FCF", "points": 0, "participation_points": 0, "color_name": "Blue"},
        {"id": "B3", "name": "Baile", "color": "#0F5D10", "points": 0, "participation_points": 0, "color_name": "Green"},
        {"id": "B4", "name": "Hogan", "color": "#7D0D0D", "points": 0, "participation_points": 0, "color_name": "Maroon"},
        {"id": "B5", "name": "Heimat", "color": "#4F0606", "points": 0, "participation_points": 0, "color_name": "Burgundy"},
        {"id": "C3", "name": "Bandele", "color": "#620071", "points": 0, "participation_points": 0, "color_name": "Purple"},
        {"id": "C4", "name": "Bayt", "color": "#0B8FAD", "points": 0, "participation_points": 0, "color_name": "Cyan"},
        {"id": "C5", "name": "Efie", "color": "#E78715", "points": 0, "participation_points": 0, "color_name": "Orange"},
        {"id": "C6", "name": "Ohana", "color": "#EF5DC7", "points": 0, "participation_points": 0, "color_name": "Pink"},
        {"id": "P3", "name": "Domus", "color": "#D4AF37", "points": 0, "participation_points": 0, "color_name": "Gold"},
    ]

    for data in default_houses:
        if not db.session.get(House, data['id']):
            if data['id'] == 'P3' and db.session.get(House, 'F0'):
                app.logger.warning(
                    "Skipping Domus P3 seed while legacy F0 exists; run the documented house migration."
                )
                continue
            db.session.add(House(**data))

    db.session.flush()

    for house in House.query.order_by(House.id).all():
        if not Player.query.filter_by(house_id1=house.id).first():
            db.session.add(Player(
                name=f"{house.id} {house.name}",
                medals=0,
                house_id1=house.id,
                house_id2=None,
                created_at=datetime.utcnow()
            ))

    db.session.commit()


def init_collections():
    """Create any missing MySQL tables and seed default data."""
    db.create_all()
    print("All MySQL tables initialized")


with app.app_context():
    init_collections()
    init_default_data()
