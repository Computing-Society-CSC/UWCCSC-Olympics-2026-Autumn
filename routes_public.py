# routes_public.py - public routes, api, and error handlers
from flask import render_template, request, redirect, url_for, jsonify, flash
from bson import ObjectId
from datetime import datetime
import core
from helpers import calculate_total_points, is_third_day_released

# ============= 公开路由 =============
@core.app.route('/')
@core.app.route('/home')
def home():
    houses = list(core.houses_collection.find().sort('points', -1))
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
    is_third_day = today == core.EVENT_DATES['day3']
    third_day_released = is_third_day_released()

    if is_third_day and not third_day_released:
        today_events = list(core.events_collection.find({
            'start_time': {'$regex': f'^{today}'},
            'status': {'$ne': 2}
        }).sort('start_time', 1))
        flash_message = "🏆 Third day results will be revealed at the closing ceremony tonight!"
    else:
        today_events = list(core.events_collection.find({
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


@core.app.route('/about/')
def about():
    return render_template('about.html', route='about')


@core.app.route('/show-key')
def show_key():
    return f"Current secret key is: {core.app.secret_key}"


@core.app.route('/timetable/')
def timetable():
    """显示奥运会完整赛程时间表（基于Excel数据的静态页面）"""
    return render_template('timetable.html', route='timetable')


@core.app.route('/houses_status/')
def houses_status():
    houses = list(core.houses_collection.find().sort('points', -1))
    today = datetime.now().strftime('%Y-%m-%d')
    is_third_day = today == core.EVENT_DATES['day3']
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


@core.app.route('/<int:event_id>/')
def event_view(event_id):
    event = core.events_collection.find_one({'_id': event_id})
    if not event:
        return render_template('404.html'), 404

    top_3 = []
    for pos in ['1st', '2nd', '3rd']:
        player_id = event.get(f'manual_{pos}_player_id')
        if player_id:
            player = core.players_collection.find_one({'_id': player_id})
            top_3.append(player)
        else:
            top_3.append(None)

    matches = list(core.matches_collection.find({'event_id': event_id}).sort('round', 1))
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
@core.app.route('/autocomplete/players', methods=['GET'])
def autocomplete_players():
    query = request.args.get('q', '')
    players = list(core.players_collection.find(
        {'name': {'$regex': query, '$options': 'i'}}
    ).limit(5))
    return jsonify([p['name'] for p in players])


# ============= 调试路由 =============
@core.app.route('/debug/check-event/<string:event_id>')
def debug_check_event(event_id):
    try:
        event = core.events_collection.find_one({'_id': ObjectId(event_id)})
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
@core.app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404


@core.app.context_processor
def utility_processor():
    return dict(now=datetime.now)
