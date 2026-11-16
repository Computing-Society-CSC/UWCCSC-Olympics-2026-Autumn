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
from sqlalchemy import and_, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from pathlib import Path
from .time_utils import china_now

# Load all variable settings (keys, MySQL credentials, ports, and event times) from .env; see config.py.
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

# All-girls houses. Used by the mixed-vs-all-girls rule banners (management and
# public pages) and by the placement multiplier in helpers.calculate_points().
# Keep this list as the single source of truth instead of repeating B3/C5.
ALL_GIRLS_HOUSE_IDS = ('B3', 'C5')


class House(db.Model):
    __tablename__ = 'houses'

    id = db.Column(db.String(8), primary_key=True)
    name = db.Column(db.String(80), nullable=False, unique=True)
    color = db.Column(db.String(16), nullable=False, default='#133a55')
    participation_points = db.Column(db.Float, nullable=False, default=0)
    color_name = db.Column(db.String(40), nullable=False, default='House')


class Player(db.Model):
    __tablename__ = 'players'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    name = db.Column(db.String(120), nullable=False, index=True)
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
    gender = db.Column(db.String(10), nullable=True, default='Mixed')
    location = db.Column(db.String(120), nullable=False, default='TBD')
    event_type = db.Column(db.String(40), nullable=False, default='general', index=True)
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
    penalty = db.Column(db.Float, nullable=False, default=0)
    # 2026-11-16: a lane belongs to a draw slot when the event is split by
    # gender (10 male / 14 female). NULL keeps legacy 12-house rows readable.
    entrant_id = db.Column(
        db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True
    )


class TrackFieldFinal(db.Model, TimedLaneResultMixin):
    __tablename__ = 'track_field_finals'

    id = db.Column(db.Integer, primary_key=True)
    penalty = db.Column(db.Float, nullable=False, default=0)
    entrant_id = db.Column(
        db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True
    )


class SwimmingHeat(db.Model, TimedLaneResultMixin):
    __tablename__ = 'swimming_heats'

    id = db.Column(db.Integer, primary_key=True)
    entrant_id = db.Column(
        db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True
    )


class SwimmingFinal(db.Model, TimedLaneResultMixin):
    __tablename__ = 'swimming_finals'

    id = db.Column(db.Integer, primary_key=True)
    entrant_id = db.Column(
        db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True
    )


class KayakingResult(db.Model, TimedLaneResultMixin):
    __tablename__ = 'kayaking_results'

    id = db.Column(db.Integer, primary_key=True)
    # 2026-11-11: kayaking is an individual timed event (10 male / 14 female),
    # so a lane belongs to a draw slot instead of a whole house. NULL keeps the
    # legacy 12-house rows readable.
    entrant_id = db.Column(
        db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True
    )


class TrackFieldLongJump(db.Model):
    __tablename__ = 'track_field_long_jump'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    entrant_id = db.Column(
        db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True
    )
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


class EventEntrant(db.Model):
    """One slot in an individual draw.

    The 2026 individual events (badminton / tennis / table tennis / arm
    wrestling) are split by gender and use 10-player (male) and 14-player
    (female) draws instead of the 12-house bracket. A draw slot is therefore an
    *entrant*, not a house: an all-girls house can enter two players, so the
    same ``house_id`` may appear on more than one slot.

    ``slot_no`` is the position in the published bracket and decides the
    Round 1 pairing order.
    """
    __tablename__ = 'event_entrants'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    slot_no = db.Column(db.Integer, nullable=False)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=False, index=True)
    player_name = db.Column(db.String(120), nullable=True)
    seed = db.Column(db.Integer, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='active')
    extra = db.Column(db.JSON, nullable=True)

    __table_args__ = (
        db.UniqueConstraint('event_id', 'slot_no', name='uq_event_entrants_event_slot'),
    )


class EventPlacement(db.Model):
    """A 1st/2nd/3rd placement for one entrant.

    ``events.extra['final_ranking']`` maps ``house_id -> position`` and cannot
    express the same house taking two podium places. Placements are stored as
    rows so every entrant keeps its own position (confirmed 2026-11-08: two
    players from the same house are ranked and scored separately).
    """
    __tablename__ = 'event_placements'

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey('events.id'), nullable=False, index=True)
    position = db.Column(db.String(8), nullable=False)
    entrant_id = db.Column(db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True)
    house_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=False, index=True)
    label = db.Column(db.String(120), nullable=True)


