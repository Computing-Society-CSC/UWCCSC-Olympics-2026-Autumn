# helpers.py - shared helpers and decorators
from functools import wraps
from datetime import datetime, timedelta
import re
from flask import redirect, url_for, g
from . import core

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


def calculate_points(category, position, house_id, event_name=None):
    """Calculate points, including the girls' house bonus."""
    points_table = {
        'Individual': {'1st': 25, '2nd': 20, '3rd': 15},
        'Team': {'1st': 50, '2nd': 45, '3rd': 40},
        'House': {'1st': 75, '2nd': 65, '3rd': 55}
    }
    base_points = points_table.get(category, points_table['Individual'])[position]
    multiplier = 1.0
    if house_id in ['B3', 'C5']:
        if category in ['Team', 'House']:
            multiplier = 1.5
        elif category == 'Individual' and event_name and re.search(r'\bmale\b', event_name.lower()):
            multiplier = 1.5
    return base_points * multiplier


def calculate_event_points(event, position, house_id):
    """Calculate points with event-specific exceptions."""
    if not event:
        return calculate_points('Individual', position, house_id)

    category = event.get('category', 'Individual')
    event_name = event.get('name')
    points = calculate_points(category, position, house_id, event_name)

    is_baile_tug_exception = (
        house_id == 'B3'
        and position == '2nd'
        and category == 'House'
        and event.get('event_type') == 'general'
        and event.get('general_type') == 'tug_of_war'
        and str(event.get('start_time', '')).startswith(
            get_event_start_date().strftime('%Y-%m-%d')
        )
    )
    if is_baile_tug_exception:
        return points / 1.5

    return points


def calculate_total_points(house):
    return house.get('points', 0) + house.get('participation_points', 0)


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


def get_event_start_date():
    """Return the effective Day-1 date: the management setting, else the .env default."""
    configured = get_configured_start_date()
    if configured is not None:
        return configured
    return datetime.strptime(core.EVENT_DATES['day1'], '%Y-%m-%d').date()


def get_event_dates():
    """Return the six schedule dates.

    When management picked a Day 1 date, day2..day6 are derived from it (Day N = Day 1 + N-1).
    Otherwise the .env schedule (EVENT_DAY1..EVENT_DAY6) is used unchanged.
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


def is_final_day_released():
    return datetime.now() >= get_release_time()
