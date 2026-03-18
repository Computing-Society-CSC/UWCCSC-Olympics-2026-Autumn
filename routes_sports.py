# routes_sports.py - sport-specific routes (food eating only)
from flask import render_template, request, redirect, url_for, flash
from bson import ObjectId
import core
from helpers import login_required

# ============= Eating Contest Routes =============
@core.app.route('/<key>/management/eating/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_eating_round1(key, event_id):
    return management_eating_round(key, event_id, 1)


@core.app.route('/<key>/management/eating/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_eating_round2(key, event_id):
    return management_eating_round(key, event_id, 2)


@core.app.route('/<key>/management/eating/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_eating_round3(key, event_id):
    return management_eating_round(key, event_id, 3)


def management_eating_round(key, event_id, round_num):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = list(core.houses_collection.find().sort('name', 1))

    if request.method == 'POST':
        selections = {}
        for rank in range(1, 13):
            house_id = request.form.get(f'rank_{rank}', '').strip()
            if house_id == '':
                flash('All 12 houses must be ranked for this round.', 'error')
                return redirect(request.url)
            selections[rank] = house_id

        if len(set(selections.values())) != 12:
            flash('Each house must appear exactly once per round.', 'error')
            return redirect(request.url)

        core.db['eating_rounds'].delete_many({
            'event_id': event_obj_id,
            'round': round_num
        })

        for rank, house_id in selections.items():
            points = 13 - rank
            core.db['eating_rounds'].update_one(
                {
                    'event_id': event_obj_id,
                    'round': round_num,
                    'house_id': house_id
                },
                {'$set': {
                    'rank': rank,
                    'points': points,
                    'status': 'completed'
                }},
                upsert=True
            )

        flash(f'Round {round_num} results recorded!', 'success')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    existing_results = list(core.db['eating_rounds'].find({
        'event_id': event_obj_id,
        'round': round_num
    }))

    results_dict = {r['house_id']: r['rank'] for r in existing_results}

    return render_template('management_eating_round.html',
                         key=key,
                         event=event,
                         round_num=round_num,
                         houses=houses,
                         results=results_dict)


@core.app.route('/<key>/management/eating/<string:event_id>/rankings/')
@login_required
def management_eating_rankings(key, event_id):
    try:
        event_obj_id = ObjectId(event_id)
    except:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    all_results = list(core.db['eating_rounds'].find({'event_id': event_obj_id}))

    house_points = {}
    for result in all_results:
        house_id = result['house_id']
        if house_id not in house_points:
            house_points[house_id] = 0
        house_points[house_id] += result.get('points', 0)

    rankings = []
    for house_id, points in house_points.items():
        house = core.houses_collection.find_one({'_id': house_id})
        if house:
            rankings.append({
                'house_name': house['name'],
                'house_color': house['color'],
                'total_points': points
            })

    rankings.sort(key=lambda x: x['total_points'], reverse=True)

    return render_template('management_eating_rankings.html',
                         key=key,
                         event=event,
                         rankings=rankings)