class GeneralMatch(db.Model, MatchMixin):
    __tablename__ = 'general_matches'

    id = db.Column(db.Integer, primary_key=True)
    # Optional draw slots. They are NULL for the legacy 12-house bracket and for
    # every other event type, so ``house1_id``/``house2_id`` stay authoritative
    # for scoring and public pages.
    entrant1_id = db.Column(db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True)
    entrant2_id = db.Column(db.Integer, db.ForeignKey('event_entrants.id'), nullable=True, index=True)


class ChessMatch(db.Model, MatchMixin):
    """House-vs-House team fixture. score1/score2 store board points (0-3, 0.5 steps)."""
    __tablename__ = 'chess_matches'

    id = db.Column(db.Integer, primary_key=True)
    # Override the integer mixin columns: a drawn board is worth 0.5.
    score1 = db.Column(db.Float, nullable=True)
    score2 = db.Column(db.Float, nullable=True)


class ChessBoard(db.Model):
    """One board (1-3) inside a ChessMatch. result is '1-0', '0-1' or '0.5-0.5'."""
    __tablename__ = 'chess_boards'

    id = db.Column(db.Integer, primary_key=True)
    match_id = db.Column(db.Integer, db.ForeignKey('chess_matches.id'), nullable=False, index=True)
    board_number = db.Column(db.Integer, nullable=False)
    player1_name = db.Column(db.String(120), nullable=True)
    player2_name = db.Column(db.String(120), nullable=True)
    house1_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    house2_id = db.Column(db.String(8), db.ForeignKey('houses.id'), nullable=True, index=True)
    result = db.Column(db.String(8), nullable=True)
    points1 = db.Column(db.Float, nullable=True)
    points2 = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(20), nullable=False, default='pending')
    extra = db.Column(db.JSON, nullable=True)


class FootballRound1Match(db.Model, MatchMixin):
    __tablename__ = 'football_round1_matches'

    id = db.Column(db.Integer, primary_key=True)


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



@app.context_processor
def inject_house_order():
    try:
        house_ids = [row[0] for row in db.session.query(House.id).order_by(House.id).all()]
    except SQLAlchemyError:
        app.logger.exception("Unable to load house order for template rendering")
        house_ids = []
    return {
        'house_order': house_ids,
        'all_girls_house_ids': ALL_GIRLS_HOUSE_IDS,
    }


# config.py reads EVENT_DATES and the final-day RELEASE_TIME from .env;
# they are imported above, so do not hard-code them here.


def update_match_status():
    with app.app_context():
        now = china_now()

        Event.query.filter(
            and_(Event.start_time <= now, Event.end_time >= now, Event.status == 0)
        ).update({'status': 1}, synchronize_session=False)

        Event.query.filter(
            and_(Event.end_time < now, Event.status != 2)
        ).update({'status': 2}, synchronize_session=False)

        db.session.commit()
        print(f"[{now}] Match status updated automatically")


scheduler = BackgroundScheduler()

# RELOADER GUARD: With DEBUG=True and the Werkzeug reloader enabled, this module is imported
# by both the reloader parent running app.run() and its child. Starting a scheduler in each
# process would duplicate jobs. Werkzeug sets WERKZEUG_RUN_MAIN='true' only in the child, so
# always start outside debug mode and start only in the reloader child during debug mode.
# With DEBUG=True and no reloader (for example, flask run --no-reload), the scheduler will not
# start. Keep DEBUG=false in production; a later solution must guard multi-process deployments.
# Log skipped startup to make inactive scheduled jobs easier to diagnose.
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
    # Register cleanup only after startup to avoid calling shutdown() on an inactive scheduler.
    atexit.register(lambda: scheduler.shutdown())
else:
    print("[core] DEBUG=true outside the reloader child; skipping scheduler startup to avoid duplicate jobs")


