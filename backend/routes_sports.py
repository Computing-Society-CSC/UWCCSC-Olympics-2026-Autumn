# routes_sports.py - sport-specific routes (food eating only)
from flask import render_template, request, redirect, url_for, flash
from . import core
from .helpers import login_required

EATING_ROUNDS = (1, 2, 3)
TOTAL_SCORE = 'total_score'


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


def _get_eating_final_results(event_obj_id):
    return _rows_to_dicts(
        core.EatingRound.query
        .filter_by(event_id=event_obj_id, result_type='final_ranking')
        .order_by(core.EatingRound.rank)
        .all()
    )


def _get_total_score_results(event_obj_id):
    return _rows_to_dicts(
        core.EatingRound.query
        .filter_by(event_id=event_obj_id, result_type=TOTAL_SCORE)
        .order_by(core.EatingRound.rank)
        .all()
    )


def _scores_complete(event_obj_id):
    return core.EatingRound.query.filter_by(
        event_id=event_obj_id, result_type=TOTAL_SCORE
    ).count() >= 12


def _all_rounds_complete(event_obj_id):
    """True when the legacy 3-round ranking flow has all 12 houses in every round."""
    return all(
        core.EatingRound.query.filter_by(event_id=event_obj_id, round=round_num).count() >= 12
        for round_num in EATING_ROUNDS
    )


def _legacy_totals(event_obj_id):
    """Sum legacy 12-to-1 round points, keeping per-round details for display."""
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
    return totals, round_details


def _score_rankings(event_obj_id):
    """All houses ordered by total score (or legacy 3-round points), no manual override."""
    legacy_totals, round_details = _legacy_totals(event_obj_id)
    score_results = _get_total_score_results(event_obj_id)

    if score_results:
        rankings = []
        for row in score_results:
            house = _model_to_dict(core.db.session.get(core.House, row.get('house_id')))
            if not house:
                continue
            rankings.append({
                'house_id': house['_id'],
                'house_name': house['name'],
                'house_color': house['color'],
                'total_points': row.get('points') or 0,
                'rounds': {},
                'manual': False,
            })
    else:
        rankings = []
        for house_id, points in legacy_totals.items():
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

    rankings.sort(key=lambda row: (-row['total_points'], row['house_name']))
    for index, row in enumerate(rankings, start=1):
        row['rank'] = index
    return rankings


def _podium_tie_candidates(rankings):
    """Return the houses whose scores can still affect 1st/2nd/3rd.

    A tie at the podium boundary extends the candidate list: if 3rd and 4th are
    level, both appear; if 3rd, 4th and 5th are level, all three appear.
    """
    if len(rankings) < 12:
        return []
    scores = [row['total_points'] for row in rankings]
    if len(set(scores[:3])) == 3 and scores[2] != scores[3]:
        return []

    cutoff = scores[2]
    candidates = 3
    while candidates < len(rankings) and scores[candidates] == cutoff:
        candidates += 1
    return rankings[:candidates]


def _build_eating_rankings(event_obj_id):
    """Return (rankings, is_manual_override) for the food eating event.

    The current flow stores one total score per house. Older events that only
    have the three round-ranking rows keep working through the legacy fallback.
    A saved ``final_ranking`` list remains an optional manual tie resolution.
    """
    score_rows = _score_rankings(event_obj_id)
    final_results = _get_eating_final_results(event_obj_id)

    if final_results:
        score_map = {row['house_id']: row['total_points'] for row in score_rows}
        rounds_map = {row['house_id']: row.get('rounds', {}) for row in score_rows}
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
                'total_points': score_map.get(house['_id'], 0),
                'rounds': rounds_map.get(house['_id'], {}),
                'manual': True,
            })
        rankings.sort(key=lambda x: x['rank'] or 999)
        return rankings, True

    return score_rows, False


def _clear_eating_podium(event):
    """Remove provisional eating podium so a tie cannot award points early."""
    event.manual_1st_player_id = None
    event.manual_2nd_player_id = None
    event.manual_3rd_player_id = None
    event.status = 0


def _apply_eating_rankings_to_house_points(event_obj_id):
    """Store the 1st/2nd/3rd podium; House points are recomputed from events."""
    event = core.db.session.get(core.Event, event_obj_id)
    if not event:
        return False

    final_results = _get_eating_final_results(event_obj_id)
    score_results = _get_total_score_results(event_obj_id)

    if final_results:
        if len(final_results) < 3:
            return False
        top3_house_ids = [row.get('house_id') for row in final_results[:3]]
    elif score_results:
        if len(score_results) < 12:
            _clear_eating_podium(event)
            core.db.session.commit()
            return False
        score_rows = _score_rankings(event_obj_id)
        if _podium_tie_candidates(score_rows):
            # A podium tie must be resolved manually before any House points are awarded.
            _clear_eating_podium(event)
            core.db.session.commit()
            return False
        top3_house_ids = [row.get('house_id') for row in score_results[:3]]
    else:
        if not _all_rounds_complete(event_obj_id):
            _clear_eating_podium(event)
            core.db.session.commit()
            return False
        rankings, _ = _build_eating_rankings(event_obj_id)
        if len(rankings) < 3:
            return False
        if _podium_tie_candidates(rankings):
            _clear_eating_podium(event)
            core.db.session.commit()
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

    event.manual_1st_player_id = players[0]['_id']
    event.manual_2nd_player_id = players[1]['_id']
    event.manual_3rd_player_id = players[2]['_id']
    event.status = 2

    core.db.session.commit()
    return True


