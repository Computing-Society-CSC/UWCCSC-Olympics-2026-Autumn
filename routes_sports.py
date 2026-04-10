# routes_sports.py - sport-specific routes (food eating only)
from flask import render_template, request, redirect, url_for, flash
from bson import ObjectId
import core
from helpers import login_required, calculate_event_points


def _get_eating_final_results(event_obj_id):
    return list(core.db['eating_rounds'].find({
        'event_id': event_obj_id,
        'result_type': 'final_ranking'
    }).sort('rank', 1))


def _build_eating_rankings(event_obj_id):
    final_results = _get_eating_final_results(event_obj_id)
    rankings = []

    if final_results:
        for row in final_results:
            house = core.houses_collection.find_one({'_id': row.get('house_id')})
            if house:
                rankings.append({
                    'house_id': house['_id'],
                    'house_name': house['name'],
                    'house_color': house['color'],
                    'rank': row.get('rank')
                })
        rankings.sort(key=lambda x: x['rank'])
        return rankings

    all_results = list(core.db['eating_rounds'].find({
        'event_id': event_obj_id,
        'round': {'$in': [1, 2, 3]}
    }))
    house_points = {}
    for result in all_results:
        house_id = result.get('house_id')
        if not house_id:
            continue
        house_points[house_id] = house_points.get(house_id, 0) + result.get('points', 0)

    for house_id, points in house_points.items():
        house = core.houses_collection.find_one({'_id': house_id})
        if house:
            rankings.append({
                'house_id': house['_id'],
                'house_name': house['name'],
                'house_color': house['color'],
                'total_points': points
            })

    rankings.sort(key=lambda x: (-x['total_points'], x['house_id']))
    for index, row in enumerate(rankings, start=1):
        row['rank'] = index
    return rankings


def _apply_eating_rankings_to_house_points(event_obj_id):
    event = core.events_collection.find_one({'_id': event_obj_id})
    if not event:
        return False

    final_results = _get_eating_final_results(event_obj_id)
    if final_results:
        if len(final_results) < 3:
            return False

        top3_house_ids = [row.get('house_id') for row in final_results[:3]]
        house_to_player = {}
        for house_id in top3_house_ids:
            house_to_player[house_id] = core.players_collection.find_one({'house_id1': house_id})

        players = [house_to_player.get(house_id) for house_id in top3_house_ids]
        if not all(players):
            return False

        old_ids = [
            event.get('manual_1st_player_id'),
            event.get('manual_2nd_player_id'),
            event.get('manual_3rd_player_id')
        ]

        for old_id, pos in zip(old_ids, ['1st', '2nd', '3rd']):
            if not old_id:
                continue
            old = core.players_collection.find_one({'_id': old_id})
            if not old:
                continue
            points = calculate_event_points(event, pos, old['house_id1'])
            core.houses_collection.update_one(
                {'_id': old['house_id1']},
                {'$inc': {'points': -points}}
            )

        core.events_collection.update_one(
            {'_id': event_obj_id},
            {'$set': {
                'manual_1st_player_id': players[0]['_id'],
                'manual_2nd_player_id': players[1]['_id'],
                'manual_3rd_player_id': players[2]['_id'],
                'status': 2
            }}
        )

        for player, pos in zip(players, ['1st', '2nd', '3rd']):
            points = calculate_event_points(event, pos, player['house_id1'])
            core.houses_collection.update_one(
                {'_id': player['house_id1']},
                {'$inc': {'points': points}}
            )

        return True

    house_points = {}
    for result in core.db['eating_rounds'].find({
        'event_id': event_obj_id,
        'round': {'$in': [1, 2, 3]}
    }):
        house_id = result.get('house_id')
        if not house_id:
            continue
        house_points[house_id] = house_points.get(house_id, 0) + result.get('points', 0)

    if len(house_points) < 3:
        return False

    completed_rounds = core.db['eating_rounds'].aggregate([
        {'$match': {'event_id': event_obj_id}},
        {'$group': {'_id': '$round', 'count': {'$sum': 1}}}
    ])
    round_counts = {row['_id']: row['count'] for row in completed_rounds}
    if any(round_counts.get(round_num, 0) < 12 for round_num in [1, 2, 3]):
        return False

    rankings = sorted(house_points.items(), key=lambda item: (-item[1], item[0]))
    top3_house_ids = [house_id for house_id, _ in rankings[:3]]

    house_to_player = {}
    for house_id in top3_house_ids:
        house_to_player[house_id] = core.players_collection.find_one({'house_id1': house_id})

    players = [house_to_player.get(house_id) for house_id in top3_house_ids]
    if not all(players):
        return False

    old_ids = [
        event.get('manual_1st_player_id'),
        event.get('manual_2nd_player_id'),
        event.get('manual_3rd_player_id')
    ]
    for old_id, pos in zip(old_ids, ['1st', '2nd', '3rd']):
        if not old_id:
            continue
        old = core.players_collection.find_one({'_id': old_id})
        if not old:
            continue
        points = calculate_event_points(event, pos, old['house_id1'])
        core.houses_collection.update_one(
            {'_id': old['house_id1']},
            {'$inc': {'points': -points}}
        )

    core.events_collection.update_one(
        {'_id': event_obj_id},
        {'$set': {
            'manual_1st_player_id': players[0]['_id'],
            'manual_2nd_player_id': players[1]['_id'],
            'manual_3rd_player_id': players[2]['_id'],
            'status': 2
        }}
    )

    for player, pos in zip(players, ['1st', '2nd', '3rd']):
        points = calculate_event_points(event, pos, player['house_id1'])
        core.houses_collection.update_one(
            {'_id': player['house_id1']},
            {'$inc': {'points': points}}
        )

    return True

