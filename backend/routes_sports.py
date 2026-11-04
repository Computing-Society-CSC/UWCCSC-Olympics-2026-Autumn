# routes_sports.py - sport-specific routes (food eating only)
from flask import render_template, request, redirect, url_for, flash
from . import core
from .helpers import login_required, calculate_event_points

EATING_ROUNDS = (1, 2, 3)


def _model_to_dict(row):
    if row is None:
        return None
    data = {column.name: getattr(row, column.name) for column in row.__table__.columns}
    data['_id'] = data.get('id')
    extra = data.pop('extra', None)
    if isinstance(extra, dict):
        data.update(extra)
    return data


def _rows_to_dicts(rows):
    return [_model_to_dict(row) for row in rows]


def _parse_event_id(event_id):
    try:
        return int(event_id)
    except (TypeError, ValueError):
        return None


def _add_house_points(house_id, points):
    house = core.db.session.get(core.House, house_id)
    if house:
        house.points = (house.points or 0) + points


def _get_eating_final_results(event_obj_id):
    return _rows_to_dicts(
        core.EatingRound.query
        .filter_by(event_id=event_obj_id, result_type='final_ranking')
        .order_by(core.EatingRound.rank)
        .all()
    )


def _get_round_results(event_obj_id, round_num):
    return _rows_to_dicts(
        core.EatingRound.query
        .filter_by(event_id=event_obj_id, round=round_num)
        .order_by(core.EatingRound.rank)
        .all()
    )


def _round_points(rank):
    """The 12-to-1 scale used for each of the three challenge rounds."""
    return 13 - rank


def _all_rounds_complete(event_obj_id):
    return all(
        core.EatingRound.query.filter_by(event_id=event_obj_id, round=round_num).count() >= 12
        for round_num in EATING_ROUNDS
    )


def _build_eating_rankings(event_obj_id):
    """Return (rankings, is_manual_override) for the food eating event.

    The rulebook ranking is the sum of the three challenge rounds. A saved
    ``final_ranking`` list is treated as an optional manual override for ties
    and still displays the cumulative round points next to it.
    """
    all_results = _rows_to_dicts(
        core.EatingRound.query
        .filter(core.EatingRound.event_id == event_obj_id)
        .filter(core.EatingRound.round.in_(EATING_ROUNDS))
        .all()
    )

    totals = {}
    round_details = {}
    for result in all_results:
        house_id = result.get('house_id')
        if not house_id:
            continue
        points = result.get('points') or 0
        totals[house_id] = totals.get(house_id, 0) + points
        round_details.setdefault(house_id, {})[result.get('round')] = {
            'points': points,
            'rank': result.get('rank'),
            'status': result.get('status'),
        }

    final_results = _get_eating_final_results(event_obj_id)
    if final_results:
        rankings = []
        for row in final_results:
            house = _model_to_dict(core.db.session.get(core.House, row.get('house_id')))
            if not house:
                continue
            rankings.append({
                'house_id': house['_id'],
                'house_name': house['name'],
                'house_color': house['color'],
                'rank': row.get('rank'),
                'total_points': totals.get(house['_id'], 0),
                'rounds': round_details.get(house['_id'], {}),
                'manual': True,
            })
        rankings.sort(key=lambda x: x['rank'] or 999)
        return rankings, True

    rankings = []
    for house_id, points in totals.items():
        house = _model_to_dict(core.db.session.get(core.House, house_id))
        if not house:
            continue
        rankings.append({
            'house_id': house['_id'],
            'house_name': house['name'],
            'house_color': house['color'],
            'total_points': points,
            'rounds': round_details.get(house_id, {}),
            'manual': False,
        })
    rankings.sort(key=lambda x: (-x['total_points'], x['house_id']))
    for index, row in enumerate(rankings, start=1):
        row['rank'] = index
    return rankings, False