# ============= Eating Contest Routes =============
@core.app.route('/<key>/management/eating/<string:event_id>/scores/', methods=['GET', 'POST'])
@login_required
def management_eating_scores(key, event_id):
    """Enter one total score per house; highest total wins."""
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
        scores = {}
        for house in houses:
            house_id = house['_id']
            raw_score = (request.form.get(f'score_{house_id}') or '').strip()
            if raw_score == '':
                flash('Enter a total score for every house.', 'error')
                return redirect(request.url)
            try:
                score = int(raw_score)
            except ValueError:
                flash('Total scores must be whole numbers.', 'error')
                return redirect(request.url)
            if score < 0:
                flash('Total scores cannot be negative.', 'error')
                return redirect(request.url)
            scores[house_id] = score

        ordered = sorted(
            houses,
            key=lambda house: (-scores[house['_id']], house['name'])
        )

        core.EatingRound.query.filter_by(
            event_id=event_obj_id, result_type=TOTAL_SCORE
        ).delete()
        # A changed total-score table invalidates any old manual tie ranking.
        core.EatingRound.query.filter_by(
            event_id=event_obj_id, result_type='final_ranking'
        ).delete()
        for rank, house in enumerate(ordered, start=1):
            core.db.session.add(core.EatingRound(
                event_id=event_obj_id,
                result_type=TOTAL_SCORE,
                rank=rank,
                house_id=house['_id'],
                points=scores[house['_id']],
                status='completed',
            ))
        core.db.session.commit()

        _apply_eating_rankings_to_house_points(event_obj_id)
        flash('Total scores saved!', 'success')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    saved_scores = {
        row['house_id']: row.get('points')
        for row in _get_total_score_results(event_obj_id)
    }
    return render_template('management_eating_scores.html',
                           key=key,
                           event=event,
                           houses=houses,
                           scores=saved_scores,
                           scores_complete=_scores_complete(event_obj_id))


@core.app.route('/<key>/management/eating/<string:event_id>/round1/', methods=['GET'])
@login_required
def management_eating_round1(key, event_id):
    return redirect(url_for('management_eating_scores', key=key, event_id=event_id))


@core.app.route('/<key>/management/eating/<string:event_id>/round2/', methods=['GET'])
@login_required
def management_eating_round2(key, event_id):
    return redirect(url_for('management_eating_scores', key=key, event_id=event_id))


@core.app.route('/<key>/management/eating/<string:event_id>/round3/', methods=['GET'])
@login_required
def management_eating_round3(key, event_id):
    return redirect(url_for('management_eating_scores', key=key, event_id=event_id))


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
            if _get_total_score_results(event_obj_id):
                flash('Manual final ranking cleared. The entered total scores are now used.', 'success')
            else:
                flash('Manual final ranking cleared. The 3-round totals are now used.', 'success')
            return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

        score_rows = _score_rankings(event_obj_id)
        candidates = _podium_tie_candidates(score_rows)
        if not candidates:
            flash('There is no podium tie to resolve.', 'error')
            return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

        candidate_ids = [row['house_id'] for row in candidates]
        max_rank = len(candidates)
        chosen = {}
        for house_id in candidate_ids:
            raw_rank = (request.form.get(f'tie_rank_{house_id}') or '').strip()
            if raw_rank not in {str(value) for value in range(1, max_rank + 1)}:
                flash('Choose a rank for every tied house.', 'error')
                return redirect(request.url)
            chosen[house_id] = int(raw_rank)

        if len(set(chosen.values())) != max_rank:
            flash('Assign a different rank to each tied house.', 'error')
            return redirect(request.url)

        ordered_candidates = sorted(candidates, key=lambda row: chosen[row['house_id']])
        candidate_set = set(candidate_ids)
        remaining = [row for row in score_rows if row['house_id'] not in candidate_set]
        full_order = ordered_candidates + remaining

        core.EatingRound.query.filter_by(event_id=event_obj_id, result_type='final_ranking').delete()
        for rank, row in enumerate(full_order, start=1):
            core.db.session.add(core.EatingRound(
                event_id=event_obj_id,
                result_type='final_ranking',
                rank=rank,
                house_id=row['house_id'],
                status='completed'
            ))
        core.db.session.commit()

        _apply_eating_rankings_to_house_points(event_obj_id)
        flash('Tie ranking saved as the final ranking.', 'success')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    rankings, has_override = _build_eating_rankings(event_obj_id)
    saved_results = {
        row['house_id']: row['rank']
        for row in _get_eating_final_results(event_obj_id)
    }
    _apply_eating_rankings_to_house_points(event_obj_id)

    score_results = _get_total_score_results(event_obj_id)
    tie_candidates = _podium_tie_candidates(_score_rankings(event_obj_id))
    return render_template('management_eating_rankings.html',
                           key=key,
                           event=event,
                           houses=houses,
                           rounds=EATING_ROUNDS,
                           rankings=rankings,
                           results=saved_results,
                           has_override=has_override,
                           score_mode=bool(score_results),
                           scores_complete=_scores_complete(event_obj_id),
                           all_rounds_complete=_all_rounds_complete(event_obj_id),
                           tie_candidates=tie_candidates,
                           tie_warning=(bool(tie_candidates) and not has_override),
                           max_tie_rank=len(tie_candidates))