# ============= Eating Contest Routes =============
@core.app.route('/<key>/management/eating/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_eating_round1(key, event_id):
    flash('Food eating now uses direct final rankings. Please upload the final standings here.', 'info')
    return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))


@core.app.route('/<key>/management/eating/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_eating_round2(key, event_id):
    flash('Food eating now uses direct final rankings. Please upload the final standings here.', 'info')
    return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))


@core.app.route('/<key>/management/eating/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_eating_round3(key, event_id):
    flash('Food eating now uses direct final rankings. Please upload the final standings here.', 'info')
    return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))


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

        _apply_eating_rankings_to_house_points(event_obj_id)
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


@core.app.route('/<key>/management/eating/<string:event_id>/rankings/', methods=['GET', 'POST'])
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

    houses = list(core.houses_collection.find().sort('name', 1))

    if request.method == 'POST':
        selections = {}
        for rank in range(1, 13):
            house_id = request.form.get(f'rank_{rank}', '').strip()
            if house_id == '':
                flash('All 12 houses must be ranked in the final standings.', 'error')
                return redirect(request.url)
            selections[rank] = house_id

        if len(set(selections.values())) != 12:
            flash('Each house must appear exactly once in the final standings.', 'error')
            return redirect(request.url)

        core.db['eating_rounds'].delete_many({
            'event_id': event_obj_id,
            'result_type': 'final_ranking'
        })

        for rank, house_id in selections.items():
            core.db['eating_rounds'].insert_one({
                'event_id': event_obj_id,
                'result_type': 'final_ranking',
                'rank': rank,
                'house_id': house_id,
                'status': 'completed'
            })

        _apply_eating_rankings_to_house_points(event_obj_id)
        flash('Final food eating rankings saved!', 'success')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    rankings = _build_eating_rankings(event_obj_id)
    saved_results = {
        row['house_id']: row['rank']
        for row in _get_eating_final_results(event_obj_id)
    }
    _apply_eating_rankings_to_house_points(event_obj_id)

    return render_template('management_eating_rankings.html',
                         key=key,
                         event=event,
                         houses=houses,
                         rankings=rankings,
                         results=saved_results)