def _apply_eating_rankings_to_house_points(event_obj_id):
    """Award 1st/2nd/3rd house points from the override list or 3-round totals."""
    event = core.db.session.get(core.Event, event_obj_id)
    if not event:
        return False
    event_data = _model_to_dict(event)

    final_results = _get_eating_final_results(event_obj_id)
    if final_results:
        if len(final_results) < 3:
            return False
        top3_house_ids = [row.get('house_id') for row in final_results[:3]]
    else:
        if not _all_rounds_complete(event_obj_id):
            return False
        rankings, _ = _build_eating_rankings(event_obj_id)
        if len(rankings) < 3:
            return False
        top3_house_ids = [row['house_id'] for row in rankings[:3]]

    house_to_player = {}
    for house_id in top3_house_ids:
        house_to_player[house_id] = _model_to_dict(
            core.Player.query.filter_by(house_id1=house_id).first()
        )

    players = [house_to_player.get(house_id) for house_id in top3_house_ids]
    if not all(players):
        return False

    old_ids = [
        event.manual_1st_player_id,
        event.manual_2nd_player_id,
        event.manual_3rd_player_id
    ]

    for old_id, pos in zip(old_ids, ['1st', '2nd', '3rd']):
        if not old_id:
            continue
        old = _model_to_dict(core.db.session.get(core.Player, old_id))
        if not old:
            continue
        points = calculate_event_points(event_data, pos, old['house_id1'])
        _add_house_points(old['house_id1'], -points)

    event.manual_1st_player_id = players[0]['_id']
    event.manual_2nd_player_id = players[1]['_id']
    event.manual_3rd_player_id = players[2]['_id']
    event.status = 2

    for player, pos in zip(players, ['1st', '2nd', '3rd']):
        points = calculate_event_points(event_data, pos, player['house_id1'])
        _add_house_points(player['house_id1'], points)

    core.db.session.commit()
    return True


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
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _model_to_dict(core.db.session.get(core.Event, event_obj_id))
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _rows_to_dicts(core.House.query.order_by(core.House.name).all())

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

        # Rulebook: a disqualified house may continue but scores 0 for that round.
        dq_ranks = {rank for rank in selections if request.form.get(f'dq_{rank}')}

        core.EatingRound.query.filter_by(event_id=event_obj_id, round=round_num).delete()

        for rank, house_id in selections.items():
            is_dq = rank in dq_ranks
            core.db.session.add(core.EatingRound(
                event_id=event_obj_id,
                round=round_num,
                rank=rank,
                house_id=house_id,
                points=0 if is_dq else _round_points(rank),
                status='dq' if is_dq else 'completed'
            ))
        core.db.session.commit()

        _apply_eating_rankings_to_house_points(event_obj_id)
        flash(f'Round {round_num} results recorded!', 'success')
        if round_num < len(EATING_ROUNDS):
            return redirect(url_for('management_eating_round%d' % (round_num + 1),
                                    key=key, event_id=event_id))
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    existing_results = _get_round_results(event_obj_id, round_num)
    results_dict = {r['house_id']: r['rank'] for r in existing_results}
    dq_houses = {r['house_id'] for r in existing_results if r.get('status') == 'dq'}

    return render_template('management_eating_round.html',
                           key=key,
                           event=event,
                           round_num=round_num,
                           rounds=EATING_ROUNDS,
                           houses=houses,
                           results=results_dict,
                           dq_houses=dq_houses)


@core.app.route('/<key>/management/eating/<string:event_id>/rankings/', methods=['GET', 'POST'])
@login_required
def management_eating_rankings(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _model_to_dict(core.db.session.get(core.Event, event_obj_id))
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _rows_to_dicts(core.House.query.order_by(core.House.name).all())

    if request.method == 'POST':
        if request.form.get('action') == 'clear_override':
            core.EatingRound.query.filter_by(
                event_id=event_obj_id, result_type='final_ranking'
            ).delete()
            core.db.session.commit()
            _apply_eating_rankings_to_house_points(event_obj_id)
            flash('Manual final ranking cleared. The 3-round totals are now used.', 'success')
            return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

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

        core.EatingRound.query.filter_by(event_id=event_obj_id, result_type='final_ranking').delete()

        for rank, house_id in selections.items():
            core.db.session.add(core.EatingRound(
                event_id=event_obj_id,
                result_type='final_ranking',
                rank=rank,
                house_id=house_id,
                status='completed'
            ))
        core.db.session.commit()

        _apply_eating_rankings_to_house_points(event_obj_id)
        flash('Manual final ranking saved as the override.', 'success')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    rankings, has_override = _build_eating_rankings(event_obj_id)
    saved_results = {
        row['house_id']: row['rank']
        for row in _get_eating_final_results(event_obj_id)
    }
    _apply_eating_rankings_to_house_points(event_obj_id)

    return render_template('management_eating_rankings.html',
                           key=key,
                           event=event,
                           houses=houses,
                           rounds=EATING_ROUNDS,
                           rankings=rankings,
                           results=saved_results,
                           has_override=has_override,
                           all_rounds_complete=_all_rounds_complete(event_obj_id))