def init_default_data():
    default_houses = [
        {"id": "A3", "name": "Bari", "color": "#FFD733", "participation_points": 0, "color_name": "Gold"},
        {"id": "A4", "name": "Ikhaya", "color": "#FFFFFF", "participation_points": 0, "color_name": "White"},
        {"id": "A5", "name": "Ruka", "color": "#14B4B7", "participation_points": 0, "color_name": "Teal"},
        {"id": "A6", "name": "Meraki", "color": "#0B7FCF", "participation_points": 0, "color_name": "Blue"},
        {"id": "B3", "name": "Baile", "color": "#0F5D10", "participation_points": 0, "color_name": "Green"},
        {"id": "B4", "name": "Hogan", "color": "#7D0D0D", "participation_points": 0, "color_name": "Maroon"},
        {"id": "B5", "name": "Heimat", "color": "#4F0606", "participation_points": 0, "color_name": "Burgundy"},
        {"id": "C3", "name": "Bandele", "color": "#620071", "participation_points": 0, "color_name": "Purple"},
        {"id": "C4", "name": "Bayt", "color": "#0B8FAD", "participation_points": 0, "color_name": "Cyan"},
        {"id": "C5", "name": "Efie", "color": "#E78715", "participation_points": 0, "color_name": "Orange"},
        {"id": "C6", "name": "Ohana", "color": "#EF5DC7", "participation_points": 0, "color_name": "Pink"},
        {"id": "P3", "name": "Domus", "color": "#D4AF37", "participation_points": 0, "color_name": "Gold"},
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
                house_id1=house.id,
                house_id2=None,
                created_at=datetime.utcnow()
            ))

    db.session.commit()


def _table_columns(inspector, table_name):
    """Return ``{column_name: column_info}`` for one table, or ``{}`` if absent."""
    try:
        return {column['name']: column for column in inspector.get_columns(table_name)}
    except SQLAlchemyError:
        return {}


def _is_float_column(column):
    return column is not None and 'FLOAT' in str(column.get('type', '')).upper()


