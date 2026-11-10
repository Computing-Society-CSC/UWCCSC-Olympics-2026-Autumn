# helpers.py - shared helpers and decorators
from functools import wraps
from datetime import datetime, timedelta
import re
from flask import redirect, url_for, g
from . import core
<<<<<<< HEAD
=======
from .time_utils import china_now
>>>>>>> eb41954c126e2cdfa07841095da4de3e404382d5

_UNSET = object()

# ============= Helper functions =============
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        key = kwargs.get('key')
        if key != core.app.secret_key:
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function


def calculate_points(category, position, house_id, event_name=None, gender=None):
    """Calculate points, including the girls' house bonus.

    ``gender`` is the event's explicit Male/Female/Mixed value. Legacy events
    without it fall back to the old event-name check.
    """
    points_table = {
        'Individual': {'1st': 25, '2nd': 20, '3rd': 15},
        'Team': {'1st': 50, '2nd': 45, '3rd': 40},
        'House': {'1st': 75, '2nd': 65, '3rd': 55}
    }
    base_points = points_table.get(category, points_table['Individual'])[position]
    multiplier = 1.0
    if house_id in core.ALL_GIRLS_HOUSE_IDS:
        if category in ['Team', 'House']:
            multiplier = 1.5
        elif category == 'Individual':
            if gender:
                is_male_event = gender == 'Male'
            else:
                is_male_event = bool(event_name and re.search(r'\bmale\b', event_name.lower()))
            if is_male_event:
                multiplier = 1.5
    return base_points * multiplier


def event_placements(event):
    """Return the stored 1st/2nd/3rd rows for an event, entrant-level.

    Draw events (10/14-player brackets) can give one house two podium places, so
    placements are stored as rows in ``event_placements``. Legacy events have no
    rows here; callers keep using ``extra['final_ranking']`` / the manual podium
    columns for those.
    """
    if not event:
        return []
    event_id = event.get('_id') if isinstance(event, dict) else getattr(event, 'id', None)
    if not event_id:
        return []
    rows = (
        core.EventPlacement.query
        .filter_by(event_id=event_id)
        .order_by(core.EventPlacement.id)
        .all()
    )
    return [
        {
            'position': row.position,
            'house_id': row.house_id,
            'entrant_id': row.entrant_id,
            'label': row.label,
        }
        for row in rows
    ]


def event_placement_map(event):
    """Return ``{house_id: position}`` from placements, else the legacy map.

    A house with two podium places keeps its best position here, because a dict
    cannot hold both. Point calculation must use :func:`event_placements`.
    """
    positions = event_placements(event)
    if positions:
        rank_order = {'1st': 0, '2nd': 1, '3rd': 2}
        best = {}
        for row in positions:
            house_id = row.get('house_id')
            if not house_id:
                continue
            current = best.get(house_id)
            if current is None or rank_order.get(row['position'], 9) < rank_order.get(current, 9):
                best[house_id] = row['position']
        return best

    stored = event.get('final_ranking') if isinstance(event, dict) else None
    if isinstance(stored, dict):
        return {
            house_id: position
            for house_id, position in stored.items()
            if position in ('1st', '2nd', '3rd')
        }
    return {}


def calculate_event_points(event, position, house_id):
    """Calculate points with the event's explicit category and gender."""
    if not event:
        return calculate_points('Individual', position, house_id)

    category = event.get('category', 'Individual')
    event_name = event.get('name')
    gender = event.get('gender')
    return calculate_points(category, position, house_id, event_name, gender)


def get_configured_start_date():
    """Return the Day-1 date saved by management, or None when it was never set.

    The result is cached on flask.g: calculate_event_points() calls this once per award,
    so without caching a rankings page would issue one extra SELECT per award.
    """
    try:
        cached = getattr(g, '_configured_start_date', _UNSET)
    except RuntimeError:
        cached = _UNSET
    if cached is not _UNSET:
        return cached

    value = None
    setting = core.db.session.get(core.Setting, 'event_start_date')
    if setting and setting.value:
        try:
            value = datetime.strptime(setting.value.strip(), '%Y-%m-%d').date()
        except ValueError:
            value = None

    try:
        g._configured_start_date = value
    except RuntimeError:
        pass
    return value


def clear_event_schedule_cache():
    """Drop the cached Day-1 value so the next read hits the database again."""
    try:
        if getattr(g, '_configured_start_date', _UNSET) is not _UNSET:
            del g._configured_start_date
    except RuntimeError:
        pass


def get_event_dates():
    """Return the six schedule dates.

    When management picked a Day 1 date, day2..day6 are derived from it (Day N = Day 1 + N-1).
    Otherwise the built-in default schedule in config.py is used.
    """
    configured = get_configured_start_date()
    if configured is None:
        return dict(core.EVENT_DATES)
    return {
        f'day{i}': (configured + timedelta(days=i - 1)).strftime('%Y-%m-%d')
        for i in range(1, 7)
    }


def get_release_time():
    setting = core.db.session.get(core.Setting, 'release_time')
    if setting and setting.value:
        try:
            return datetime.strptime(setting.value, '%Y-%m-%d %H:%M:%S')
        except:
            pass
    return core.RELEASE_TIME


def get_event_start_time():
    """Return the stored opening time (HH:MM) for the countdown."""
    setting = core.db.session.get(core.Setting, 'event_start_time')
    value = (setting.value or '').strip() if setting else ''
    if value:
        try:
            datetime.strptime(value, '%H:%M')
            return value
        except ValueError:
            pass
    return '15:00'


def is_final_day_released():
<<<<<<< HEAD
    return datetime.now() >= get_release_time()
=======
    return china_now() >= get_release_time()
>>>>>>> eb41954c126e2cdfa07841095da4de3e404382d5
