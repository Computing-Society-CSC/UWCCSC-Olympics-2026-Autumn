# helpers.py - shared helpers and decorators
from functools import wraps
from datetime import datetime
from flask import redirect, url_for
import core

# ============= 辅助函数 =============
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        key = kwargs.get('key')
        if key != core.app.secret_key:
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
    return datetime.now() >= core.RELEASE_TIME