def _ensure_schema_upgrades():
    """Apply the idempotent schema changes documented in database/schema_mysql.sql.

    A live database is often created from an older dump.  Relying on the operator
    to re-run the SQL file leaves the ORM querying columns/tables that do not
    exist, which turns the next score edit into a 500.  These guards upgrade the
    schema in place at startup, so ``python run.py`` self-heals after a deploy.
    The statements are safe to run repeatedly.
    """
    try:
        inspector = inspect(db.engine)
        tables = set(inspector.get_table_names())
        is_mysql = db.engine.dialect.name == 'mysql'
        statements = []

        # 2026-11-05: explicit Male / Female / Mixed value.
        if 'events' in tables and 'gender' not in _table_columns(inspector, 'events'):
            statements.append('ALTER TABLE `events` ADD COLUMN `gender` VARCHAR(10) NULL')

        # 2026-11-05: optional run-up-zone +5s penalty for relay events.
        for table_name in ('track_field_heats', 'track_field_finals'):
            if table_name in tables and 'penalty' not in _table_columns(inspector, table_name):
                statements.append(
                    f'ALTER TABLE `{table_name}` ADD COLUMN `penalty` FLOAT NOT NULL DEFAULT 0'
                )

        # 2026-11-05: chess board/match scores use half points (0.5 draws).
        if is_mysql and 'chess_matches' in tables:
            columns = _table_columns(inspector, 'chess_matches')
            if not (_is_float_column(columns.get('score1'))
                    and _is_float_column(columns.get('score2'))):
                statements.append(
                    'ALTER TABLE `chess_matches` '
                    'MODIFY `score1` FLOAT NULL, MODIFY `score2` FLOAT NULL'
                )
        if is_mysql and 'chess_boards' in tables:
            columns = _table_columns(inspector, 'chess_boards')
            if not (_is_float_column(columns.get('points1'))
                    and _is_float_column(columns.get('points2'))):
                statements.append(
                    'ALTER TABLE `chess_boards` '
                    'MODIFY `points1` FLOAT NULL, MODIFY `points2` FLOAT NULL'
                )

        # 2026-11-08: individual draw slots and entrant-level placements.
        # The tables themselves are created by db.create_all(); these two
        # columns are the part create_all() cannot add to an existing table.
        if 'general_matches' in tables:
            columns = _table_columns(inspector, 'general_matches')
            if 'entrant1_id' not in columns:
                statements.append(
                    'ALTER TABLE `general_matches` ADD COLUMN `entrant1_id` INT NULL'
                )
            if 'entrant2_id' not in columns:
                statements.append(
                    'ALTER TABLE `general_matches` ADD COLUMN `entrant2_id` INT NULL'
                )

        # 2026-11-11: kayaking became an individual timed event. A lane now
        # points at a draw slot, so add the nullable column and its index
        # without touching any existing 12-house result row.
        if 'kayaking_results' in tables:
            columns = _table_columns(inspector, 'kayaking_results')
            if 'entrant_id' not in columns:
                statements.append(
                    'ALTER TABLE `kayaking_results` '
                    'ADD COLUMN `entrant_id` INT NULL AFTER `house_id`'
                )
            existing_indexes = {
                index.get('name')
                for index in inspector.get_indexes('kayaking_results')
            }
            if 'ix_kayaking_results_entrant_id' not in existing_indexes:
                statements.append(
                    'ALTER TABLE `kayaking_results` '
                    'ADD INDEX `ix_kayaking_results_entrant_id` (`entrant_id`)'
                )

        # 2026-11-16: individual track & field and swimming are split by gender
        # and use draw slots (10 male / 14 female). Only a nullable column and
        # its index are added, so every legacy 12-house row keeps working.
        for table_name, index_name in (
            ('track_field_heats', 'ix_track_field_heats_entrant_id'),
            ('track_field_finals', 'ix_track_field_finals_entrant_id'),
            ('track_field_long_jump', 'ix_track_field_long_jump_entrant_id'),
            ('swimming_heats', 'ix_swimming_heats_entrant_id'),
            ('swimming_finals', 'ix_swimming_finals_entrant_id'),
        ):
            if table_name not in tables:
                continue
            columns = _table_columns(inspector, table_name)
            if 'entrant_id' not in columns:
                statements.append(
                    f'ALTER TABLE `{table_name}` ADD COLUMN `entrant_id` INT NULL'
                )
            existing_indexes = {
                index.get('name')
                for index in inspector.get_indexes(table_name)
            }
            if index_name not in existing_indexes:
                statements.append(
                    f'ALTER TABLE `{table_name}` ADD INDEX `{index_name}` (`entrant_id`)'
                )

        # Archery is scored as a Team event, including previously saved events.
        if 'events' in tables:
            statements.append(
                "UPDATE `events` SET `category` = 'Team' "
                "WHERE `event_type` = 'archery_darts' "
                "AND `archery_darts_type` = 'archery' AND `category` <> 'Team'"
            )

        applied = 0
        for statement in statements:
            try:
                with db.engine.begin() as connection:
                    connection.execute(text(statement))
            except SQLAlchemyError:
                app.logger.exception('Schema upgrade failed: %s', statement)
            else:
                applied += 1
                print(f"[schema] Applied: {statement}")
        if applied:
            print(f"[schema] Applied {applied} schema upgrade(s)")

        # create_all() normally creates these, but verify explicitly so a
        # partially initialized database cannot fall through to a request-time
        # "table doesn't exist" error such as the darts qualifying save.
        inspector = inspect(db.engine)
        tables = set(inspector.get_table_names())
        required_models = {
            'event_entrants': EventEntrant,
            'event_placements': EventPlacement,
        }
        for table_name, model in required_models.items():
            if table_name not in tables:
                model.__table__.create(bind=db.engine, checkfirst=True)
                print(f"[schema] Created missing table: {table_name}")
    except SQLAlchemyError:
        app.logger.exception(
            'Unable to apply schema upgrades; run database/schema_mysql.sql '
            'against the live database and restart the app'
        )


def init_collections():
    """Create any missing MySQL tables and bring an older schema up to date."""
    db.create_all()
    _ensure_schema_upgrades()
    print("All MySQL tables initialized")


with app.app_context():
    init_collections()
    init_default_data()
