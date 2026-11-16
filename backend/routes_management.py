# routes_management.py - management and admin routes
from flask import render_template, request, redirect, url_for, jsonify, flash
from datetime import datetime
from html import escape
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from . import core
from . import formats
from .time_utils import china_now


@core.app.errorhandler(500)
def _management_error_page(error):
    """Expose the real error on the password-protected management pages.

    A live event should not fail with a blank "Internal Server Error" while the
    operator cannot reach the server log.  Public pages keep the generic page;
    management paths (which contain the secret key) show the exception message
    so it can be copied into a bug report.
    """
    try:
        core.db.session.rollback()
    except Exception:
        pass
    original = getattr(error, 'original_exception', None) or error
    summary = f'{type(original).__name__}: {original}'
    core.app.logger.error('Unhandled error on %s: %s', request.path, summary)

    if '/management/' in request.path:
        return (
            '<!doctype html><html><head><meta charset="utf-8">'
            '<title>Management error</title></head>'
            '<body style="font-family: sans-serif; padding: 2rem; max-width: 960px; margin: auto;">'
            '<h1 style="color: #b00020;">绠＄悊鍚庡彴鍑洪敊浜?/ Management error</h1>'
            '<p>璇锋妸涓嬮潰杩欐閿欒淇℃伅澶嶅埗鍙戠粰寮€鍙戣€呫€?/p>'
            '<pre style="white-space: pre-wrap; background: #f5f5f5; '
            'padding: 1rem; border-radius: 8px; overflow-wrap: anywhere;">'
            f'{escape(summary)}</pre>'
            '<p><a href="javascript:history.back()">杩斿洖涓婁竴椤?/ Back</a></p>'
            '</body></html>',
            500,
        )
    return (
        '<!doctype html><html><body><h1>Internal Server Error</h1></body></html>',
        500,
    )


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


def _parse_form_datetime(value):
    return datetime.strptime(value.replace('T', ' '), '%Y-%m-%d %H:%M')


def _format_form_datetime(value):
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%dT%H:%M')
    return str(value).replace(' ', 'T') if value else ''


def _house_by_id(house_id):
    return _model_to_dict(core.db.session.get(core.House, house_id))


def _player_by_id(player_id):
    return _model_to_dict(core.db.session.get(core.Player, player_id))


def _player_by_name(name):
    return _model_to_dict(core.Player.query.filter_by(name=name).first())


def _player_by_house(house_id):
    return _model_to_dict(core.Player.query.filter_by(house_id1=house_id).first())


def _event_by_id(event_id):
    parsed_id = _parse_event_id(event_id)
    if parsed_id is None:
        return None
    return _model_to_dict(core.db.session.get(core.Event, parsed_id))


def _event_model_by_id(event_id):
    parsed_id = _parse_event_id(event_id)
    if parsed_id is None:
        return None
    return core.db.session.get(core.Event, parsed_id)


def _all_houses(order_by=None):
    query = core.House.query
    if order_by is not None:
        query = query.order_by(order_by)
    return _rows_to_dicts(query.all())


def _event_extra_from(data):
    model_fields = set(core.Event.__table__.columns.keys())
    return {key: value for key, value in data.items() if key not in model_fields}


def _create_event_from_data(data):
    extra = _event_extra_from(data)
    event = core.Event(
        name=data['name'],
        start_time=data['start_time'],
        end_time=data['end_time'],
        status=data['status'],
        category=data.get('category', 'Individual'),
        gender=data.get('gender') or 'Mixed',
        location=data.get('location', 'TBD'),
        event_type=data.get('event_type', 'general'),
        archery_darts_type=data.get('archery_darts_type'),
        general_type=data.get('general_type'),
        track_field_type=data.get('track_field_type'),
        qualification=data.get('qualification'),
        manual_1st_player_id=data.get('manual_1st_player_id'),
        manual_2nd_player_id=data.get('manual_2nd_player_id'),
        manual_3rd_player_id=data.get('manual_3rd_player_id'),
        extra=extra or None,
        created_at=data.get('created_at') or datetime.utcnow()
    )
    core.db.session.add(event)
    core.db.session.commit()
    return event


def _apply_fields(row, data):
    """Assign ``data`` onto an ORM row, storing keys without a matching column in the JSON ``extra`` column."""
    columns = set(row.__table__.columns.keys())
    extra = dict(row.extra) if ('extra' in columns and isinstance(row.extra, dict)) else {}
    for key, value in data.items():
        if key in columns and key != 'extra':
            setattr(row, key, value)
        else:
            extra[key] = value
    if 'extra' in columns:
        row.extra = extra or None
    return row


def _get_or_create(model, filters):
    row = model.query.filter_by(**filters).first()
    if row is None:
        row = model(**filters)
        core.db.session.add(row)
    return row


def _sport_mentioned_in_name(name):
    """Best guess at the individual sport named in an event title.

    Used only to warn when the name and the selected general type disagree
    (e.g. "Badminton (Male)" created as Tennis), which changes the scoring UI.
    """
    text = (name or '').lower()
    if 'badminton' in text:
        return 'badminton'
    if 'table tennis' in text or 'tabletennis' in text:
        return 'table_tennis'
    if 'tennis' in text:
        return 'tennis'
    if 'arm wrestling' in text or 'armwrestling' in text:
        return 'armwrestling'
    return None


def _default_event_category(event_type, general_type=None, track_field_type=None,
                            swimming_type=None, archery_darts_type=None):
    """Return the default scoring category for a sport."""
    if event_type == 'general':
        if general_type in ('basketball', 'frisbee', 'volleyball'):
            return 'Team'
        if general_type in ('dodgeball', 'tug_of_war'):
            return 'House'
        return 'Individual'
    if event_type == 'archery_darts':
        return 'Team' if archery_darts_type == 'archery' else 'Individual'
    if event_type == 'track_field':
        return 'Team' if track_field_type == '4x100m' else 'Individual'
    if event_type == 'swimming':
        return 'Team' if swimming_type == 'relay' else 'Individual'
    if event_type in ('football', 'chess', 'swimming_relay'):
        return 'Team'
    return 'Individual'


DRAW_FORMAT_KEY = 'format'

# Individual sports that use the 10/14-player draw (2026 revision). Kept as
# aliases so the fallback logic lives in one place (``formats``).
DRAW_GENERAL_TYPES = formats.DRAW_GENERAL_TYPES
DRAW_SIZE_BY_GENDER = formats.DRAW_SIZE_BY_GENDER
DRAW_SIZE_FALLBACK = formats.DEFAULT_DRAW_SIZE


def _default_draw_size(event):
    """Draw size implied by the sport and gender, or None for other events."""
    return formats.default_draw_size(event)


def _timed_event_has_results(event, event_id):
    """True once a timed event has a time, DNF, jump mark or podium.

    Placeholder rows (including the old 12-house heat rows) do not count, so a
    gender change may rebuild the layout. Any recorded result locks it.
    """
    event_type = event.get('event_type')
    rows = []
    if event_type == 'track_field':
        if event.get('track_field_type') == 'long_jump':
            if core.TrackFieldLongJump.query.filter(
                core.TrackFieldLongJump.event_id == event_id,
                core.TrackFieldLongJump.best.isnot(None),
            ).count():
                return True
        else:
            rows = (
                core.TrackFieldHeat.query.filter_by(event_id=event_id).all()
                + core.TrackFieldFinal.query.filter_by(event_id=event_id).all()
            )
    elif event_type in ('swimming', 'swimming_relay'):
        rows = (
            core.SwimmingHeat.query.filter_by(event_id=event_id).all()
            + core.SwimmingFinal.query.filter_by(event_id=event_id).all()
        )

    if any(
        row.time_total is not None
        or (row.status and row.status != 'pending')
        for row in rows
    ):
        return True
    return core.EventPlacement.query.filter_by(event_id=event_id).count() > 0


def _event_draw_size(event):
    """Return the configured draw size, or None for a legacy 12-house event.

    Order: saved ``format.draw_size`` 鈫?sport/gender default (only while the
    event has no fixtures, so a bracket already in progress is never switched) 鈫?
    None (legacy 12-house UI).

    ``_event_by_id`` returns the model dict with ``extra`` merged to the top
    level, so look for ``format`` in both places.
    """
    if not isinstance(event, dict):
        return None
    fmt = event.get(DRAW_FORMAT_KEY)
    if not isinstance(fmt, dict):
        extra = event.get('extra')
        fmt = extra.get(DRAW_FORMAT_KEY) if isinstance(extra, dict) else None
    if isinstance(fmt, dict) and fmt.get('draw_size'):
        return formats.normalize_draw_size(fmt['draw_size'])

    # Individual track & field / swimming: 10 male, 14 female. A legacy Mixed
    # event (or one with recorded results) stays on the 12-house UI.
    timed_size = formats.timed_draw_size(event)
    if timed_size is not None:
        event_id = event.get('_id') or event.get('id')
        if not event_id:
            return timed_size
        return None if _timed_event_has_results(event, event_id) else timed_size

    default_size = _default_draw_size(event)
    if default_size is None:
        return None
    event_id = event.get('_id') or event.get('id')
    if not event_id:
        return default_size

    if event.get('event_type') == 'kayaking':
        # A legacy kayaking event has 12 house rows. Only auto-upgrade it while
        # every row is still an untouched placeholder; once a time exists it
        # must stay on the legacy page so no result is ever hidden.
        rows = core.KayakingResult.query.filter_by(event_id=event_id).all()
        has_legacy_data = any(
            row.time_total is not None
            or row.entrant_id is not None
            or row.rank is not None
            or row.status not in (None, 'pending')
            for row in rows
        )
        if has_legacy_data:
            return None
        # A Mixed kayaking event keeps the old 12-house UI instead of showing a
        # half-configured individual draw.
        return default_size if default_size in (10, 14) else None

    if core.GeneralMatch.query.filter_by(event_id=event_id).count():
        # Existing (legacy) bracket: keep its UI instead of switching mid-event.
        return None
    return default_size


def _draw_plan(event):
    return formats.plan_for(_event_draw_size(event) or formats.DEFAULT_DRAW_SIZE)


def _event_entrants(event_obj_id):
    rows = (
        core.EventEntrant.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.EventEntrant.slot_no)
        .all()
    )
    return _rows_to_dicts(rows)


def _store_event_extra(event_obj_id, values):
    """Merge keys into ``events.extra`` without dropping unrelated keys."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return
    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra.update(values)
    event_model.extra = extra or None


def _clear_event_extra_keys(event_obj_id, keys):
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return
    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    for key in keys:
        extra.pop(key, None)
    event_model.extra = extra or None


def _entrant_labels(entrants):
    """Map entrant id -> display label.

    A participant name entered on the Round 1 draw sheet is shown together with
    the house, so later stages keep the house visible for scoring
    ("Alice (Baile)"). Seats without a name fall back to the house, numbered when
    that house entered twice.
    """
    totals = {}
    for entrant in entrants:
        house_id = entrant.get('house_id')
        totals[house_id] = totals.get(house_id, 0) + 1

    seen = {}
    labels = {}
    for entrant in entrants:
        house_id = entrant.get('house_id')
        house = _house_by_id(house_id)
        house_name = house['name'] if house else house_id
        seen[house_id] = seen.get(house_id, 0) + 1
        player_name = (entrant.get('player_name') or '').strip()
        if player_name:
            labels[entrant['_id']] = f"{player_name} ({house_name})"
        elif totals.get(house_id, 0) > 1:
            labels[entrant['_id']] = f"{house_name} {seen[house_id]}"
        else:
            labels[entrant['_id']] = house_name
    return labels


def _entrant_by_id(entrant_id):
    try:
        return _model_to_dict(core.db.session.get(core.EventEntrant, int(entrant_id)))
    except (TypeError, ValueError):
        return None


def _winner_side_from_form(match, raw_value):
    """Return 1 or 2 for a submitted winner, accepting entrant or house values."""
    raw_value = (raw_value or '').strip()
    if not raw_value:
        return None
    if raw_value.startswith('e'):
        try:
            entrant_id = int(raw_value[1:])
        except ValueError:
            return None
        if match.get('entrant1_id') == entrant_id:
            return 1
        if match.get('entrant2_id') == entrant_id:
            return 2
        return None
    if raw_value == match.get('house1_id'):
        return 1
    if raw_value == match.get('house2_id'):
        return 2
    return None


def _apply_general_winner(row, match, side):
    """Record the winning side, keeping the winning draw slot when there is one."""
    if side == 1:
        house_id = match.get('house1_id')
        entrant_id = match.get('entrant1_id')
    else:
        house_id = match.get('house2_id')
        entrant_id = match.get('entrant2_id')
    if not house_id:
        return None
    row.winner_id = house_id
    row.status = 'completed'
    extra = dict(row.extra) if isinstance(row.extra, dict) else {}
    if entrant_id:
        extra['winner_entrant_id'] = entrant_id
    else:
        extra.pop('winner_entrant_id', None)
    row.extra = extra or None
    return house_id


def _general_match_diff(match, general_type):
    """Points difference of a finished match, used to pick the Round 2 bye."""
    if general_type == 'badminton':
        points1 = points2 = 0
        for set_score in match.get('set_scores') or []:
            try:
                points1 += int(set_score[0] or 0)
                points2 += int(set_score[1] or 0)
            except (TypeError, ValueError, IndexError):
                continue
        return abs(points1 - points2)
    if general_type == 'dodgeball':
        return abs((match.get('left1') or 0) - (match.get('left2') or 0))
    score1 = match.get('score1')
    score2 = match.get('score2')
    if score1 is None or score2 is None:
        return 0
    return abs(score1 - score2)


def _round1_bye_ranking(round1_matches, general_type):
    """Rank the Round 1 winners by points difference, largest first.

    Returns ``[(diff, winner_row), ...]``; ``winner_row`` is the shape produced by
    ``_match_winner_side_row`` so the caller can build a match straight away.
    """
    ranked = []
    for match in round1_matches:
        if match.get('status') != 'completed' or not match.get('winner_id'):
            continue
        row = _match_winner_side_row(match)
        if not row:
            continue
        ranked.append((_general_match_diff(match, general_type), row))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked


def _round1_bye_leaders(round1_matches, general_type):
    """Winners tied for the largest Round 1 points difference (1 = unique)."""
    ranked = _round1_bye_ranking(round1_matches, general_type)
    if not ranked:
        return []
    best = ranked[0][0]
    return [
        {'diff': diff, 'key': _winner_key(row),
         'label': row.get('label') or row.get('house_id')}
        for diff, row in ranked
        if diff == best
    ]


def _round1_bye_candidate(round1_matches, general_type):
    """Return the Round 1 match whose winner has the largest points difference.

    Returns ``None`` when the lead is tied (or nothing is finished): the draw then
    falls back to the first completed match in order and the manager picks the bye
    on the Round 2 page.
    """
    ranked = _round1_bye_ranking(round1_matches, general_type)
    if not ranked:
        return None
    best = ranked[0][0]
    leaders = [row for diff, row in ranked if diff == best]
    if len(leaders) > 1:
        return None
    winner_key = _winner_key(leaders[0])
    for match in round1_matches:
        if match.get('status') != 'completed' or not match.get('winner_id'):
            continue
        row = _match_winner_side_row(match)
        if row and _winner_key(row) == winner_key:
            return match
    return None


def _winner_entrant_id(match):
    """Winning slot of a finished match (falls back to the winning house).

    ``_rows_to_dicts`` merges a row's JSON ``extra`` into the dict, so
    ``winner_entrant_id`` is read from the top level here.
    """
    if not match:
        return None
    entrant_id = match.get('winner_entrant_id')
    if not entrant_id:
        extra = match.get('extra')
        if isinstance(extra, dict):
            entrant_id = extra.get('winner_entrant_id')
    if entrant_id:
        return entrant_id
    if match.get('winner_id') == match.get('house1_id'):
        return match.get('entrant1_id')
    return match.get('entrant2_id')


from .helpers import (
    login_required,
    calculate_event_points,
    get_release_time,
    get_event_start_time,
    is_final_day_released,
    get_event_dates,
    get_configured_start_date,
    clear_event_schedule_cache,
    event_placements,
    event_placement_map,
)

# ============= Management routes =============
@core.app.route('/<key>/management/')
@login_required
def management_home(key):
    return render_template('management_home.html', key=key, debug_enabled=core.DEBUG)


# ============= Debug-only maintenance routes =============
def _clear_all_events(session):
    """Delete every event plus all match, draw and result rows that reference it.

    ``session`` is passed in so the deletion order can be tested against an
    isolated database. Houses, players and settings are intentionally kept.
    """
    # Children first so foreign keys stay satisfied: chess boards point at chess
    # matches, placements point at entrants, and general/other match tables point
    # at both entrants and events.
    session.query(core.ChessBoard).delete(synchronize_session=False)
    session.query(core.EventPlacement).delete(synchronize_session=False)

    related_models = [
        core.GeneralMatch, core.ChessMatch,
        core.ArcheryDartsQualifying, core.ArcheryDartsFinal,
        core.TrackFieldHeat, core.TrackFieldFinal, core.TrackFieldLongJump,
        core.SwimmingHeat, core.SwimmingFinal, core.KayakingResult,
        core.EatingRound, core.FootballRound1Match, core.FootballRound2Match,
        core.FootballRound3Match,
    ]
    for model in related_models:
        session.query(model).delete(synchronize_session=False)

    # Legacy tables from database/schema_mysql.sql have no ORM model but still
    # carry an event foreign key, so clear them when they exist. Inspect through
    # the session's own connection so this stays inside the same transaction.
    existing_tables = set(inspect(session.connection()).get_table_names())
    for table in ('mixed_teams', 'mixed_finals'):
        if table in existing_tables:
            session.execute(text(f'DELETE FROM {table}'))

    session.query(core.EventEntrant).delete(synchronize_session=False)
    session.query(core.Event).delete(synchronize_session=False)


# These routes exist only while DEBUG=true. They are registered conditionally so
# a production deployment (DEBUG=false) returns 404 even if someone knows the URL.
if core.DEBUG:
    @core.app.route('/<key>/management/debug/clear-events/', methods=['POST'])
    @login_required
    def debug_clear_all_events(key):
        """Clear every event after the operator confirms by typing DELETE."""
        if request.form.get('confirm', '').strip() != 'DELETE':
            flash('Debug: type DELETE to confirm clearing all events.', 'error')
            return redirect(url_for('management_home', key=key))

        try:
            event_count = core.Event.query.count()
            _clear_all_events(core.db.session)
            core.db.session.commit()
            flash(
                f'Debug: cleared all {event_count} event(s) and their result data.',
                'success'
            )
        except Exception as exc:
            core.db.session.rollback()
            flash(f'Debug: failed to clear events: {exc}', 'error')
        return redirect(url_for('management_home', key=key))


def _build_house_points_breakdown():
    houses = _all_houses(core.House.id)
    house_lookup = {
        house['_id']: {
            **house,
            'competition_points': 0,
            'participation_points': house.get('participation_points', 0),
            'total_points': house.get('participation_points', 0),
            'entries': []
        }
        for house in houses
    }

    player_cache = {}
    events = _rows_to_dicts(
        core.Event.query
        .filter(
            (core.Event.manual_1st_player_id.isnot(None)) |
            (core.Event.manual_2nd_player_id.isnot(None)) |
            (core.Event.manual_3rd_player_id.isnot(None))
        )
        .order_by(core.Event.start_time)
        .all()
    )

    for event in events:
        category = event.get('category', 'Individual')

        # Draw events store entrant-level placements: one house can hold two
        # podium places, and each placement scores separately.
        positions = event_placements(event)
        if positions:
            for row in positions:
                house_id = row.get('house_id')
                pos = row.get('position')
                if house_id not in house_lookup or pos not in FINAL_POSITION_ORDER:
                    continue
                player = _player_by_house(house_id)
                if not player:
                    continue
                points = calculate_event_points(event, pos, house_id)
                house_lookup[house_id]['competition_points'] += points
                house_lookup[house_id]['entries'].append({
                    'type': 'event',
                    'event_id': event['_id'],
                    'event_name': event.get('name', 'Unnamed Event'),
                    'event_type': event.get('event_type', 'general'),
                    'category': category,
                    'position': pos,
                    'player_name': row.get('label') or player.get('name', 'Unknown Player'),
                    'points': points,
                    'start_time': event.get('start_time'),
                    'location': event.get('location', 'TBD')
                })
            continue

        # Manual final ranking maps (general / football / archery / long jump)
        # may contain equal ranks, so they take precedence over the three
        # legacy podium columns.
        ranking_map = _final_ranking_map_from_event(event)
        if ranking_map:
            for house_id, pos in ranking_map.items():
                if house_id not in house_lookup:
                    continue
                player = _player_by_house(house_id)
                if not player:
                    continue
                points = calculate_event_points(event, pos, house_id)
                house_lookup[house_id]['competition_points'] += points
                house_lookup[house_id]['entries'].append({
                    'type': 'event',
                    'event_id': event['_id'],
                    'event_name': event.get('name', 'Unnamed Event'),
                    'event_type': event.get('event_type', 'general'),
                    'category': category,
                    'position': pos,
                    'player_name': player.get('name', 'Unknown Player'),
                    'points': points,
                    'start_time': event.get('start_time'),
                    'location': event.get('location', 'TBD')
                })
            continue

        for pos_key, pos in [('manual_1st_player_id', '1st'),
                             ('manual_2nd_player_id', '2nd'),
                             ('manual_3rd_player_id', '3rd')]:
            player_id = event.get(pos_key)
            if not player_id:
                continue
            if player_id in player_cache:
                player = player_cache[player_id]
            else:
                player = _player_by_id(player_id)
                player_cache[player_id] = player
            if not player:
                continue

            house_id = player.get('house_id1')
            if not house_id or house_id not in house_lookup:
                continue

            points = calculate_event_points(event, pos, house_id)
            house_lookup[house_id]['competition_points'] += points
            house_lookup[house_id]['entries'].append({
                'type': 'event',
                'event_id': event['_id'],
                'event_name': event.get('name', 'Unnamed Event'),
                'event_type': event.get('event_type', 'general'),
                'category': category,
                'position': pos,
                'player_name': player.get('name', 'Unknown Player'),
                'points': points,
                'start_time': event.get('start_time'),
                'location': event.get('location', 'TBD')
            })

    ranked_houses = []
    for house in houses:
        row = house_lookup[house['_id']]
        participation_points = row.get('participation_points', 0)
        if participation_points:
            row['entries'].append({
                'type': 'participation',
                'event_name': 'Participation Points',
                'position': 'Manual',
                'player_name': '',
                'points': participation_points,
                'start_time': None,
                'location': 'Management'
            })
        row['total_points'] = row['competition_points'] + participation_points
        row['entries'].sort(
            key=lambda entry: (
                entry['type'] != 'event',
                entry.get('start_time') or '',
                entry.get('event_name') or ''
            )
        )
        ranked_houses.append(row)

    ranked_houses.sort(key=lambda x: (-x['total_points'], x['_id']))
    return ranked_houses

# ============= Event list =============
@core.app.route('/<key>/management/events/', methods=['GET'])
@login_required
def management_events_list(key):
    events = _rows_to_dicts(core.Event.query.order_by(core.Event.start_time.desc()).all())
    events_summary = []
    for event in events:
        # Winner label: house and participant name are shown separately.
        winner_house = None
        winner_name = None
        placements = event_placements(event)
        first_place = next((row for row in placements if row.get('position') == '1st'), None)
        if first_place:
            house = _house_by_id(first_place.get('house_id'))
            winner_house = house['name'] if house else first_place.get('house_id')
            if first_place.get('entrant_id'):
                entrant = _entrant_by_id(first_place['entrant_id'])
                winner_name = (entrant or {}).get('player_name')
        elif event.get('manual_1st_player_id'):
            winner = _player_by_id(event['manual_1st_player_id'])
            if winner:
                winner_name = winner['name']

        events_summary.append({
            '_id': event['_id'],
            'name': event['name'],
            'status': event['status'],
            'start_time': event['start_time'],
            'end_time': event['end_time'],
            'location': event.get('location', 'TBD'),
            'event_type': event.get('event_type', 'general'),
            'gender': event.get('gender'),
            'swimming_type': event.get('swimming_type'),
            'archery_darts_type': event.get('archery_darts_type'),
            'general_type': event.get('general_type'),
            'track_field_type': event.get('track_field_type'),
            'draw_size': _event_draw_size(event),
            'winner_house': winner_house,
            'winner_name': winner_name,
            'qualification': event.get('qualification', None)
        })

    return render_template('management_events_list.html', key=key, events=events_summary)

# ============= Create event =============
@core.app.route('/<key>/management/create-event/', methods=['GET', 'POST'])
@login_required
def management_create_event(key):
    if request.method == 'POST':
        name = request.form['name']
        start_time = _parse_form_datetime(request.form['start_time'])
        end_time = _parse_form_datetime(request.form['end_time'])
        status = int(request.form['status'])
        location = request.form.get('location', 'TBD')
        event_type = request.form['event_type']
        gender = (request.form.get('gender') or 'Mixed').strip()
        if gender not in ('Male', 'Female', 'Mixed'):
            gender = 'Mixed'

        new_event = {
            'name': name,
            'start_time': start_time,
            'end_time': end_time,
            'status': status,
            'location': location,
            'event_type': event_type,
            'gender': gender,
            'manual_1st_player_id': None,
            'manual_2nd_player_id': None,
            'manual_3rd_player_id': None,
            'created_at': datetime.utcnow()
        }

        # Archery & Darts section
        if event_type == 'archery_darts':
            precision_type = request.form.get('archery_darts_type', 'archery')
            new_event.update({
                'archery_darts_type': precision_type
            })

        # General Bracket section
        elif event_type == 'general':
            general_type = request.form.get('general_type', 'basketball')
            new_event.update({
                'general_type': general_type
            })
            if general_type in DRAW_GENERAL_TYPES:
                # Individual draws: 10 players for male, 14 for female events.
                new_event['format'] = {
                    'draw_size': DRAW_SIZE_BY_GENDER.get(gender, DRAW_SIZE_FALLBACK),
                    'bye_rule': 'points_diff',
                }

        # Track & Field section
        elif event_type == 'track_field':
            track_field_type = request.form.get('track_field_type', '60m')
            if gender not in ('Male', 'Female'):
                flash(
                    'Track & Field individual events are split by gender. '
                    'Choose Male (10 participants) or Female (14 participants); '
                    'create one event per gender.',
                    'error'
                )
                return redirect(request.url)
            new_event.update({
                'track_field_type': track_field_type,
                'format': {
                    'draw_size': formats.TIMED_DRAW_SIZE_BY_GENDER[gender],
                    'event_format': 'track_field',
                },
            })

        # Swimming section: one event type, with individual/relay as a format.
        elif event_type == 'swimming':
            swimming_type = request.form.get('swimming_type', 'individual')
            if swimming_type not in ('individual', 'relay'):
                swimming_type = 'individual'
            if swimming_type == 'individual' and gender not in ('Male', 'Female'):
                flash(
                    'Individual swimming is split by gender. Choose Male (10 participants) '
                    'or Female (14 participants); the mixed 4x50 relay stays Mixed.',
                    'error'
                )
                return redirect(request.url)
            new_event.update({
                'swimming_rounds': 2,
                'swimming_type': swimming_type
            })
            if swimming_type == 'individual':
                new_event['format'] = {
                    'draw_size': formats.TIMED_DRAW_SIZE_BY_GENDER[gender],
                    'event_format': 'swimming_individual',
                }
            else:
                # The relay is a mixed house team event; no draw slots.
                new_event['gender'] = 'Mixed'
                new_event.pop('format', None)
        # Legacy separate relay type remains readable after the merge.
        elif event_type == 'swimming_relay':
            new_event.update({
                'swimming_rounds': 2,
                'swimming_type': 'relay',
                'gender': 'Mixed',
            })
        # Kayaking section: individual timed event, split into a 10-player
        # male event and a 14-player female event.
        elif event_type == 'kayaking':
            if gender not in ('Male', 'Female'):
                flash(
                    'Kayaking is an individual timed event. Choose Male (10 participants) '
                    'or Female (14 participants); create one event per gender.',
                    'error'
                )
                return redirect(request.url)
            new_event.update({
                'kayaking_rounds': 1,
                'format': {
                    'draw_size': DRAW_SIZE_BY_GENDER.get(gender, DRAW_SIZE_FALLBACK),
                    'event_format': 'individual_timed',
                },
            })
        # Football section
        elif event_type == 'football':
            new_event.update({
                'football_rounds': 3
            })

        # Chess: 3 boards per fixture, 12 -> 6 -> 3 -> round robin, draws + tiebreak
        elif event_type == 'chess':
            new_event.update({
                'chess_boards_per_match': 3,
                'chess_rounds': 3,
                'scoring_system': 'board_win',
                'points_distribution': 'win_1_loss_0',
                'tiebreak': 'manual'
            })

        # Eating section
        elif event_type == 'eating':
            new_event.update({
                'eating_rounds': 3,
                'scoring_system': 'total_score',
                'points_distribution': 'total_score',  # One total per house; highest total wins.
                'match_format': 'total_score',
                'rules': {
                    'items_not_revealed_until_competition': True
                }
            })

        category = (request.form.get('category') or '').strip()
        is_archery = event_type == 'archery_darts' and new_event.get('archery_darts_type') == 'archery'
        if is_archery or not category:
            category = _default_event_category(
                event_type,
                new_event.get('general_type'),
                new_event.get('track_field_type'),
                new_event.get('swimming_type'),
                new_event.get('archery_darts_type'),
            )
        new_event['category'] = category

        # 2026-11 individual events are split into Male and Female events, so a
        # missing half or an accidental duplicate is easy to miss in a long list.
        duplicate_note = None
        if event_type == 'general' and new_event.get('general_type'):
            existing = core.Event.query.filter_by(
                event_type='general', gender=gender
            ).filter(core.Event.general_type == new_event['general_type']).all()
            if existing:
                duplicate_note = (
                    f"A {gender} {new_event['general_type']} event already exists "
                    f"({existing[0].name}). Delete the duplicate or edit it instead of adding a second one."
                )
        elif event_type == 'track_field' and new_event.get('track_field_type'):
            existing = core.Event.query.filter_by(
                event_type='track_field', gender=gender
            ).filter(core.Event.track_field_type == new_event['track_field_type']).all()
            if existing:
                duplicate_note = (
                    f"A {gender} {new_event['track_field_type']} event already exists "
                    f"({existing[0].name}). Edit it instead of adding a second one."
                )
        else:
            existing = core.Event.query.filter_by(name=name, gender=gender).all()
            if existing:
                duplicate_note = (
                    f"An event named '{name}' ({gender}) already exists. "
                    "Check that this is not a duplicate."
                )

        _create_event_from_data(new_event)
        if duplicate_note:
            flash(f"Warning: {duplicate_note}", 'error')

        # The name and the selected general type drive different scoring UIs;
        # warn when they disagree (e.g. "Badminton (Male)" saved as Tennis).
        if event_type == 'general':
            mentioned = _sport_mentioned_in_name(name)
            selected = new_event.get('general_type')
            if mentioned and selected and mentioned != selected:
                flash(
                    f"Warning: the name looks like {mentioned.replace('_', ' ')} but the type is "
                    f"{selected.replace('_', ' ')}. Edit the event if the scoring rules should be the other sport.",
                    'error'
                )
        if core.Event.query.filter_by(name=name).count() > 1:
            flash('Warning: another event with the same name already exists. Check for a duplicate.', 'info')
        flash('Event created successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))

    return render_template('management_create_event.html', key=key)

# ============= Track & Field (House-Based) =============
def _track_field_time_total(minutes_raw, seconds_raw):
    if minutes_raw == '' and seconds_raw == '':
        return None, None, None
    if minutes_raw == '' or seconds_raw == '':
        raise ValueError('Both minutes and seconds are required.')
    minutes = int(minutes_raw)
    seconds = float(seconds_raw)
    if seconds < 0 or seconds >= 60:
        raise ValueError('Seconds must be between 0 and 59.99.')
    total = minutes * 60 + seconds
    return minutes, seconds, total


def _is_na(value):
    v = (value or '').strip().upper()
    return v in {'NA', 'N/A', 'DNF'}


def _parse_precision_score(raw):
    """Parse an archery/darts qualifying score without raising a 500.

    The score field is deliberately free text so managers can type N/A or DNF.
    Mobile keyboards also produce values such as ``45.0`` or a comma-separated
    number, so accept whole-number decimals and report anything else as a
    normal validation error.
    """
    text = (raw or '').strip()
    if text == '':
        return None, 'skip'
    if _is_na(text):
        return None, 'dnf'
    try:
        return int(text), 'completed'
    except ValueError:
        value = text.replace(',', '')
        try:
            number = float(value)
        except ValueError:
            raise ValueError(f"'{text}' is not a whole number.")
        if not number.is_integer():
            raise ValueError(f"'{text}' is not a whole number.")
        return int(number), 'completed'


def _parse_time_with_status(minutes_raw, seconds_raw):
    minutes_raw = (minutes_raw or '').strip()
    seconds_raw = (seconds_raw or '').strip()
    if minutes_raw == '' and seconds_raw == '':
        return None, None, None, 'pending'
    if _is_na(minutes_raw) or _is_na(seconds_raw):
        return None, None, None, 'dnf'
    if minutes_raw == '':
        minutes_raw = '0'
    if seconds_raw == '':
        seconds_raw = '0'
    minutes, seconds, total = _track_field_time_total(minutes_raw, seconds_raw)
    return minutes, seconds, total, 'completed'


def _parse_penalty_seconds(raw):
    """Parse the optional relay run-up-zone penalty (seconds)."""
    raw = (raw or '').strip()
    if raw == '':
        return 0.0
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError('Penalty must be a number of seconds.')
    if value < 0 or value > 60:
        raise ValueError('Penalty must be between 0 and 60 seconds.')
    return value


def _error_summary(form_errors, limit=4):
    """Turn collected field errors into one readable sentence for the flash."""
    messages = []
    for message in form_errors.values():
        text = (message or '').strip().rstrip('.')
        if text and text not in messages:
            messages.append(text)
    if not messages:
        return ''
    shown = messages[:limit]
    if len(shown) > 1:
        shown = [shown[0]] + [text[0].lower() + text[1:] for text in shown[1:]]
    summary = '; '.join(shown)
    if len(messages) > limit:
        summary += f' (+{len(messages) - limit} more)'
    return summary + '.'


def _parse_badminton_set_value(raw_value):
    """Return the entered points, or ``None`` when the box was left blank.

    A blank side is treated as 0 by the caller, so a 21-0 set only needs the 21.
    """
    raw_value = (raw_value or '').strip()
    if raw_value == '' or _is_na(raw_value):
        return None
    value = int(raw_value)
    if value < 0:
        raise ValueError('Scores cannot be negative.')
    return value


def _process_badminton_match_submission(match_id, request_form, form_errors):
    set_scores = []
    wins1 = 0
    wins2 = 0
    match_finished = False

    for set_index in range(1, 4):
        raw1 = request_form.get(f'set{set_index}_1_{match_id}', '')
        raw2 = request_form.get(f'set{set_index}_2_{match_id}', '')
        error_key = f'set{set_index}_{match_id}'

        try:
            score1 = _parse_badminton_set_value(raw1)
            score2 = _parse_badminton_set_value(raw2)
        except ValueError:
            form_errors[error_key] = 'Use a number for the score, or leave it blank for 0.'
            continue

        if score1 is None and score2 is None:
            # Both sides empty: the set was not played.
            continue
        if match_finished:
            form_errors[error_key] = 'Match already decided. Leave the remaining sets blank.'
            continue

        # A blank side means 0 points.
        score1 = 0 if score1 is None else score1
        score2 = 0 if score2 is None else score2
        if score1 == score2:
            form_errors[error_key] = 'Badminton sets cannot be tied.'
            continue

        set_scores.append((score1, score2))
        if score1 > score2:
            wins1 += 1
        else:
            wins2 += 1

        if wins1 == 2 or wins2 == 2:
            match_finished = True

    if any(key.endswith(f'_{match_id}') for key in form_errors):
        return None

    if not set_scores:
        return {
            'winner_id': None,
            'status': 'pending',
            'score1': None,
            'score2': None,
            'set_scores': []
        }

    winner_id = None
    status = 'pending'
    if wins1 == 2 or wins2 == 2:
        winner_id = 1 if wins1 > wins2 else 2
        status = 'completed'

    return {
        'winner_id': winner_id,
        'status': status,
        'score1': wins1,
        'score2': wins2,
        'set_scores': set_scores
    }


def _format_track_time(total_seconds):
    if total_seconds is None:
        return ''
    minutes = int(total_seconds // 60)
    seconds = total_seconds - (minutes * 60)
    return f"{minutes}:{seconds:05.2f}"


def _timed_rows_have_results(rows):
    def value(row, key):
        return row.get(key) if isinstance(row, dict) else getattr(row, key, None)

    return any(
        value(row, 'time_total') is not None
        or (value(row, 'status') and value(row, 'status') != 'pending')
        for row in rows
    )


def _ensure_track_field_heats(event_obj_id, track_field_type=None, draw_size=None):
    """Create the heat rows for a 10/14 draw, or keep the legacy 12-house rows.

    The 10/14 layout is rebuilt only while every existing row is still an
    untouched placeholder; a single recorded time locks the current layout.
    """
    single_race = track_field_type == '800m'
    existing = (
        core.TrackFieldHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.TrackFieldHeat.heat_number, core.TrackFieldHeat.lane_number)
        .all()
    )

    if draw_size:
        expected = formats.heat_slots(draw_size, single_race=single_race)
        expected_set = set(expected)
        current = {(row.heat_number or 1, row.lane_number) for row in existing}
        if current != expected_set:
            if _timed_rows_have_results(existing):
                return
            core.TrackFieldHeat.query.filter_by(event_id=event_obj_id).delete()
            core.db.session.commit()
            existing = []
            current = set()
        by_key = {(row.heat_number or 1, row.lane_number): row for row in existing}
        for heat_number, lane_number in expected:
            if (heat_number, lane_number) not in by_key:
                core.db.session.add(core.TrackFieldHeat(
                    event_id=event_obj_id,
                    heat_number=heat_number,
                    lane_number=lane_number,
                    house_id=None,
                    entrant_id=None,
                    minutes=None,
                    seconds=None,
                    time_total=None,
                    status='pending',
                ))
        core.db.session.commit()
        return

    if existing:
        for lane in existing:
            if lane.status is None:
                lane.status = 'completed' if lane.time_total is not None else 'pending'
        core.db.session.commit()
        return

    # Legacy 12-house layout: 3 heats x 4 lanes, 800m as one 12-lane race.
    if track_field_type == '800m':
        heat_lane_pairs = [(1, lane_num) for lane_num in range(1, 13)]
    else:
        heat_lane_pairs = [
            (heat_num, lane_num)
            for heat_num in range(1, 4)
            for lane_num in range(1, 5)
        ]
    for heat_num, lane_num in heat_lane_pairs:
        core.db.session.add(core.TrackFieldHeat(
            event_id=event_obj_id,
            heat_number=heat_num,
            lane_number=lane_num,
            house_id=None,
            minutes=None,
            seconds=None,
            time_total=None,
            status='pending'
        ))
    core.db.session.commit()


def _read_timed_slots(form, slot_count, allow_names=True):
    """Read ``slot<n>_house`` / ``slot<n>_name`` for every printed lane.

    Female heats have 3 x 5 lanes but only 14 participants, so one lane may be
    left blank. The 10-participant male draw has exactly one entrant per house,
    so names are ignored there.
    """
    selected = []
    for slot_no in range(1, slot_count + 1):
        house_id = (form.get(f'slot{slot_no}_house', '') or '').strip()
        player_name = None
        if allow_names:
            player_name = (form.get(f'slot{slot_no}_name', '') or '').strip() or None
        selected.append((slot_no, house_id, player_name))
    return selected


def _store_timed_entrants(event_obj_id, selected, allow_duplicates,
                          allow_empty=False, max_entrants=None):
    """Validate a 10/14 roster and replace ``event_entrants``.

    Male (10) draws require ten distinct houses. Female (14) draws use three
    heats of five lanes, so one lane may be blank; a house may appear twice,
    but the second seat must carry a player name.
    """
    if not allow_empty:
        for slot_no, house_id, _ in selected:
            if not house_id:
                raise ValueError(
                    f'Choose a house for every participant (lane #{slot_no} is empty).'
                )

    active = [
        (slot_no, house_id, player_name)
        for slot_no, house_id, player_name in selected
        if house_id
    ]
    if max_entrants is not None and len(active) > max_entrants:
        raise ValueError(f'This draw allows at most {max_entrants} participants.')

    house_counts = {}
    for _, house_id, _ in active:
        if not _house_by_id(house_id):
            raise ValueError('Choose a valid house for every participant.')
        house_counts[house_id] = house_counts.get(house_id, 0) + 1

    if not allow_duplicates:
        duplicates = [house_id for house_id, count in house_counts.items() if count > 1]
        if duplicates:
            raise ValueError('Each house can only enter one participant in this draw.')

    for slot_no, house_id, player_name in active:
        if house_counts.get(house_id, 0) > 1:
            if house_counts[house_id] > 2:
                raise ValueError('A house can enter at most two participants.')
            if not player_name:
                house = _house_by_id(house_id)
                raise ValueError(
                    f'{house["name"] if house else house_id} enters more than one participant; '
                    f'add a name for participant #{slot_no}.'
                )

    core.EventPlacement.query.filter_by(event_id=event_obj_id).delete()
    core.EventEntrant.query.filter_by(event_id=event_obj_id).delete()
    core.db.session.flush()
    created = {}
    for slot_no, house_id, player_name in active:
        entrant = core.EventEntrant(
            event_id=event_obj_id,
            slot_no=slot_no,
            house_id=house_id,
            player_name=player_name,
            status='active',
        )
        core.db.session.add(entrant)
        core.db.session.flush()
        created[slot_no] = entrant
    return created


def _apply_entrants_to_rows(rows, entrants_by_slot, slots):
    for index, row in enumerate(rows, start=1):
        entrant = entrants_by_slot.get(index)
        if entrant is None:
            continue
        row.entrant_id = entrant.id
        row.house_id = entrant.house_id


def _track_field_all_times_complete(heats, draw_size=None):
    rows = [lane for lane in heats if lane.get('house_id') or lane.get('entrant_id')]
    if draw_size and len(rows) < draw_size:
        return False
    for lane in rows:
        if lane.get('time_total') is None and lane.get('status') != 'dnf':
            return False
    return True


def _compute_track_field_qualifiers(heats):
    return formats.track_qualifiers(heats)


def _generate_track_field_finals(event_obj_id, qualifiers):
    for lane_num in range(1, formats.TIMED_FINALS_LANES + 1):
        row = _get_or_create(
            core.TrackFieldFinal,
            {'event_id': event_obj_id, 'lane_number': lane_num},
        )
        _apply_fields(row, {
            'entrant_id': None,
            'house_id': None,
            'minutes': None,
            'seconds': None,
            'time_total': None,
            'rank': None,
            'status': 'pending'
        })
    for lane_num, qualifier in formats.seed_final_lanes(qualifiers):
        row = core.TrackFieldFinal.query.filter_by(
            event_id=event_obj_id, lane_number=lane_num
        ).first()
        if row is None:
            continue
        row.entrant_id = qualifier.get('entrant_id')
        row.house_id = qualifier.get('house_id')
    core.db.session.commit()


def _track_field_has_finals(track_field_type):
    return track_field_type not in ['800m', 'long_jump']


def _apply_timed_placements(event_obj_id, ranked_rows):
    """Write the top three for a timed event, entrant-aware when possible."""
    if len(ranked_rows) < 3:
        return False
    top_three = ranked_rows[:3]
    if all(row.get('entrant_id') for row in top_three):
        ranking_map = {
            f"e{row['entrant_id']}": position
            for row, position in zip(top_three, FINAL_POSITION_ORDER)
        }
        return _apply_final_ranking(event_obj_id, ranking_map)
    return _apply_house_winners(
        event_obj_id,
        top_three[0].get('house_id'),
        top_three[1].get('house_id'),
        top_three[2].get('house_id'),
    )


@core.app.route('/<key>/management/track-field/<string:event_id>/heats/', methods=['GET', 'POST'])
@login_required
def management_track_field_heats(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('track_field_type') == 'long_jump':
        return redirect(url_for('management_track_field_long_jump', key=key, event_id=event_id))

    track_field_type = event.get('track_field_type')
    single_race = track_field_type == '800m'
    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    houses = _all_houses(core.House.id)

    _ensure_track_field_heats(event_obj_id, track_field_type, draw_size)
    heat_models = (
        core.TrackFieldHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.TrackFieldHeat.heat_number, core.TrackFieldHeat.lane_number)
        .all()
    )
    heats = _rows_to_dicts(heat_models)
    has_results = _timed_rows_have_results(heat_models)
    slots = (
        formats.heat_slots(draw_size, single_race=single_race)
        if draw_mode else []
    )
    slot_count = len(slots)

    if request.method == 'POST':
        if draw_mode:
            if not has_results:
                try:
                    selected = _read_timed_slots(
                        request.form,
                        slot_count,
                        allow_names=(draw_size == 14),
                    )
                    # Drop old slot references before replacing the entrant rows;
                    # MySQL would otherwise reject the entrant DELETE on its FK.
                    for row in heat_models:
                        row.entrant_id = None
                    core.db.session.flush()
                    entrants_by_slot = _store_timed_entrants(
                        event_obj_id,
                        selected,
                        allow_duplicates=(draw_size == 14),
                        allow_empty=(draw_size == 14),
                        max_entrants=draw_size,
                    )
                except ValueError as exc:
                    core.db.session.rollback()
                    flash(str(exc), 'error')
                    return redirect(request.url)
                _apply_entrants_to_rows(heat_models, entrants_by_slot, slots)
                # Persist the draw size so the page keeps the 10/14 layout after
                # the first result is saved.
                _store_event_extra(event_obj_id, {
                    'format': {
                        'draw_size': draw_size,
                        'event_format': 'track_field',
                    },
                })

            # Parse each lane by its position in the printed heat order.
            for index, row in enumerate(heat_models, start=1):
                if not row.house_id:
                    row.minutes = None
                    row.seconds = None
                    row.time_total = None
                    row.penalty = 0
                    row.status = 'pending'
                    continue
                minutes_raw = request.form.get(f'slot{index}_min', '')
                seconds_raw = request.form.get(f'slot{index}_sec', '')
                penalty_raw = request.form.get(f'slot{index}_penalty', '')
                try:
                    minutes, seconds, total, status = _parse_time_with_status(
                        minutes_raw, seconds_raw
                    )
                    penalty = _parse_penalty_seconds(penalty_raw)
                except ValueError as exc:
                    flash(str(exc), 'error')
                    return redirect(request.url)
                row.minutes = minutes
                row.seconds = seconds
                row.penalty = penalty
                row.time_total = (total + penalty) if total is not None else None
                row.status = status
        else:
            used_houses = []
            lane_pairs = (
                [(1, lane_num) for lane_num in range(1, 13)]
                if single_race else
                [(heat_num, lane_num)
                 for heat_num in range(1, 4) for lane_num in range(1, 5)]
            )
            for heat_num, lane_num in lane_pairs:
                prefix = (
                    f'race_lane{lane_num}' if single_race
                    else f'heat{heat_num}_lane{lane_num}'
                )
                house_id = request.form.get(f'{prefix}_house', '')
                if house_id and house_id != 'NA':
                    used_houses.append(house_id)

            if len(set(used_houses)) != len(used_houses):
                flash('Each house can only be used once in the heats.', 'error')
                return redirect(request.url)

            for heat_num, lane_num in lane_pairs:
                prefix = (
                    f'race_lane{lane_num}' if single_race
                    else f'heat{heat_num}_lane{lane_num}'
                )
                house_id = request.form.get(f'{prefix}_house', '')
                minutes_raw = request.form.get(f'{prefix}_min', '')
                seconds_raw = request.form.get(f'{prefix}_sec', '')
                penalty_raw = request.form.get(f'{prefix}_penalty', '')
                lane = core.TrackFieldHeat.query.filter_by(
                    event_id=event_obj_id, heat_number=heat_num, lane_number=lane_num
                ).first()
                if lane is None:
                    continue
                if house_id == 'NA' or house_id == '':
                    lane.house_id = None
                    lane.minutes = None
                    lane.seconds = None
                    lane.time_total = None
                    lane.penalty = 0
                    lane.status = 'pending'
                    continue
                try:
                    minutes, seconds, total, status = _parse_time_with_status(
                        minutes_raw, seconds_raw
                    )
                    penalty = _parse_penalty_seconds(penalty_raw)
                except ValueError as exc:
                    flash(str(exc), 'error')
                    return redirect(request.url)
                lane.house_id = house_id
                lane.minutes = minutes
                lane.seconds = seconds
                lane.penalty = penalty
                lane.time_total = (total + penalty) if total is not None else None
                lane.status = status

        core.db.session.commit()
        event_model = core.db.session.get(core.Event, event_obj_id)
        _clear_event_final_ranking(event_model)
        core.db.session.commit()
        flash('Results updated!', 'success')
        return redirect(request.url)

    # Re-read after the ensure step so labels and entrant ids are current.
    heats = _rows_to_dicts(
        core.TrackFieldHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.TrackFieldHeat.heat_number, core.TrackFieldHeat.lane_number)
        .all()
    )
    entrants = _event_entrants(event_obj_id) if draw_mode else []
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    entrants_by_id = {entrant['_id']: entrant for entrant in entrants}
    for index, lane in enumerate(heats):
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else ('' if draw_mode else 'N/A')
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        lane['player_name'] = (
            entrants_by_id.get(lane.get('entrant_id')) or {}
        ).get('player_name')
        lane['slot_no'] = index + 1
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))

    heats_by = {}
    for lane in heats:
        heats_by.setdefault(lane.get('heat_number') or 1, []).append(lane)
    race_entries = heats if single_race else []

    heat_winners, fastest_next, qualifiers = _compute_track_field_qualifiers(heats)
    rankings = [
        {
            'house_name': lane.get('display_name', lane.get('house_name', 'N/A')),
            'time_display': _format_track_time(lane.get('time_total'))
        }
        for lane in sorted(
            [l for l in heats if l.get('time_total') is not None],
            key=lambda x: x['time_total'],
        )
    ]

    if _track_field_all_times_complete(heats, draw_size if draw_mode else None):
        if single_race:
            timed_rows = sorted(
                [l for l in heats if l.get('time_total') is not None],
                key=lambda x: x['time_total'],
            )
            if len(timed_rows) >= 3:
                _apply_timed_placements(event_obj_id, timed_rows)
        elif qualifiers:
            if core.TrackFieldFinal.query.filter_by(event_id=event_obj_id).count() == 0:
                _generate_track_field_finals(event_obj_id, qualifiers)

    return render_template(
        'management_track_field_heats.html',
        key=key,
        event=event,
        houses=houses,
        heat_rows=heats,
        heats_by=heats_by,
        race_entries=race_entries,
        heat_winners=heat_winners,
        fastest_next=fastest_next,
        qualifiers=qualifiers,
        rankings=rankings,
        draw_mode=draw_mode,
        draw_size=draw_size,
        single_race=single_race,
        has_results=has_results,
    )


@core.app.route('/<key>/management/track-field/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_track_field_finals(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if not _track_field_has_finals(event.get('track_field_type')):
        flash('This event does not have a finals round.', 'info')
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))

    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    entrants = _event_entrants(event_obj_id) if draw_mode else []
    entrant_labels = _entrant_labels(entrants) if entrants else {}

    for lane in core.TrackFieldFinal.query.filter_by(event_id=event_obj_id).filter(core.TrackFieldFinal.status.is_(None)).all():
        lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()

    if request.method == 'POST':
        for lane_num in range(1, formats.TIMED_FINALS_LANES + 1):
            lane = core.TrackFieldFinal.query.filter_by(
                event_id=event_obj_id, lane_number=lane_num
            ).first()
            if not lane or not (lane.house_id or lane.entrant_id):
                continue
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')
            penalty_raw = request.form.get(f'lane{lane_num}_penalty', '')
            try:
                minutes, seconds, total, status = _parse_time_with_status(
                    minutes_raw, seconds_raw
                )
                penalty = _parse_penalty_seconds(penalty_raw)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)

            lane.minutes = minutes
            lane.seconds = seconds
            lane.penalty = penalty
            lane.time_total = (total + penalty) if total is not None else None
            lane.status = status
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()
        flash('Finals updated!', 'success')
        return redirect(request.url)

    finals = _rows_to_dicts(
        core.TrackFieldFinal.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.TrackFieldFinal.lane_number)
        .all()
    )
    if not finals:
        flash('Finals have not been generated yet. Complete heats first.', 'info')
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))

    rankings = []
    for lane in finals:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    if finals and all(
        (l.get('time_total') is not None or l.get('status') == 'dnf')
        for l in finals if (l.get('house_id') or l.get('entrant_id'))
    ):
        rankings.sort(key=lambda x: x['time_total'])
        for idx, lane in enumerate(rankings, start=1):
            row = core.db.session.get(core.TrackFieldFinal, lane['_id'])
            if row:
                row.rank = idx
        core.db.session.commit()
        _apply_timed_placements(event_obj_id, rankings)

    return render_template(
        'management_track_field_finals.html',
        key=key,
        event=event,
        finals=finals,
        rankings=rankings,
        draw_mode=draw_mode,
    )


@core.app.route('/<key>/management/track-field/<string:event_id>/long-jump/', methods=['GET', 'POST'])
@login_required
def management_track_field_long_jump(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'track_field':
        flash('This page is only for Track & Field events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('track_field_type') != 'long_jump':
        return redirect(url_for('management_track_field_heats', key=key, event_id=event_id))

    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    houses = _all_houses(core.House.id)

    if draw_mode:
        results, ranked = _long_jump_results_and_ranked(event_obj_id)
        has_results = any(row.get('best') is not None for row in results)
        if not has_results and len(results) != draw_size:
            core.TrackFieldLongJump.query.filter_by(event_id=event_obj_id).delete()
            for _ in range(draw_size):
                core.db.session.add(core.TrackFieldLongJump(
                    event_id=event_obj_id,
                    house_id=None,
                    entrant_id=None,
                ))
            core.db.session.commit()
    else:
        for house in houses:
            _get_or_create(
                core.TrackFieldLongJump,
                {'event_id': event_obj_id, 'house_id': house['_id']},
            )
        core.db.session.commit()

    results, ranked = _long_jump_results_and_ranked(event_obj_id)
    has_results = any(row.get('best') is not None for row in results)
    entrants = _event_entrants(event_obj_id) if draw_mode else []
    entrant_labels = _entrant_labels(entrants) if entrants else {}

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            candidates = _long_jump_candidates(ranked)
            valid_keys = [row['key'] for row in candidates]
            ranking_map = _parse_final_ranking_form(request.form, valid_keys)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_track_field_long_jump', key=key, event_id=event_id))

        if draw_mode and not has_results:
            # The old rows point at the old entrants, so remove them before the
            # entrant rows are rebuilt (MySQL enforces the FK immediately).
            core.TrackFieldLongJump.query.filter_by(event_id=event_obj_id).delete()
            core.db.session.flush()
            try:
                selected = _read_timed_slots(
                    request.form,
                    len(results),
                    allow_names=(draw_size == 14),
                )
                entrants_by_slot = _store_timed_entrants(
                    event_obj_id,
                    selected,
                    allow_duplicates=(draw_size == 14),
                    max_entrants=draw_size,
                )
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)

            _store_event_extra(event_obj_id, {
                'format': {
                    'draw_size': draw_size,
                    'event_format': 'track_field',
                },
            })

            for slot_no, _, _ in selected:
                entrant = entrants_by_slot[slot_no]
                a1_raw = request.form.get(f'slot{slot_no}_attempt1', '')
                a2_raw = request.form.get(f'slot{slot_no}_attempt2', '')
                try:
                    attempt1 = round(float(a1_raw), 2) if a1_raw != '' else None
                    attempt2 = round(float(a2_raw), 2) if a2_raw != '' else None
                except ValueError:
                    core.db.session.rollback()
                    flash('Long jump distances must be numbers.', 'error')
                    return redirect(request.url)
                best = None
                if attempt1 is not None or attempt2 is not None:
                    best = max(a for a in [attempt1, attempt2] if a is not None)
                core.db.session.add(core.TrackFieldLongJump(
                    event_id=event_obj_id,
                    house_id=entrant.house_id,
                    entrant_id=entrant.id,
                    attempt1=attempt1,
                    attempt2=attempt2,
                    best=best,
                ))
        else:
            for row in results:
                form_key = row.get('form_key')
                if not form_key:
                    continue
                a1_raw = request.form.get(f'{form_key}_attempt1', '')
                a2_raw = request.form.get(f'{form_key}_attempt2', '')
                try:
                    attempt1 = round(float(a1_raw), 2) if a1_raw != '' else None
                    attempt2 = round(float(a2_raw), 2) if a2_raw != '' else None
                except ValueError:
                    flash('Long jump distances must be numbers.', 'error')
                    return redirect(request.url)
                best = None
                if attempt1 is not None or attempt2 is not None:
                    best = max(a for a in [attempt1, attempt2] if a is not None)
                row_model = core.db.session.get(core.TrackFieldLongJump, row['_id'])
                if row_model:
                    row_model.attempt1 = attempt1
                    row_model.attempt2 = attempt2
                    row_model.best = best

        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()
        flash('Long jump results updated!', 'success')
        return redirect(url_for('management_track_field_long_jump', key=key, event_id=event_id))

    results, ranked = _long_jump_results_and_ranked(event_obj_id)
    all_complete = True
    for row in results:
        if row.get('house_id') or row.get('entrant_id'):
            if row.get('attempt1') is None or row.get('attempt2') is None:
                all_complete = False
                break

    has_tie = (
        all_complete
        and len(ranked) >= 3
        and _long_jump_has_ranking_tie(ranked)
    )
    event = _event_by_id(event_id)
    saved_ranking = _placement_keys_map(event)
    candidates = _long_jump_candidates(ranked)

    # Unique top three are applied automatically; ties wait for a manual choice.
    if all_complete and len(ranked) >= 3 and not has_tie:
        auto_map = {
            candidates[0]['key']: '1st',
            candidates[1]['key']: '2nd',
            candidates[2]['key']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template(
        'management_track_field_long_jump.html',
        key=key,
        event=event,
        results=results,
        ranked=ranked,
        houses=houses,
        draw_mode=draw_mode,
        draw_size=draw_size,
        has_results=has_results,
        manual_has_tie=has_tie,
        manual_finalists=candidates,
        manual_saved_ranking=saved_ranking,
    )

# ============= Swimming (House-Based) =============
SWIMMING_BLOCKS = (('A',), ('B', 'P'), ('C',))


def _swimming_heat_house_ids():
    """Split the 12 houses into the A / B+P / C blocks used by the schedule."""
    ordered = [row['_id'] for row in _all_houses(core.House.id)]
    return [
        [house_id for house_id in ordered if house_id[:1].upper() in prefixes]
        for prefixes in SWIMMING_BLOCKS
    ]


def _ensure_swimming_heats(event_obj_id, draw_size=None):
    """Create 10/14 preliminary lanes, or keep the legacy 12-house layout.

    Individual swimming uses the same 2/3-heat manual assignment as track.
    The mixed relay keeps the printed A / B+P3 / C blocks.
    """
    if draw_size:
        expected = formats.heat_slots(draw_size)
        expected_set = set(expected)
        existing = (
            core.SwimmingHeat.query
            .filter_by(event_id=event_obj_id)
            .order_by(core.SwimmingHeat.heat_number, core.SwimmingHeat.lane_number)
            .all()
        )
        current = {(row.heat_number or 1, row.lane_number) for row in existing}
        if current != expected_set:
            if _timed_rows_have_results(existing):
                return
            core.SwimmingHeat.query.filter_by(event_id=event_obj_id).delete()
            core.db.session.commit()
            existing = []
            current = set()
        by_key = {(row.heat_number or 1, row.lane_number): row for row in existing}
        for heat_number, lane_number in expected:
            if (heat_number, lane_number) not in by_key:
                core.db.session.add(core.SwimmingHeat(
                    event_id=event_obj_id,
                    heat_number=heat_number,
                    lane_number=lane_number,
                    house_id=None,
                    entrant_id=None,
                    status='pending',
                ))
        core.db.session.commit()
        return

    blocks = _swimming_heat_house_ids()
    existing = core.SwimmingHeat.query.filter_by(event_id=event_obj_id).all()
    if not existing:
        for heat_number, house_ids in enumerate(blocks, start=1):
            for lane_number in range(1, 5):
                core.db.session.add(core.SwimmingHeat(
                    event_id=event_obj_id,
                    heat_number=heat_number,
                    lane_number=lane_number,
                    house_id=house_ids[lane_number - 1] if lane_number <= len(house_ids) else None,
                    status='pending',
                ))
        core.db.session.commit()
        return

    # Older events stored 12 lanes in a single heat. Convert them once when no
    # time has been recorded yet.
    legacy = all(lane.heat_number in (None, 0) for lane in existing)
    if legacy and not any(lane.time_total is not None for lane in existing):
        core.SwimmingHeat.query.filter_by(event_id=event_obj_id).delete()
        core.db.session.commit()
        _ensure_swimming_heats(event_obj_id)
        return

    for lane in existing:
        if lane.house_id is None:
            block = blocks[(lane.heat_number or 1) - 1] if 0 < (lane.heat_number or 1) <= len(blocks) else []
            lane_number = lane.lane_number or 0
            if 0 < lane_number <= len(block):
                lane.house_id = block[lane_number - 1]
        if lane.status is None:
            lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()


def _generate_swimming_finals(event_obj_id, qualifiers):
    for lane_num in range(1, formats.TIMED_FINALS_LANES + 1):
        row = _get_or_create(
            core.SwimmingFinal,
            {'event_id': event_obj_id, 'lane_number': lane_num},
        )
        _apply_fields(row, {
            'entrant_id': None,
            'house_id': None,
            'minutes': None,
            'seconds': None,
            'time_total': None,
            'rank': None,
            'status': 'pending'
        })
    for lane_num, qualifier in formats.seed_final_lanes(qualifiers):
        row = core.SwimmingFinal.query.filter_by(
            event_id=event_obj_id, lane_number=lane_num
        ).first()
        if row is None:
            continue
        row.entrant_id = qualifier.get('entrant_id')
        row.house_id = qualifier.get('house_id')
    core.db.session.commit()


@core.app.route('/<key>/management/swimming/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_swimming_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') not in ('swimming', 'swimming_relay'):
        flash('This page is only for Swimming events', 'error')
        return redirect(url_for('management_events_list', key=key))

    is_relay = formats.is_swimming_relay(event)
    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    houses = _all_houses(core.House.id)

    _ensure_swimming_heats(event_obj_id, draw_size)
    heat_models = (
        core.SwimmingHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.SwimmingHeat.heat_number, core.SwimmingHeat.lane_number)
        .all()
    )
    heats = _rows_to_dicts(heat_models)
    has_results = _timed_rows_have_results(heat_models)
    slots = formats.heat_slots(draw_size) if draw_mode else []
    slot_count = len(slots)

    if request.method == 'POST':
        if draw_mode:
            if not has_results:
                try:
                    selected = _read_timed_slots(
                        request.form,
                        slot_count,
                        allow_names=(draw_size == 14),
                    )
                    # Drop old slot references before replacing the entrant rows;
                    # MySQL would otherwise reject the entrant DELETE on its FK.
                    for row in heat_models:
                        row.entrant_id = None
                    core.db.session.flush()
                    entrants_by_slot = _store_timed_entrants(
                        event_obj_id,
                        selected,
                        allow_duplicates=(draw_size == 14),
                        allow_empty=(draw_size == 14),
                        max_entrants=draw_size,
                    )
                except ValueError as exc:
                    core.db.session.rollback()
                    flash(str(exc), 'error')
                    return redirect(request.url)
                _apply_entrants_to_rows(heat_models, entrants_by_slot, slots)
                _store_event_extra(event_obj_id, {
                    'format': {
                        'draw_size': draw_size,
                        'event_format': 'swimming_individual',
                    },
                })

            for index, row in enumerate(heat_models, start=1):
                if not row.house_id:
                    row.minutes = None
                    row.seconds = None
                    row.time_total = None
                    row.status = 'pending'
                    continue
                minutes_raw = request.form.get(f'slot{index}_min', '')
                seconds_raw = request.form.get(f'slot{index}_sec', '')
                try:
                    minutes, seconds, total, status = _parse_time_with_status(
                        minutes_raw, seconds_raw
                    )
                except ValueError as exc:
                    flash(str(exc), 'error')
                    return redirect(request.url)
                row.minutes = minutes
                row.seconds = seconds
                row.time_total = total
                row.status = status
        else:
            for lane in heats:
                heat_number = lane.get('heat_number') or 1
                prefix = f'heat{heat_number}_lane{lane.get("lane_number")}'
                minutes_raw = request.form.get(f'{prefix}_min', '')
                seconds_raw = request.form.get(f'{prefix}_sec', '')
                if minutes_raw == '' and seconds_raw == '':
                    minutes_raw = request.form.get(f'lane{lane.get("lane_number")}_min', '')
                    seconds_raw = request.form.get(f'lane{lane.get("lane_number")}_sec', '')
                try:
                    minutes, seconds, total, status = _parse_time_with_status(
                        minutes_raw, seconds_raw
                    )
                except ValueError as exc:
                    flash(str(exc), 'error')
                    return redirect(request.url)
                lane_model = core.db.session.get(core.SwimmingHeat, lane['_id'])
                if lane_model:
                    lane_model.minutes = minutes
                    lane_model.seconds = seconds
                    lane_model.time_total = total
                    lane_model.status = status

        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()
        flash('Round 1 updated!', 'success')
        return redirect(request.url)

    heats = _rows_to_dicts(
        core.SwimmingHeat.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.SwimmingHeat.heat_number, core.SwimmingHeat.lane_number)
        .all()
    )
    entrants = _event_entrants(event_obj_id) if draw_mode else []
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    entrants_by_id = {entrant['_id']: entrant for entrant in entrants}
    heats_by = {}
    for index, lane in enumerate(heats, start=1):
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else ('' if draw_mode else 'N/A')
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        lane['player_name'] = (
            entrants_by_id.get(lane.get('entrant_id')) or {}
        ).get('player_name')
        lane['slot_no'] = index
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        heats_by.setdefault(lane.get('heat_number') or 1, []).append(lane)

    qualifiers = formats.fastest_qualifiers(heats)
    if core.SwimmingFinal.query.filter_by(event_id=event_obj_id).count() == 0 \
            and len(qualifiers) >= formats.TIMED_FINALS_LANES:
        _generate_swimming_finals(event_obj_id, qualifiers)

    return render_template(
        'management_swimming_round1.html',
        key=key,
        event=event,
        houses=houses,
        heats=heats,
        heats_by=heats_by,
        qualifiers=qualifiers,
        draw_mode=draw_mode,
        draw_size=draw_size,
        has_results=has_results,
        is_relay=is_relay,
    )


@core.app.route('/<key>/management/swimming/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_swimming_finals(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') not in ('swimming', 'swimming_relay'):
        flash('This page is only for Swimming events', 'error')
        return redirect(url_for('management_events_list', key=key))

    is_relay = formats.is_swimming_relay(event)
    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    entrants = _event_entrants(event_obj_id) if draw_mode else []
    entrant_labels = _entrant_labels(entrants) if entrants else {}

    for lane in core.SwimmingFinal.query.filter_by(event_id=event_obj_id).filter(core.SwimmingFinal.status.is_(None)).all():
        lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()

    if request.method == 'POST':
        for lane_num in range(1, formats.TIMED_FINALS_LANES + 1):
            lane = core.SwimmingFinal.query.filter_by(
                event_id=event_obj_id, lane_number=lane_num
            ).first()
            if not lane or not (lane.house_id or lane.entrant_id):
                continue
            minutes_raw = request.form.get(f'lane{lane_num}_min', '')
            seconds_raw = request.form.get(f'lane{lane_num}_sec', '')
            try:
                minutes, seconds, total, status = _parse_time_with_status(
                    minutes_raw, seconds_raw
                )
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)

            lane.minutes = minutes
            lane.seconds = seconds
            lane.time_total = total
            lane.status = status
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()
        flash('Finals updated!', 'success')
        return redirect(request.url)

    finals = _rows_to_dicts(
        core.SwimmingFinal.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.SwimmingFinal.lane_number)
        .all()
    )
    if not finals:
        flash('Finals have not been generated yet. Complete round 1 first.', 'info')
        return redirect(url_for('management_swimming_round1', key=key, event_id=event_id))

    rankings = []
    for lane in finals:
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        lane['label'] = entrant_labels.get(lane.get('entrant_id'), lane['house_name'])
        lane['display_name'] = lane['label']
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    if finals and all(
        (l.get('time_total') is not None or l.get('status') == 'dnf')
        for l in finals if (l.get('house_id') or l.get('entrant_id'))
    ):
        rankings.sort(key=lambda x: x['time_total'])
        for idx, lane in enumerate(rankings, start=1):
            row = core.db.session.get(core.SwimmingFinal, lane['_id'])
            if row:
                row.rank = idx
        core.db.session.commit()
        _apply_timed_placements(event_obj_id, rankings)

    return render_template(
        'management_swimming_finals.html',
        key=key,
        event=event,
        finals=finals,
        rankings=rankings,
        draw_mode=draw_mode,
        is_relay=is_relay,
    )

# ============= Kayaking (Individual timed final) =============
def _ensure_kayaking_results(event_obj_id, draw_size=None):
    """Create the row set for a kayaking event.

    Individual mode (``draw_size`` 10 or 14) creates one lane per participant.
    Legacy mode keeps the original 12 house lanes byte for byte.
    """
    existing = (
        core.KayakingResult.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.KayakingResult.lane_number)
        .all()
    )

    if draw_size:
        by_lane = {lane.lane_number: lane for lane in existing}
        for lane_num in range(1, draw_size + 1):
            if lane_num not in by_lane:
                core.db.session.add(core.KayakingResult(
                    event_id=event_obj_id,
                    lane_number=lane_num,
                    house_id=None,
                    entrant_id=None,
                    minutes=None,
                    seconds=None,
                    time_total=None,
                    rank=None,
                    status='pending',
                ))
        for lane in existing:
            if lane.status is None:
                lane.status = 'completed' if lane.time_total is not None else 'pending'
        core.db.session.commit()
        return

    houses = _all_houses(core.House.id)
    if not existing:
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            core.db.session.add(core.KayakingResult(
                event_id=event_obj_id,
                lane_number=lane_num,
                house_id=house_id,
                minutes=None,
                seconds=None,
                time_total=None,
                rank=None,
                status='pending'
            ))
        core.db.session.commit()
        return

    for lane in existing:
        if lane.house_id is None:
            lane_num = lane.lane_number
            lane.house_id = houses[lane_num - 1]['_id'] if lane_num and lane_num <= len(houses) else None
        if lane.status is None:
            lane.status = 'completed' if lane.time_total is not None else 'pending'
    core.db.session.commit()


def _kayaking_time_from_form(minutes_raw, seconds_raw):
    """Return ``(minutes, seconds, total, status)`` or raise ValueError."""
    if minutes_raw == '' and seconds_raw == '':
        return None, None, None, 'pending'
    if _is_na(minutes_raw) or _is_na(seconds_raw):
        return None, None, None, 'dnf'
    if minutes_raw == '':
        minutes_raw = '0'
    if seconds_raw == '':
        seconds_raw = '0'
    try:
        int(minutes_raw)
        float(seconds_raw)
    except ValueError:
        raise ValueError('Minutes and seconds must be numbers, or N/A / DNF.')
    minutes, seconds, total = _track_field_time_total(minutes_raw, seconds_raw)
    return minutes, seconds, total, 'completed'


def _save_kayaking_individual_results(event_obj_id, draw_size):
    """Persist the 10/14 participant roster and times, then recalculate podiums."""
    selected = []
    for slot_no in range(1, draw_size + 1):
        house_id = (request.form.get(f'slot{slot_no}_house', '') or '').strip()
        # Male events use one participant per house, so names are not needed.
        # In the 14-player female event a house may enter twice, and a name is
        # required to tell those two participants apart.
        player_name = None
        if draw_size == 14:
            player_name = (request.form.get(f'slot{slot_no}_name', '') or '').strip() or None
        if not house_id or not _house_by_id(house_id):
            flash(f'Choose a house for participant #{slot_no}.', 'error')
            return redirect(request.url)
        selected.append((slot_no, house_id, player_name))

    house_counts = {}
    for _, house_id, _ in selected:
        house_counts[house_id] = house_counts.get(house_id, 0) + 1

    if draw_size == 10:
        duplicates = [house_id for house_id, count in house_counts.items() if count > 1]
        if duplicates:
            flash('Each house can only enter one participant in a 10-player event.', 'error')
            return redirect(request.url)

    for slot_no, house_id, player_name in selected:
        if house_counts.get(house_id, 0) > 1 and not player_name:
            house = _house_by_id(house_id)
            flash(
                f'{house["name"] if house else house_id} enters more than one participant; '
                f'add a name for participant #{slot_no}.',
                'error'
            )
            return redirect(request.url)

    parsed_times = {}
    for slot_no, _, _ in selected:
        minutes_raw = (request.form.get(f'slot{slot_no}_min', '') or '').strip()
        seconds_raw = (request.form.get(f'slot{slot_no}_sec', '') or '').strip()
        try:
            parsed_times[slot_no] = _kayaking_time_from_form(minutes_raw, seconds_raw)
        except ValueError as exc:
            flash(f'Participant #{slot_no}: {exc}', 'error')
            return redirect(request.url)

    for slot_no, house_id, player_name in selected:
        entrant = core.EventEntrant.query.filter_by(
            event_id=event_obj_id, slot_no=slot_no
        ).first()
        if entrant is None:
            entrant = core.EventEntrant(
                event_id=event_obj_id,
                slot_no=slot_no,
                house_id=house_id,
                player_name=player_name,
                status='active',
            )
            core.db.session.add(entrant)
            core.db.session.flush()
        else:
            entrant.house_id = house_id
            entrant.player_name = player_name
            entrant.status = 'active'

        result = core.KayakingResult.query.filter_by(
            event_id=event_obj_id, lane_number=slot_no
        ).first()
        if result is None:
            result = core.KayakingResult(event_id=event_obj_id, lane_number=slot_no)
            core.db.session.add(result)
        minutes, seconds, total, status = parsed_times[slot_no]
        result.entrant_id = entrant.id
        result.house_id = house_id
        result.minutes = minutes
        result.seconds = seconds
        result.time_total = total
        result.status = status

    # Persist the format so later visits cannot fall back to the legacy 12-house
    # page after the first roster save.
    _store_event_extra(event_obj_id, {
        'format': {'draw_size': draw_size, 'event_format': 'individual_timed'},
    })
    core.db.session.commit()

    results = (
        core.KayakingResult.query
        .filter_by(event_id=event_obj_id)
        .order_by(core.KayakingResult.lane_number)
        .all()
    )
    for result in results:
        result.rank = None

    completed = [row for row in results if row.time_total is not None]
    completed.sort(key=lambda row: (row.time_total, row.lane_number))
    for index, row in enumerate(completed, start=1):
        row.rank = index

    all_final = all(
        any(row.lane_number == slot_no and row.status in ('completed', 'dnf') for row in results)
        for slot_no in range(1, draw_size + 1)
    )

    event_model = core.db.session.get(core.Event, event_obj_id)
    _clear_event_final_ranking(event_model)
    core.db.session.commit()

    if all_final and len(completed) >= 3:
        ranking_map = {
            f"e{row.entrant_id}": position
            for row, position in zip(completed[:3], ('1st', '2nd', '3rd'))
            if row.entrant_id
        }
        if len(ranking_map) == 3:
            _apply_final_ranking(event_obj_id, ranking_map)

    if all_final and len(completed) >= 3:
        flash('Kayaking results saved and final podium updated!', 'success')
    elif all_final:
        flash(
            'Kayaking results saved, but fewer than 3 participants have a valid time, '
            'so no podium was awarded.',
            'info'
        )
    else:
        flash(
            'Kayaking roster and times saved. The podium will be awarded once every '
            'participant has a time or N/A.',
            'info'
        )
    return redirect(request.url)


@core.app.route('/<key>/management/kayaking/<string:event_id>/results/', methods=['GET', 'POST'])
@login_required
def management_kayaking_results(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'kayaking':
        flash('This page is only for Kayaking events', 'error')
        return redirect(url_for('management_events_list', key=key))

    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    houses = _all_houses(core.House.id)
    _ensure_kayaking_results(event_obj_id, draw_size)

    if request.method == 'POST' and draw_mode:
        return _save_kayaking_individual_results(event_obj_id, draw_size)

    if request.method == 'POST':
        for lane_num in range(1, 13):
            house_id = houses[lane_num - 1]['_id'] if lane_num <= len(houses) else None
            minutes_raw = (request.form.get(f'lane{lane_num}_min', '') or '').strip()
            seconds_raw = (request.form.get(f'lane{lane_num}_sec', '') or '').strip()

            try:
                minutes, seconds, total, status = _kayaking_time_from_form(
                    minutes_raw, seconds_raw
                )
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)

            lane = core.KayakingResult.query.filter_by(
                event_id=event_obj_id, lane_number=lane_num
            ).first()
            if lane is None:
                continue
            lane.house_id = house_id
            lane.minutes = minutes
            lane.seconds = seconds
            lane.time_total = total
            lane.status = status
        core.db.session.commit()

        flash('Kayaking results updated!', 'success')

    results = _rows_to_dicts(
        core.KayakingResult.query.filter_by(event_id=event_obj_id).order_by(core.KayakingResult.lane_number).all()
    )
    entrants = _event_entrants(event_obj_id) if draw_mode else []
    if draw_size == 10:
        # The 10-player male event has one participant per house, so it does
        # not use player names at all.
        for entrant in entrants:
            entrant['player_name'] = None
    entrant_by_slot = {entrant['slot_no']: entrant for entrant in entrants}
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    result_by_lane = {lane['lane_number']: lane for lane in results}

    slots = []
    if draw_mode:
        for slot_no in range(1, draw_size + 1):
            entrant = entrant_by_slot.get(slot_no)
            result = result_by_lane.get(slot_no) or {}
            slots.append({
                'slot': slot_no,
                'house_id': (entrant or {}).get('house_id') or result.get('house_id') or '',
                'player_name': (entrant or {}).get('player_name') or '',
                'minutes': result.get('minutes'),
                'seconds': result.get('seconds'),
                'status': result.get('status') or 'pending',
            })

    rankings = []
    for lane in results:
        if draw_mode and (
            not lane.get('entrant_id')
            or (lane.get('lane_number') or 0) > draw_size
        ):
            continue
        house = _house_by_id(lane.get('house_id')) if lane.get('house_id') else None
        lane['house_name'] = house['name'] if house else 'N/A'
        entrant = entrant_by_slot.get(lane.get('lane_number'))
        lane['participant_name'] = entrant_labels.get(
            (entrant or {}).get('_id')
        ) if entrant else None
        lane['display_name'] = lane.get('participant_name') or lane['house_name']
        if lane.get('status') == 'dnf':
            lane['time_display'] = 'N/A'
        else:
            lane['time_display'] = _format_track_time(lane.get('time_total'))
        if lane.get('time_total') is not None:
            rankings.append(lane)

    rankings.sort(key=lambda x: x['time_total'])

    if not draw_mode:
        if rankings:
            for row in core.KayakingResult.query.filter_by(event_id=event_obj_id).all():
                row.rank = None
            for idx, lane in enumerate(rankings, start=1):
                row = core.db.session.get(core.KayakingResult, lane['_id'])
                if row:
                    row.rank = idx
            core.db.session.commit()
            if len(rankings) >= 3:
                _apply_house_winners(event_obj_id, rankings[0]['house_id'], rankings[1]['house_id'], rankings[2]['house_id'])

    return render_template('management_kayaking_results.html',
                         key=key,
                         event=event,
                         houses=houses,
                         draw_mode=draw_mode,
                         draw_size=draw_size,
                         slots=slots,
                         results=results,
                         rankings=rankings)

# ============= Football (House-Based) =============
def _football_penalties(match):
    extra = match.get('extra')
    if not isinstance(extra, dict):
        return None, None
    return extra.get('penalty1'), extra.get('penalty2')


def _football_parse_score(raw, default=None):
    raw = (raw or '').strip()
    if raw == '':
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError('Scores must be whole numbers.')
    if value < 0:
        raise ValueError('Scores cannot be negative.')
    return value


def _football_set_penalties(row, penalty1, penalty2):
    extra = dict(row.extra) if isinstance(row.extra, dict) else {}
    if penalty1 is None or penalty2 is None:
        extra.pop('penalty1', None)
        extra.pop('penalty2', None)
    else:
        extra['penalty1'] = penalty1
        extra['penalty2'] = penalty2
    row.extra = extra or None


def _clear_event_final_ranking(event_model):
    """Invalidate a stored manual final ranking after results change."""
    if not event_model:
        return
    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra.pop('final_ranking', None)
    extra.pop('chess_final_ranking', None)
    event_model.extra = extra or None
    event_model.manual_1st_player_id = None
    event_model.manual_2nd_player_id = None
    event_model.manual_3rd_player_id = None
    event_model.status = 0
    if getattr(event_model, 'id', None):
        core.EventPlacement.query.filter_by(event_id=event_model.id).delete()


def _reverse_podium_points(event_obj_id):
    """Clear a completed event's podium; rankings recompute from events."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return
    _clear_event_final_ranking(event_model)


def _football_reset_later_rounds(event_obj_id, from_round):
    """Delete rounds after ``from_round`` and clear their podium points."""
    if from_round <= 2:
        core.FootballRound3Match.query.filter_by(event_id=event_obj_id).delete()
    if from_round <= 1:
        core.FootballRound2Match.query.filter_by(event_id=event_obj_id).delete()
    _reverse_podium_points(event_obj_id)
    core.db.session.commit()


def _generate_football_round2(event_obj_id):
    """Pair the six Round 1 winners: 1v2, 3v4, 5v6."""
    round1 = _rows_to_dicts(
        core.FootballRound1Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound1Match.match_number).all()
    )
    winners = [m.get('winner_id') for m in round1 if m.get('winner_id')]
    if len(winners) != 6:
        return False
    if core.FootballRound2Match.query.filter_by(event_id=event_obj_id).count() != 0:
        return False
    for index in range(0, 6, 2):
        house1 = _house_by_id(winners[index])
        house2 = _house_by_id(winners[index + 1])
        row = core.FootballRound2Match()
        _apply_fields(row, {
            'event_id': event_obj_id,
            'round': 2,
            'match_number': index // 2 + 1,
            'house1_id': winners[index],
            'house2_id': winners[index + 1],
            'house1_name': house1['name'] if house1 else 'N/A',
            'house2_name': house2['name'] if house2 else 'N/A',
            'score1': None,
            'score2': None,
            'winner_id': None,
            'status': 'scheduled'
        })
        core.db.session.add(row)
    core.db.session.commit()
    return True


def _generate_football_round3(event_obj_id):
    round2 = _rows_to_dicts(
        core.FootballRound2Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound2Match.match_number).all()
    )
    winners = []
    for m in round2:
        if m.get('winner_id') and m['winner_id'] not in winners:
            winners.append(m['winner_id'])
    if len(winners) != 3:
        return False
    if core.FootballRound3Match.query.filter_by(event_id=event_obj_id).count() != 0:
        return False
    for idx, (a, b) in enumerate([(0, 1), (0, 2), (1, 2)], start=1):
        house1 = _house_by_id(winners[a])
        house2 = _house_by_id(winners[b])
        row = core.FootballRound3Match()
        _apply_fields(row, {
            'event_id': event_obj_id,
            'round': 3,
            'match_number': idx,
            'house1_id': winners[a],
            'house2_id': winners[b],
            'house1_name': house1['name'] if house1 else 'N/A',
            'house2_name': house2['name'] if house2 else 'N/A',
            'score1': None,
            'score2': None,
            'winner_id': None,
            'status': 'scheduled'
        })
        core.db.session.add(row)
    core.db.session.commit()
    return True


def _football_standings(round3_matches):
    standings = {}
    for m in round3_matches:
        h1 = m.get('house1_id')
        h2 = m.get('house2_id')
        if not h1 or not h2:
            continue
        for h in [h1, h2]:
            if h not in standings:
                standings[h] = {
                    'house_id': h,
                    'points': 0,
                    'wins': 0,
                    'draws': 0,
                    'losses': 0,
                    'diff': 0,
                    'points_for': 0
                }

        if m.get('score1') is None or m.get('score2') is None:
            continue
        s1 = int(m.get('score1'))
        s2 = int(m.get('score2'))
        standings[h1]['points_for'] += s1
        standings[h2]['points_for'] += s2
        standings[h1]['diff'] += s1 - s2
        standings[h2]['diff'] += s2 - s1
        # Rulebook Round 3: win 3, draw 1, loss 0, ranked by points.
        if s1 > s2:
            standings[h1]['points'] += 3
            standings[h1]['wins'] += 1
            standings[h2]['losses'] += 1
        elif s2 > s1:
            standings[h2]['points'] += 3
            standings[h2]['wins'] += 1
            standings[h1]['losses'] += 1
        else:
            standings[h1]['points'] += 1
            standings[h2]['points'] += 1
            standings[h1]['draws'] += 1
            standings[h2]['draws'] += 1

    ranked = list(standings.values())
    for row in ranked:
        house = _house_by_id(row['house_id'])
        row['house_name'] = house['name'] if house else row['house_id']
    ranked.sort(key=lambda x: (-x['points'], -x['diff'], -x['points_for'], x['house_name']))
    return ranked


def _football_decide(row, score1, score2, penalty1, penalty2, allow_draw=False):
    """Return (winner_id, penalty1, penalty2) for one football match."""
    if score1 > score2:
        return row.house1_id, None, None
    if score2 > score1:
        return row.house2_id, None, None
    if allow_draw:
        return None, None, None
    if penalty1 is None or penalty2 is None:
        raise ValueError('A tied knockout match needs a penalty shootout score.')
    if penalty1 == penalty2:
        raise ValueError('Penalty shootout scores cannot be tied.')
    if penalty1 > 99 or penalty2 > 99:
        raise ValueError('Penalty shootout scores must be between 0 and 99.')
    winner = row.house1_id if penalty1 > penalty2 else row.house2_id
    return winner, penalty1, penalty2


@core.app.route('/<key>/management/football/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_football_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.id)
    matches = _rows_to_dicts(
        core.FootballRound1Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound1Match.match_number).all()
    )

    if request.method == 'POST':
        if not matches:
            used = []
            created = []
            for i in range(1, 7):
                house1_id = (request.form.get(f'match{i}_house1') or '').strip()
                house2_id = (request.form.get(f'match{i}_house2') or '').strip()
                if not house1_id or not house2_id:
                    flash(f'Match {i}: select both houses.', 'error')
                    return redirect(request.url)
                used.extend([house1_id, house2_id])
                created.append((i, house1_id, house2_id))
            if len(set(used)) != 12:
                flash('Each of the 12 houses must appear exactly once in Round 1.', 'error')
                return redirect(request.url)
            for i, house1_id, house2_id in created:
                house1 = _house_by_id(house1_id)
                house2 = _house_by_id(house2_id)
                row = core.FootballRound1Match()
                _apply_fields(row, {
                    'event_id': event_obj_id,
                    'round': 1,
                    'match_number': i,
                    'house1_id': house1_id,
                    'house2_id': house2_id,
                    'house1_name': house1['name'] if house1 else 'N/A',
                    'house2_name': house2['name'] if house2 else 'N/A',
                    'score1': None,
                    'score2': None,
                    'winner_id': None,
                    'status': 'scheduled'
                })
                core.db.session.add(row)
            core.db.session.commit()
            flash('Round 1 matchups saved!', 'success')
            return redirect(url_for('management_football_round1', key=key, event_id=event_id))

        parsed = []
        for m in matches:
            match_id = str(m['_id'])
            raw1 = (request.form.get(f'score1_{match_id}', '') or '').strip()
            raw2 = (request.form.get(f'score2_{match_id}', '') or '').strip()
            # A completely untouched match stays pending; a blank box counts as 0.
            if raw1 == '' and raw2 == '':
                continue
            try:
                score1 = _football_parse_score(raw1, default=0)
                score2 = _football_parse_score(raw2, default=0)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)
            penalty1 = penalty2 = None
            if score1 == score2:
                pen_raw1 = (request.form.get(f'pen1_{match_id}', '') or '').strip()
                pen_raw2 = (request.form.get(f'pen2_{match_id}', '') or '').strip()
                if pen_raw1 != '' or pen_raw2 != '':
                    try:
                        penalty1 = _football_parse_score(pen_raw1, default=0)
                        penalty2 = _football_parse_score(pen_raw2, default=0)
                    except ValueError as exc:
                        flash(str(exc), 'error')
                        return redirect(request.url)
            parsed.append((m, score1, score2, penalty1, penalty2))

        for m, score1, score2, penalty1, penalty2 in parsed:
            row = core.db.session.get(core.FootballRound1Match, int(m['_id']))
            if row is None:
                continue
            try:
                winner_id, penalty1, penalty2 = _football_decide(
                    row, score1, score2, penalty1, penalty2
                )
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            row.score1 = score1
            row.score2 = score2
            row.winner_id = winner_id
            row.status = 'completed'
            _football_set_penalties(row, penalty1, penalty2)
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        if request.form.get('rebuild_later') and core.FootballRound2Match.query.filter_by(
                event_id=event_obj_id).count() > 0:
            _football_reset_later_rounds(event_obj_id, 1)
            flash('Round 2/3 cleared. They will be regenerated from the new results.', 'info')

        matches = _rows_to_dicts(
            core.FootballRound1Match.query.filter_by(event_id=event_obj_id)
            .order_by(core.FootballRound1Match.match_number).all()
        )
        if len(matches) == 6 and all(m.get('winner_id') for m in matches):
            if _generate_football_round2(event_obj_id):
                flash('Round 1 completed! Round 2 generated.', 'success')
                return redirect(url_for('management_football_round2', key=key, event_id=event_id))

        flash('Round 1 scores updated!', 'success')
        return redirect(url_for('management_football_round1', key=key, event_id=event_id))

    for m in matches:
        house1 = _house_by_id(m.get('house1_id')) if m.get('house1_id') else None
        house2 = _house_by_id(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = house1['name'] if house1 else 'N/A'
        m['house2_name'] = house2['name'] if house2 else 'N/A'
        m['penalty1'], m['penalty2'] = _football_penalties(m)

    return render_template('management_football_round1.html',
                           key=key,
                           event=event,
                           houses=houses,
                           matches=matches,
                           has_later_rounds=core.FootballRound2Match.query.filter_by(
                               event_id=event_obj_id).count() > 0)


@core.app.route('/<key>/management/football/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_football_round2(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.FootballRound2Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound2Match.match_number).all()
    )

    if request.method == 'POST':
        parsed = []
        for m in matches:
            match_id = str(m['_id'])
            raw1 = (request.form.get(f'score1_{match_id}', '') or '').strip()
            raw2 = (request.form.get(f'score2_{match_id}', '') or '').strip()
            # A completely untouched match stays pending; a blank box counts as 0.
            if raw1 == '' and raw2 == '':
                continue
            try:
                score1 = _football_parse_score(raw1, default=0)
                score2 = _football_parse_score(raw2, default=0)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)
            penalty1 = penalty2 = None
            if score1 == score2:
                pen_raw1 = (request.form.get(f'pen1_{match_id}', '') or '').strip()
                pen_raw2 = (request.form.get(f'pen2_{match_id}', '') or '').strip()
                if pen_raw1 != '' or pen_raw2 != '':
                    try:
                        penalty1 = _football_parse_score(pen_raw1, default=0)
                        penalty2 = _football_parse_score(pen_raw2, default=0)
                    except ValueError as exc:
                        flash(str(exc), 'error')
                        return redirect(request.url)
            parsed.append((m, score1, score2, penalty1, penalty2))

        for m, score1, score2, penalty1, penalty2 in parsed:
            row = core.db.session.get(core.FootballRound2Match, int(m['_id']))
            if row is None:
                continue
            try:
                winner_id, penalty1, penalty2 = _football_decide(
                    row, score1, score2, penalty1, penalty2
                )
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            row.score1 = score1
            row.score2 = score2
            row.winner_id = winner_id
            row.status = 'completed'
            _football_set_penalties(row, penalty1, penalty2)
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        if request.form.get('rebuild_later') and core.FootballRound3Match.query.filter_by(
                event_id=event_obj_id).count() > 0:
            _football_reset_later_rounds(event_obj_id, 2)
            flash('Round 3 cleared. It will be regenerated from the new results.', 'info')

        matches = _rows_to_dicts(
            core.FootballRound2Match.query.filter_by(event_id=event_obj_id)
            .order_by(core.FootballRound2Match.match_number).all()
        )
        if len(matches) == 3 and all(m.get('winner_id') for m in matches):
            if _generate_football_round3(event_obj_id):
                flash('Round 2 completed! Round 3 generated.', 'success')
                return redirect(url_for('management_football_round3', key=key, event_id=event_id))

        flash('Round 2 scores updated!', 'success')
        return redirect(url_for('management_football_round2', key=key, event_id=event_id))

    for m in matches:
        house1 = _house_by_id(m.get('house1_id')) if m.get('house1_id') else None
        house2 = _house_by_id(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = house1['name'] if house1 else 'N/A'
        m['house2_name'] = house2['name'] if house2 else 'N/A'
        m['penalty1'], m['penalty2'] = _football_penalties(m)

    return render_template('management_football_round2.html',
                           key=key,
                           event=event,
                           matches=matches,
                           has_later_rounds=core.FootballRound3Match.query.filter_by(
                               event_id=event_obj_id).count() > 0)


@core.app.route('/<key>/management/football/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_football_round3(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'football':
        flash('This page is only for Football events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.FootballRound3Match.query.filter_by(event_id=event_obj_id)
        .order_by(core.FootballRound3Match.match_number).all()
    )

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            standings_for_form = _football_standings(matches)
            valid_ids = [row['house_id'] for row in standings_for_form]
            ranking_map = _parse_final_ranking_form(request.form, valid_ids)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_football_round3', key=key, event_id=event_id))

        parsed = []
        for m in matches:
            match_id = str(m['_id'])
            raw1 = (request.form.get(f'score1_{match_id}', '') or '').strip()
            raw2 = (request.form.get(f'score2_{match_id}', '') or '').strip()
            # A completely untouched match stays pending; a blank box counts as 0.
            if raw1 == '' and raw2 == '':
                continue
            try:
                score1 = _football_parse_score(raw1, default=0)
                score2 = _football_parse_score(raw2, default=0)
            except ValueError as exc:
                flash(str(exc), 'error')
                return redirect(request.url)
            parsed.append((m, score1, score2))

        for m, score1, score2 in parsed:
            row = core.db.session.get(core.FootballRound3Match, int(m['_id']))
            if row is None:
                continue
            row.score1 = score1
            row.score2 = score2
            row.winner_id = None
            if score1 > score2:
                row.winner_id = row.house1_id
            elif score2 > score1:
                row.winner_id = row.house2_id
            row.status = 'completed'
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        matches = _rows_to_dicts(
            core.FootballRound3Match.query.filter_by(event_id=event_obj_id)
            .order_by(core.FootballRound3Match.match_number).all()
        )
        standings = _football_standings(matches)
        if len(standings) >= 3 and all(m.get('score1') is not None and m.get('score2') is not None
                                       for m in matches):
            if _football_has_ranking_tie(standings):
                flash('Round 3 complete. Some Houses are tied; please choose the final ranking manually.', 'info')
            else:
                auto_map = {
                    standings[0]['house_id']: '1st',
                    standings[1]['house_id']: '2nd',
                    standings[2]['house_id']: '3rd',
                }
                _apply_final_ranking(event_obj_id, auto_map)
                flash('Round 3 completed! Final ranking and House points updated.', 'success')
        else:
            flash('Round 3 scores updated!', 'success')
        return redirect(url_for('management_football_round3', key=key, event_id=event_id))

    for m in matches:
        house1 = _house_by_id(m.get('house1_id')) if m.get('house1_id') else None
        house2 = _house_by_id(m.get('house2_id')) if m.get('house2_id') else None
        m['house1_name'] = house1['name'] if house1 else 'N/A'
        m['house2_name'] = house2['name'] if house2 else 'N/A'

    standings = _football_standings(matches)
    all_completed = (
        len(matches) >= 3
        and all(m.get('score1') is not None and m.get('score2') is not None for m in matches)
    )
    has_tie = (
        all_completed
        and len(standings) >= 3
        and _football_has_ranking_tie(standings)
    )
    saved_ranking = _final_ranking_map_from_event(event)

    # Unique standings are applied automatically; ties wait for a manual choice.
    if all_completed and len(standings) >= 3 and not has_tie:
        auto_map = {
            standings[0]['house_id']: '1st',
            standings[1]['house_id']: '2nd',
            standings[2]['house_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_football_round3.html',
                           key=key,
                           event=event,
                           matches=matches,
                           standings=standings,
                           manual_has_tie=has_tie,
                           manual_finalists=standings,
                           manual_saved_ranking=saved_ranking)

# ============= Edit event =============
@core.app.route('/<key>/management/matches/edit/<string:event_id>/', methods=['GET', 'POST'])
@login_required
def edit_match(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    event = _event_by_id(event_id) if event_obj_id is not None else None

    if not event:
        flash('Match not found!', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        if 'delete' in request.form:
            # Chess may have equal ranks, so reverse points from the saved rank map.
            event_model = core.db.session.get(core.Event, event_obj_id)

            # Chess boards are linked through chess_matches, so delete the children first.
            chess_match_ids = [
                match.id
                for match in core.ChessMatch.query.filter_by(event_id=event_obj_id).all()
            ]
            if chess_match_ids:
                core.ChessBoard.query.filter(
                    core.ChessBoard.match_id.in_(chess_match_ids)
                ).delete(synchronize_session=False)

            related_models = [
                core.GeneralMatch, core.ChessMatch,
                core.ArcheryDartsQualifying, core.ArcheryDartsFinal,
                core.TrackFieldHeat, core.TrackFieldFinal, core.TrackFieldLongJump,
                core.SwimmingHeat, core.SwimmingFinal, core.KayakingResult,
                core.EatingRound, core.FootballRound1Match, core.FootballRound2Match,
                core.FootballRound3Match
            ]
            for model in related_models:
                model.query.filter_by(event_id=event_obj_id).delete()

            # Draw slots and placements hold foreign keys to the event (and
            # placements also point at entrants), so they must go first.
            core.EventPlacement.query.filter_by(event_id=event_obj_id).delete()
            core.EventEntrant.query.filter_by(event_id=event_obj_id).delete()

            if event_model:
                core.db.session.delete(event_model)
            core.db.session.commit()

            flash('Event deleted successfully!', 'success')
            return redirect(url_for('management_events_list', key=key))

        name = request.form.get('name', '').strip()
        start_time_raw = request.form.get('start_time', '').strip()
        end_time_raw = request.form.get('end_time', '').strip()
        status = request.form.get('status')
        category = request.form.get('category')
        if event.get('event_type') == 'archery_darts' and event.get('archery_darts_type') == 'archery':
            category = 'Team'
        gender = request.form.get('gender') or 'Mixed'
        if gender not in ('Male', 'Female', 'Mixed'):
            gender = 'Mixed'
        location = request.form.get('location', 'TBD').strip()

        if not all([name, start_time_raw, end_time_raw, status, category]):
            flash('Please fill in all required fields', 'error')
            return redirect(request.url)

        event_model = core.db.session.get(core.Event, event_obj_id)
        event_model.name = name
        event_model.start_time = _parse_form_datetime(start_time_raw)
        event_model.end_time = _parse_form_datetime(end_time_raw)
        event_model.status = int(status)
        event_model.category = category
        event_model.gender = gender
        event_model.location = location

        # Individual draws follow the gender (male 10 / female 14). Re-derive the
        # bracket size while the event has no fixtures; once fixtures exist, keep
        # the current size so a live bracket is never switched underneath.
        if event_model.event_type == 'general':
            draw_sport = event_model.general_type in DRAW_GENERAL_TYPES
            has_matches = core.GeneralMatch.query.filter_by(event_id=event_obj_id).count() > 0
            extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
            fmt = extra.get('format') if isinstance(extra.get('format'), dict) else {}
            wanted = DRAW_SIZE_BY_GENDER.get(gender, DRAW_SIZE_FALLBACK)
            if draw_sport and not has_matches:
                extra['format'] = {'draw_size': wanted, 'bye_rule': fmt.get('bye_rule', 'points_diff')}
                event_model.extra = extra
            elif draw_sport and has_matches and fmt.get('draw_size') and fmt['draw_size'] != wanted:
                flash(
                    f'Draw stays at {fmt["draw_size"]} players because fixtures already exist. '
                    f'Clear Round 1 first if it should be rebuilt as a {wanted}-player draw.',
                    'info'
                )
            elif not draw_sport and not has_matches and 'format' in extra:
                extra.pop('format', None)
                event_model.extra = extra or None

        # Kayaking uses the same gender split but has no bracket fixtures: its
        # "fixtures" are timed result rows. The size may follow the gender as
        # long as no time (and no existing podium) has been recorded.
        elif event_model.event_type == 'kayaking':
            extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
            fmt = extra.get('format') if isinstance(extra.get('format'), dict) else {}
            wanted = DRAW_SIZE_BY_GENDER.get(gender)
            has_times = core.KayakingResult.query.filter(
                core.KayakingResult.event_id == event_obj_id,
                core.KayakingResult.time_total.isnot(None),
            ).count() > 0
            has_placements = core.EventPlacement.query.filter_by(
                event_id=event_obj_id
            ).count() > 0
            if wanted and not (has_times or has_placements):
                extra['format'] = {
                    'draw_size': wanted,
                    'event_format': 'individual_timed',
                }
                event_model.extra = extra
            elif (has_times or has_placements) and fmt.get('draw_size') \
                    and wanted and fmt['draw_size'] != wanted:
                flash(
                    f'Kayaking stays at {fmt["draw_size"]} participants because results '
                    f'already exist. Clear the results first if it should become a '
                    f'{wanted}-participant event.',
                    'info'
                )

        # Individual track & field / swimming follow the same gender split.
        # Their "fixtures" are timed lanes (or long-jump rows), so the 10/14
        # layout may be rebuilt only while nothing has been recorded.
        elif event_model.event_type in ('track_field', 'swimming', 'swimming_relay'):
            extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
            fmt = extra.get('format') if isinstance(extra.get('format'), dict) else {}
            swimming_type = extra.get('swimming_type')
            is_relay = (
                event_model.event_type == 'swimming_relay'
                or (event_model.event_type == 'swimming' and swimming_type == 'relay')
            )
            if is_relay:
                event_model.gender = 'Mixed'
                extra.pop('format', None)
                event_model.extra = extra or None
            else:
                wanted = formats.timed_draw_size({
                    'event_type': event_model.event_type,
                    'gender': gender,
                    'swimming_type': swimming_type,
                })
                has_results = _timed_event_has_results(
                    {
                        'event_type': event_model.event_type,
                        'track_field_type': event_model.track_field_type,
                    },
                    event_obj_id,
                )
                if wanted and not has_results:
                    extra['format'] = {
                        'draw_size': wanted,
                        'event_format': (
                            'track_field'
                            if event_model.event_type == 'track_field'
                            else 'swimming_individual'
                        ),
                    }
                    event_model.extra = extra
                    # Empty placeholder rows would keep the old 12-house layout;
                    # drop them so the next page renders the 10/14 draw. Result
                    # rows reference the draw slots, so they go before entrants.
                    core.EventPlacement.query.filter_by(event_id=event_obj_id).delete()
                    if event_model.event_type == 'track_field':
                        core.TrackFieldHeat.query.filter_by(event_id=event_obj_id).delete()
                        core.TrackFieldFinal.query.filter_by(event_id=event_obj_id).delete()
                        core.TrackFieldLongJump.query.filter_by(event_id=event_obj_id).delete()
                    else:
                        core.SwimmingHeat.query.filter_by(event_id=event_obj_id).delete()
                        core.SwimmingFinal.query.filter_by(event_id=event_obj_id).delete()
                    core.EventEntrant.query.filter_by(event_id=event_obj_id).delete()
                elif wanted and has_results and fmt.get('draw_size') \
                        and fmt['draw_size'] != wanted:
                    # Keep the recorded layout and its gender label consistent.
                    event_model.gender = 'Male' if fmt['draw_size'] == 10 else 'Female'
                    flash(
                        f'Layout stays at {fmt["draw_size"]} participants because results '
                        f'already exist. Clear the results first if it should become a '
                        f'{wanted}-participant event.',
                        'info'
                    )

        core.db.session.commit()
        flash('Match updated successfully!', 'success')
        return redirect(url_for('management_events_list', key=key))

    if event.get('start_time'):
        event['start_time_display'] = _format_form_datetime(event['start_time'])
    if event.get('end_time'):
        event['end_time_display'] = _format_form_datetime(event['end_time'])

    return render_template('edit_match.html', event=event, key=key)


# ============= Emergency repair route =============
@core.app.route('/<key>/management/fix-event-type/<string:event_id>/')
@login_required
def fix_event_type(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Error: invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))
    try:
        event = core.db.session.get(core.Event, event_obj_id)
        if event is None:
            flash('Event not found', 'error')
            return redirect(url_for('management_events_list', key=key))
        changed = (
            event.event_type != 'archery_darts'
            or event.archery_darts_type != 'archery'
            or event.name != 'Archery & Darts (Archery)'
            or event.category != 'Team'
        )
        event.event_type = 'archery_darts'
        event.archery_darts_type = 'archery'
        event.name = 'Archery & Darts (Archery)'
        event.category = 'Team'
        core.db.session.commit()
        flash('鉁?Event fixed to Archery & Darts (Archery)!' if changed else 'No changes needed',
              'success' if changed else 'info')
        return redirect(url_for('management_events_list', key=key))
    except Exception as e:
        core.db.session.rollback()
        flash(f'Error: {str(e)}', 'error')
        return redirect(url_for('management_events_list', key=key))

# ============= Winner submission =============
@core.app.route('/<key>/management/matches/all/<string:event_id>/win/', methods=['GET', 'POST'])
@login_required
def management_save_winner(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid match ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') == 'eating':
        flash('Food eating winners are calculated automatically from the final rankings upload.', 'info')
        return redirect(url_for('management_eating_rankings', key=key, event_id=event_id))

    if request.method == 'POST':
        first = request.form.get('first_place', '')
        second = request.form.get('second_place', '')
        third = request.form.get('third_place', '')

        if not all([first, second, third]):
            flash('Please fill in all three places', 'error')
            return redirect(request.url)

        p1 = _player_by_name(first)
        p2 = _player_by_name(second)
        p3 = _player_by_name(third)

        if p1 and p2 and p3:
            event_model = core.db.session.get(core.Event, event_obj_id)
            event_model.manual_1st_player_id = p1['_id']
            event_model.manual_2nd_player_id = p2['_id']
            event_model.manual_3rd_player_id = p3['_id']
            event_model.status = 2

            core.db.session.commit()
            flash('Winners updated!', 'success')
        else:
            missing = []
            if not p1: missing.append(first)
            if not p2: missing.append(second)
            if not p3: missing.append(third)
            flash(f'Players not found: {", ".join(missing)}', 'error')

        return redirect(url_for('management_events_list', key=key))

    return render_template('management_commit_winner.html', key=key, event=event)

# ============= House rankings =============
@core.app.route('/<key>/management/house_rankings/', methods=['GET', 'POST'])
@login_required
def house_rankings(key):
    if request.method == 'POST':
        house_id = request.form['house_id']
        points = request.form.get('participation_points', '0')
        try:
            points = int(points) if points.strip() else 0
        except:
            points = 0

        house = core.db.session.get(core.House, house_id)
        if house:
            house.participation_points = points
            core.db.session.commit()
        flash('Participation points updated!', 'success')
        return redirect(url_for('house_rankings', key=key))

    houses = _all_houses(core.House.id)
    final_day_released = is_final_day_released()

    if final_day_released:
        public_status = "Public view: full totals (Day 1鈥? + participation)."
    else:
        public_status = "Public view: Day 1鈥? competition points only (participation hidden)."

    ranked_houses = _build_house_points_breakdown()
    breakdown_map = {row['_id']: row for row in ranked_houses}
    for h in houses:
        row = breakdown_map.get(h['_id'])
        if not row:
            continue
        h['points'] = row['competition_points']
        h['total_points'] = row['total_points']
        h['participation_points'] = row['participation_points']
    houses.sort(key=lambda x: (-x['total_points'], x['_id']))

    return render_template('management_house_rankings.html', key=key, houses=houses, public_status=public_status)


@core.app.route('/<key>/management/house-points-breakdown/')
@login_required
def management_house_points_breakdown(key):
    houses = _build_house_points_breakdown()
    grand_total = sum(h['total_points'] for h in houses)
    competition_total = sum(h['competition_points'] for h in houses)
    participation_total = sum(h['participation_points'] for h in houses)

    return render_template(
        'management_house_points_breakdown.html',
        key=key,
        houses=houses,
        grand_total=grand_total,
        competition_total=competition_total,
        participation_total=participation_total
    )

# ============= Release-time settings =============
def _save_setting(key, value):
    """Insert or update a key/value row in the settings table (caller commits)."""
    setting = core.db.session.get(core.Setting, key)
    if setting is None:
        core.db.session.add(core.Setting(key=key, value=value))
    else:
        setting.value = value


@core.app.route('/<key>/management/release-time/', methods=['GET', 'POST'])
@login_required
def management_release_time(key):
    if request.method == 'POST':
        new_time = request.form['release_time'].replace('T', ' ') + ':00'
        start_date_raw = (request.form.get('event_start_date') or '').strip()
        start_time_raw = (request.form.get('event_start_time') or '').strip()

        try:
            parsed_release = datetime.strptime(new_time, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            flash('Invalid release date/time; expected YYYY-MM-DD HH:MM.', 'error')
            return redirect(url_for('management_release_time', key=key))

        parsed_start = None
        if start_date_raw:
            try:
                parsed_start = datetime.strptime(start_date_raw, '%Y-%m-%d')
            except ValueError:
                flash('Invalid Day 1 date; expected YYYY-MM-DD.', 'error')
                return redirect(url_for('management_release_time', key=key))

        parsed_start_time = '15:00'
        if start_time_raw:
            try:
                datetime.strptime(start_time_raw, '%H:%M')
            except ValueError:
                flash('Invalid opening time; expected HH:MM.', 'error')
                return redirect(url_for('management_release_time', key=key))
            parsed_start_time = start_time_raw

        core.RELEASE_TIME = parsed_release
        _save_setting('release_time', parsed_release.strftime('%Y-%m-%d %H:%M:%S'))
        _save_setting('event_start_time', parsed_start_time)
        if parsed_start is not None:
            _save_setting('event_start_date', parsed_start.strftime('%Y-%m-%d'))
        else:
            # An empty Day 1 field clears the override and restores the built-in default.
            existing = core.db.session.get(core.Setting, 'event_start_date')
            if existing is not None:
                core.db.session.delete(existing)
        core.db.session.commit()

        # Do not mutate core.EVENT_DATES: it is the built-in fallback used by get_event_dates().
        clear_event_schedule_cache()
        flash('Schedule settings updated!', 'success')
        return redirect(url_for('management_release_time', key=key))

    release_time = get_release_time()
    start_time = get_event_start_time()
    schedule = get_event_dates()
    return render_template('management_release_time.html',
                         key=key,
                         current_time=release_time.strftime('%Y-%m-%d %H:%M:%S'),
                         now=china_now(),
                         release_time=release_time,
                         start_date=schedule['day1'],
                         start_time=start_time,
                         final_day=schedule['day6'],
                         schedule=schedule,
                         start_from_setting=get_configured_start_date() is not None)

# ============= House-Based Winners Helper =============
FINAL_RANKING_KEY = 'final_ranking'
FINAL_POSITION_ORDER = ('1st', '2nd', '3rd')
FINAL_POSITIONS = {'1': '1st', '2': '2nd', '3': '3rd'}


def _final_ranking_map_from_event(event):
    """Return the final ranking as ``{house_id: '1st'}``.

    Placements win over the legacy ``extra['final_ranking']`` map, so pages that
    only need a house order keep working for draw events too. A house with two
    podium places is represented by its best position here; use
    :func:`helpers.event_placements` for point calculation.
    """
    if not isinstance(event, dict):
        return {}
    return {
        house_id: position
        for house_id, position in event_placement_map(event).items()
        if position in FINAL_POSITION_ORDER
    }


def _ranking_key_for_placement(row):
    entrant_id = row.get('entrant_id')
    if entrant_id:
        return f"e{entrant_id}"
    return row.get('house_id')


def _placement_keys_map(event):
    """Return ``{key: position}`` keyed by draw slot (``e<id>``) or house id."""
    positions = {}
    for row in event_placements(event):
        key = _ranking_key_for_placement(row)
        if key and row.get('position'):
            positions[key] = row['position']
    return positions


def _parse_final_ranking_form(form, valid_keys):
    """Read rank_<key> fields; equal ranks are allowed. Returns None when incomplete."""
    ranking_map = {}
    for key in valid_keys:
        raw_rank = (form.get(f'rank_{key}') or '').strip()
        if raw_rank not in FINAL_POSITIONS:
            return None
        ranking_map[key] = FINAL_POSITIONS[raw_rank]
    return ranking_map


def _apply_final_ranking(event_obj_id, ranking_map):
    """Store a manual final ranking; House points are derived from the placements.

    Keys are draw slots (``e<entrant id>``) for individual draws and house ids
    for every legacy event. One house may hold two placements, which is why the
    ranking is written to ``event_placements`` instead of a ``house -> rank`` map.
    """
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model or not ranking_map:
        return False

    entrants = _event_entrants(event_obj_id)
    labels = _entrant_labels(entrants) if entrants else {}

    core.EventPlacement.query.filter_by(event_id=event_obj_id).delete()

    house_map = {}
    ordered_house_ids = []
    for key, position in ranking_map.items():
        entrant_id = None
        house_id = key
        label = None
        if isinstance(key, str) and key.startswith('e'):
            entrant = _entrant_by_id(key[1:])
            if not entrant or entrant.get('event_id') != event_obj_id:
                continue
            entrant_id = entrant['_id']
            house_id = entrant['house_id']
            label = labels.get(entrant_id)
        if not house_id:
            continue
        core.db.session.add(core.EventPlacement(
            event_id=event_obj_id,
            position=position,
            entrant_id=entrant_id,
            house_id=house_id,
            label=label,
        ))
        ordered_house_ids.append((position, house_id))
        # Legacy consumers read a house map; keep the best position per house.
        current = house_map.get(house_id)
        if current is None or FINAL_POSITION_ORDER.index(position) < FINAL_POSITION_ORDER.index(current):
            house_map[house_id] = position

    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra[FINAL_RANKING_KEY] = house_map
    event_model.extra = extra
    event_model.status = 2

    # Legacy podium columns drive the event-list winner label and the public
    # "scored events" filter. Equal ranks may leave one or two columns empty.
    for position, column in (
        ('1st', 'manual_1st_player_id'),
        ('2nd', 'manual_2nd_player_id'),
        ('3rd', 'manual_3rd_player_id'),
    ):
        house_id = next(
            (house for pos, house in ordered_house_ids if pos == position),
            None
        )
        player = _player_by_house(house_id) if house_id else None
        setattr(event_model, column, player['_id'] if player else None)

    core.db.session.commit()
    return True


def _adjacent_ranking_keys_tie(keys):
    return any(
        keys[index] == keys[index + 1]
        for index in range(len(keys) - 1)
    )


def _general_rank_key(row, general_type):
    """Stats that decide a general-event round-robin rank, excluding the name fallback."""
    if general_type == 'dodgeball':
        return (row.get('wins', 0), row.get('survivors', 0))
    if general_type == 'badminton':
        return (row.get('wins', 0), row.get('points_for', 0))
    return (row.get('wins', 0), row.get('diff', 0), row.get('points_for', 0))


def _general_has_ranking_tie(standings, general_type):
    keys = [_general_rank_key(row, general_type) for row in standings]
    return _adjacent_ranking_keys_tie(keys)


def _football_has_ranking_tie(standings):
    keys = [
        (row.get('points', 0), row.get('diff', 0), row.get('points_for', 0))
        for row in standings
    ]
    return _adjacent_ranking_keys_tie(keys)


def _long_jump_candidates(ranked):
    """Top-three candidates, including anyone tied with the third-best distance."""
    if len(ranked) <= 3:
        candidates = list(ranked)
    else:
        third_best = ranked[2].get('best')
        candidates = [
            row for row in ranked
            if row.get('best') is not None and row.get('best') >= third_best
        ]
    for row in candidates:
        row['key'] = (
            f"e{row['entrant_id']}" if row.get('entrant_id')
            else row.get('house_id')
        )
        row['house_name'] = row.get('display_name') or row.get('house_name')
    return candidates


def _long_jump_has_ranking_tie(ranked):
    if len(ranked) < 3:
        return False
    top_three = ranked[:3]
    if len({row.get('best') for row in top_three}) < len(top_three):
        return True
    return len(ranked) > 3 and ranked[2].get('best') == ranked[3].get('best')


def _long_jump_results_and_ranked(event_obj_id):
    results = _rows_to_dicts(
        core.TrackFieldLongJump.query.filter_by(event_id=event_obj_id)
        .order_by(
            core.TrackFieldLongJump.entrant_id,
            core.TrackFieldLongJump.id,
            core.TrackFieldLongJump.house_id,
        ).all()
    )
    entrants = _event_entrants(event_obj_id)
    labels = _entrant_labels(entrants) if entrants else {}
    player_names = {entrant['_id']: entrant.get('player_name') for entrant in entrants}
    for row in results:
        house = _house_by_id(row.get('house_id'))
        house_name = house['name'] if house else row.get('house_id')
        row['house_name'] = house_name
        row['label'] = labels.get(row.get('entrant_id'), house_name)
        row['display_name'] = row['label']
        row['player_name'] = player_names.get(row.get('entrant_id'))
        row['form_key'] = (
            f"e{row['entrant_id']}" if row.get('entrant_id')
            else row.get('house_id')
        )
        row['key'] = row['form_key']
    ranked = [row for row in results if row.get('best') is not None]
    ranked.sort(key=lambda row: row['best'], reverse=True)
    for index, row in enumerate(ranked, start=1):
        row['rank'] = index
    return results, ranked


def _archery_has_ranking_tie(finals):
    gold = next((row for row in finals if row.get('round') == 'gold'), None)
    bronze = next((row for row in finals if row.get('round') == 'bronze'), None)
    if not gold or not bronze:
        return False
    if gold.get('status') != 'completed' or bronze.get('status') != 'completed':
        return False
    return (
        gold.get('score1') is not None
        and gold.get('score1') == gold.get('score2')
    ) or (
        bronze.get('score1') is not None
        and bronze.get('score1') == bronze.get('score2')
    )


def _archery_finalists(finals):
    """Return the Houses that need a manual rank: both gold finalists, plus
    both bronze finalists when the bronze final is tied, otherwise the bronze winner."""
    gold = next((row for row in finals if row.get('round') == 'gold'), None)
    bronze = next((row for row in finals if row.get('round') == 'bronze'), None)
    if not gold or not bronze:
        return []

    candidates = []
    seen = set()

    def add(house_id, house_name):
        if not house_id or house_id in seen:
            return
        seen.add(house_id)
        candidates.append({
            'house_id': house_id,
            'house_name': house_name or house_id,
        })

    add(gold.get('house1_id'), gold.get('house1_name'))
    add(gold.get('house2_id'), gold.get('house2_name'))

    bronze_tied = (
        bronze.get('status') == 'completed'
        and bronze.get('score1') is not None
        and bronze.get('score1') == bronze.get('score2')
    )
    if bronze_tied:
        add(bronze.get('house1_id'), bronze.get('house1_name'))
        add(bronze.get('house2_id'), bronze.get('house2_name'))
    else:
        winner_id = bronze.get('winner_id')
        if winner_id == bronze.get('house1_id'):
            add(winner_id, bronze.get('house1_name'))
        elif winner_id == bronze.get('house2_id'):
            add(winner_id, bronze.get('house2_name'))

    return candidates


def _apply_house_winners(event_obj_id, first_house_id, second_house_id, third_house_id):
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return False

    house_to_player = {}
    for house_id in [first_house_id, second_house_id, third_house_id]:
        if not house_id:
            house_to_player[house_id] = None
            continue
        house_to_player[house_id] = _player_by_house(house_id)

    p1 = house_to_player.get(first_house_id)
    p2 = house_to_player.get(second_house_id)
    p3 = house_to_player.get(third_house_id)

    if not (p1 and p2 and p3):
        return False

    event_model.manual_1st_player_id = p1['_id']
    event_model.manual_2nd_player_id = p2['_id']
    event_model.manual_3rd_player_id = p3['_id']
    event_model.status = 2

    core.db.session.commit()
    return True


@core.app.route('/<key>/management/archery-darts/<string:event_id>/qualifying/', methods=['GET', 'POST'])
@login_required
def management_archery_darts_qualifying(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'archery_darts':
        flash('This page is only for Archery & Darts events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.name)

    if request.method == 'POST':
        for house in houses:
            score_key = f"score_{house['_id']}"
            score_raw = request.form.get(score_key, '')
            try:
                score, score_status = _parse_precision_score(score_raw)
            except ValueError as exc:
                core.db.session.rollback()
                flash(f'Score for {house["name"]} was not saved: {exc}', 'error')
                return redirect(request.url)
            if score_status == 'skip':
                continue
            row = _get_or_create(
                core.ArcheryDartsQualifying,
                {'event_id': event_obj_id, 'house_id': house['_id']}
            )
            if score_status == 'dnf':
                _apply_fields(row, {
                    'score': None,
                    'status': 'dnf',
                    'qualified': False,
                    'rank': None,
                    'house_name': house['name']
                })
                continue
            _apply_fields(row, {
                'score': score,
                'status': 'completed',
                'house_name': house['name']
            })
        core.db.session.flush()

        qualifiers = _rows_to_dicts(core.ArcheryDartsQualifying.query.filter(
            core.ArcheryDartsQualifying.event_id == event_obj_id,
            core.ArcheryDartsQualifying.score.isnot(None),
            core.ArcheryDartsQualifying.status != 'dnf'
        ).all())
        qualifiers.sort(key=lambda x: x['score'], reverse=True)

        # Reset ranks/qualification, then apply top 4. Flush the NULL ranks
        # before assigning the new ones so a unique rank index (present on some
        # older databases) cannot collide while the order changes.
        for q in core.ArcheryDartsQualifying.query.filter_by(event_id=event_obj_id).all():
            q.rank = None
            _apply_fields(q, {'qualified': False})
        core.db.session.flush()
        for idx, q in enumerate(qualifiers):
            row = core.db.session.get(core.ArcheryDartsQualifying, q['_id'])
            if row:
                row.rank = idx + 1
                _apply_fields(row, {'qualified': idx < 4})
        core.db.session.commit()

        if len(qualifiers) >= 4:
            top4 = qualifiers[:4]
            known_house_ids = {house['_id'] for house in houses}
            orphaned = [q for q in top4 if q['house_id'] not in known_house_ids]
            if orphaned:
                missing_names = ', '.join(
                    q.get('house_name') or q['house_id'] for q in orphaned
                )
                flash(
                    'Finals were not rebuilt because these qualifying Houses no '
                    f'longer exist: {missing_names}.',
                    'error'
                )
                return redirect(request.url)
            expected_pairings = (
                (top4[0]['house_id'], top4[3]['house_id']),
                (top4[1]['house_id'], top4[2]['house_id']),
            )
            existing_finals = core.ArcheryDartsFinal.query.filter_by(
                event_id=event_obj_id
            ).all()
            existing_semis = {row.round: row for row in existing_finals}
            existing_pairings = tuple(
                (existing_semis[row_name].house1_id, existing_semis[row_name].house2_id)
                if row_name in existing_semis else None
                for row_name in ('semi1', 'semi2')
            )
            finals_are_current = (
                len(existing_finals) == 4
                and existing_pairings == expected_pairings
                and all(row_name in existing_semis for row_name in ('gold', 'bronze'))
            )

            if finals_are_current:
                # Correcting a qualifying score that does not change the top 4
                # must not wipe results already entered in the finals.
                flash('Qualifying scores recorded! Existing finals results were kept.', 'success')
            else:
                # The bracket changed; old finals and their podium points are
                # no longer valid, so rebuild from the new top 4.
                _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
                # match_number is NOT NULL; assign it explicitly in the same order as round.
                finals_matches = [
                    {
                        'event_id': event_obj_id,
                        'match_number': 1,
                        'round': 'semi1',
                        'house1_id': top4[0]['house_id'],
                        'house1_name': top4[0].get('house_name') or top4[0]['house_id'],
                        'house2_id': top4[3]['house_id'],
                        'house2_name': top4[3].get('house_name') or top4[3]['house_id'],
                        'score1': 0,
                        'score2': 0,
                        'winner_id': None,
                        'status': 'scheduled'
                    },
                    {
                        'event_id': event_obj_id,
                        'match_number': 2,
                        'round': 'semi2',
                        'house1_id': top4[1]['house_id'],
                        'house1_name': top4[1].get('house_name') or top4[1]['house_id'],
                        'house2_id': top4[2]['house_id'],
                        'house2_name': top4[2].get('house_name') or top4[2]['house_id'],
                        'score1': 0,
                        'score2': 0,
                        'winner_id': None,
                        'status': 'scheduled'
                    },
                    {
                        'event_id': event_obj_id,
                        'match_number': 3,
                        'round': 'bronze',
                        'house1_id': None,
                        'house1_name': 'TBD',
                        'house2_id': None,
                        'house2_name': 'TBD',
                        'score1': 0,
                        'score2': 0,
                        'winner_id': None,
                        'status': 'scheduled'
                    },
                    {
                        'event_id': event_obj_id,
                        'match_number': 4,
                        'round': 'gold',
                        'house1_id': None,
                        'house1_name': 'TBD',
                        'house2_id': None,
                        'house2_name': 'TBD',
                        'score1': 0,
                        'score2': 0,
                        'winner_id': None,
                        'status': 'scheduled'
                    }
                ]
                try:
                    core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id).delete()
                    for data in finals_matches:
                        row = core.ArcheryDartsFinal()
                        _apply_fields(row, data)
                        core.db.session.add(row)
                    core.db.session.commit()
                except SQLAlchemyError as exc:
                    core.db.session.rollback()
                    core.app.logger.exception(
                        'Unable to rebuild darts finals for event %s', event_obj_id
                    )
                    flash(
                        'Qualifying scores were saved, but the finals bracket was '
                        f'not rebuilt because of a database error: {exc}',
                        'error'
                    )
                    return redirect(request.url)
                if existing_finals:
                    flash(
                        'Qualifying scores recorded! The top 4 changed, so the finals '
                        'bracket was rebuilt and old final results were cleared.',
                        'info'
                    )
                else:
                    flash('Qualifying scores recorded! Finals bracket generated.', 'success')
        else:
            flash(
                'Qualifying scores recorded. At least 4 scored Houses are needed '
                'to generate the finals bracket.',
                'info'
            )
        return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

    scores = _rows_to_dicts(core.ArcheryDartsQualifying.query.filter_by(event_id=event_obj_id).all())
    scores_map = {s['house_id']: s for s in scores}
    scores_list = []
    for s in scores:
        s['rank_sort'] = s.get('rank') if s.get('rank') is not None else 999
        scores_list.append(s)

    return render_template('management_archery_darts_qualifying.html',
                         key=key,
                         event=event,
                         houses=houses,
                         scores=scores_map,
                         scores_list=scores_list)


@core.app.route('/<key>/management/archery-darts/<string:event_id>/finals/', methods=['GET', 'POST'])
@login_required
def management_archery_darts_finals(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'archery_darts':
        flash('This page is only for Archery & Darts events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            finals_for_form = _rows_to_dicts(
                core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id).all()
            )
            candidates = _archery_finalists(finals_for_form)
            valid_ids = [row['house_id'] for row in candidates]
            ranking_map = _parse_final_ranking_form(request.form, valid_ids)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

        match_id = request.form.get('match_id')
        score1 = int(request.form.get('score1', 0))
        score2 = int(request.form.get('score2', 0))

        match = core.db.session.get(core.ArcheryDartsFinal, int(match_id)) if match_id else None
        if match:
            if event.get('archery_darts_type') == 'darts':
                if score1 < 0 or score2 < 0 or score1 > 301 or score2 > 301:
                    flash('Scores must be between 0 and 301 (exact zero to win).', 'error')
                    return redirect(request.url)
                if score1 == 0 and score2 == 0:
                    flash('Scores cannot both be 0.', 'error')
                    return redirect(request.url)
                if not ((score1 == 0 and score2 > 0) or (score2 == 0 and score1 > 0)):
                    flash('Finals require one side to reach exactly 0. No winner recorded.', 'error')
                    return redirect(request.url)
            else:
                if score1 == score2:
                    if match.round in ('semi1', 'semi2'):
                        flash('Semi-finals need a winner; a tied set score is only possible in the gold/bronze final.', 'error')
                        return redirect(request.url)
                    if score1 <= 0:
                        flash('Set scores must be positive.', 'error')
                        return redirect(request.url)

            if event.get('archery_darts_type') == 'darts':
                winner_id = match.house1_id if score1 == 0 else match.house2_id
            elif score1 == score2:
                # The rulebook has no sixth set / extra arrow for a 5-5 final.
                winner_id = None
            else:
                winner_id = match.house1_id if score1 > score2 else match.house2_id

            match.score1 = score1
            match.score2 = score2
            match.winner_id = winner_id
            match.status = 'completed'

            if match.round in ['semi1', 'semi2']:
                winner_name = match.house1_name if winner_id == match.house1_id else match.house2_name
                loser_id = match.house2_id if winner_id == match.house1_id else match.house1_id
                loser_name = match.house2_name if winner_id == match.house1_id else match.house1_name

                gold = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='gold').first()
                bronze = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='bronze').first()
                # A changed semi-final invalidates the old final scores/winner.
                for final_match in (gold, bronze):
                    if final_match:
                        final_match.winner_id = None
                        final_match.score1 = None
                        final_match.score2 = None
                if match.round == 'semi1':
                    if gold:
                        gold.house1_id = winner_id
                        gold.house1_name = winner_name
                        gold.status = 'scheduled'
                    if bronze:
                        bronze.house1_id = loser_id
                        bronze.house1_name = loser_name
                        bronze.status = 'scheduled'
                else:
                    if gold:
                        gold.house2_id = winner_id
                        gold.house2_name = winner_name
                        gold.status = 'scheduled'
                    if bronze:
                        bronze.house2_id = loser_id
                        bronze.house2_name = loser_name
                        bronze.status = 'scheduled'
            core.db.session.commit()
            _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
            core.db.session.commit()

            gold = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='gold').first()
            bronze = core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id, round='bronze').first()

            if gold and bronze and gold.winner_id and bronze.winner_id:
                first_house = gold.winner_id
                second_house = gold.house2_id if first_house == gold.house1_id else gold.house1_id
                third_house = bronze.winner_id
                auto_map = {
                    first_house: '1st',
                    second_house: '2nd',
                    third_house: '3rd',
                }
                if _apply_final_ranking(event_obj_id, auto_map):
                    flash('Finals complete! Final ranking and House points updated.', 'success')
                else:
                    flash('Finals complete, but failed to map houses to players for auto winners.', 'error')
            elif gold and bronze and gold.status == 'completed' and bronze.status == 'completed':
                flash('Finals complete, but a final is tied; please choose the final ranking manually.', 'info')

        flash('Score updated successfully!', 'success')
        return redirect(url_for('management_archery_darts_finals', key=key, event_id=event_id))

    finals = _rows_to_dicts(core.ArcheryDartsFinal.query.filter_by(event_id=event_obj_id).all())
    qualifiers = [
        q for q in _rows_to_dicts(core.ArcheryDartsQualifying.query.filter_by(event_id=event_obj_id).all())
        if q.get('qualified')
    ]
    qualifiers.sort(key=lambda x: x.get('rank') or 999)

    gold = next((row for row in finals if row.get('round') == 'gold'), None)
    bronze = next((row for row in finals if row.get('round') == 'bronze'), None)
    has_tie = _archery_has_ranking_tie(finals)
    saved_ranking = _final_ranking_map_from_event(event)
    candidates = _archery_finalists(finals)

    # Unique finals are applied automatically; a 5-5 (or tied bronze final)
    # waits for the manual ranking choice.
    if (
        not has_tie
        and gold and bronze
        and gold.get('winner_id') and bronze.get('winner_id')
    ):
        auto_map = {
            gold['winner_id']: '1st',
            gold['house2_id'] if gold['winner_id'] == gold['house1_id'] else gold['house1_id']: '2nd',
            bronze['winner_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_archery_darts_finals.html',
                         key=key,
                         event=event,
                         finals=finals,
                         qualifiers=qualifiers,
                         manual_has_tie=has_tie,
                         manual_finalists=candidates,
                         manual_saved_ranking=saved_ranking)


# ============= General Bracket Events =============
def _create_general_match(event_obj_id, round_num, match_number, house1_id, house2_id,
                          house1_name, house2_name, entrant1_id=None, entrant2_id=None):
    match = core.GeneralMatch()
    _apply_fields(match, {
        'event_id': event_obj_id,
        'round': str(round_num),
        'match_number': match_number,
        'house1_id': house1_id,
        'house2_id': house2_id,
        'house1_name': house1_name,
        'house2_name': house2_name,
        'entrant1_id': entrant1_id,
        'entrant2_id': entrant2_id,
        'score1': 0,
        'score2': 0,
        'winner_id': None,
        'status': 'scheduled'
    })

    if house1_id and not house2_id:
        # Bye / walkover: the single side advances immediately.
        match.winner_id = house1_id
        match.status = 'completed'
        if entrant1_id:
            extra = dict(match.extra) if isinstance(match.extra, dict) else {}
            extra['winner_entrant_id'] = entrant1_id
            extra['bye'] = True
            match.extra = extra
    elif house2_id and not house1_id:
        match.winner_id = house2_id
        match.status = 'completed'
        if entrant2_id:
            extra = dict(match.extra) if isinstance(match.extra, dict) else {}
            extra['winner_entrant_id'] = entrant2_id
            extra['bye'] = True
            match.extra = extra
    elif not house1_id and not house2_id:
        match.status = 'completed'

    core.db.session.add(match)
    return match


def _winner_side(match):
    """Return 1 or 2 for the winning side of a finished general match."""
    winner_id = match.get('winner_id')
    if not winner_id:
        return None
    entrant_id = _winner_entrant_id(match)
    if entrant_id:
        if entrant_id == match.get('entrant1_id'):
            return 1
        if entrant_id == match.get('entrant2_id'):
            return 2
    if winner_id == match.get('house1_id'):
        return 1
    if winner_id == match.get('house2_id'):
        return 2
    return None


def _match_winner_side_row(match):
    """Describe the winning side of a match: house, draw slot and display label."""
    side = _winner_side(match)
    if side is None:
        return None
    return {
        'house_id': match.get('house1_id' if side == 1 else 'house2_id'),
        'entrant_id': match.get('entrant1_id' if side == 1 else 'entrant2_id'),
        'label': match.get('house1_name' if side == 1 else 'house2_name'),
        'match': match,
    }


def _general_apply_dodgeball_dq(row, match, match_id, form):
    """Apply an optional dodgeball disqualification from the match form.

    Returns True when a house was disqualified (the other house wins).
    """
    dq_house_id = (form.get(f'dq_{match_id}') or '').strip()
    extra = dict(row.extra) if isinstance(row.extra, dict) else {}

    if dq_house_id and dq_house_id in (match.get('house1_id'), match.get('house2_id')):
        if dq_house_id == match.get('house1_id'):
            side = 2
        else:
            side = 1
        other_house_id = match.get('house2_id' if side == 1 else 'house1_id')
        if not other_house_id:
            return False
        extra['dq_house_id'] = dq_house_id
        row.extra = extra
        _apply_general_winner(row, match, side)
        return True

    if 'dq_house_id' in extra:
        extra.pop('dq_house_id', None)
        row.extra = extra or None
    return False


def _general_round2_pairs(winners, bye_entry):
    """Return the Round 2 pairings, leaving the bye in the last slot.

    The bye entrant is moved to the final slot and the last qualifier takes the
    vacated slot; the other pairs keep their bracket order. This avoids the old
    behaviour where every qualifier after the bye shifted up one position.
    """
    if bye_entry is None:
        pairs, _ = formats.pair_round_with_bye(winners, None)
        return pairs
    bye_index = next(
        (index for index, row in enumerate(winners)
         if _winner_key(row) == _winner_key(bye_entry)),
        None,
    )
    pairs, _ = formats.pair_round_with_bye(winners, bye_index)
    return pairs


def _winner_key(row):
    """Stable id for a winning side: draw slot when present, else the house."""
    if row.get('entrant_id'):
        return f"e{row['entrant_id']}"
    return row.get('house_id')


def _side_key(match, side):
    """Stable id for one side of a stored match (``e<id>`` or house id)."""
    entrant_id = match.get(f'entrant{side}_id')
    if entrant_id:
        return f"e{entrant_id}"
    return match.get(f'house{side}_id')


GENERAL_STAGE_ORDER = ('1', '2', '3', 'sf', 'bronze', 'gold')


def _clear_general_stage(event_obj_id, stage_key):
    """Delete one stage and every later stage, then drop the podium.

    Entrants and the event's ``format`` are kept, so clearing Round 1 brings the
    draw sheet back with the same names for editing. Returns the removed stages.
    """
    if stage_key not in GENERAL_STAGE_ORDER:
        return []
    stages = GENERAL_STAGE_ORDER[GENERAL_STAGE_ORDER.index(stage_key):]
    for round_key in stages:
        core.GeneralMatch.query.filter_by(event_id=event_obj_id, round=round_key).delete()

    _reverse_podium_points(event_obj_id)
    _clear_event_extra_keys(event_obj_id, ('bye_entrant_id', 'bye_label', 'pending_bye_key'))
    core.db.session.commit()
    return list(stages)


def _stage_winners(event_obj_id, round_key):
    """Winning sides of ``round_key`` in match order, plus a key -> row lookup."""
    winners = [
        row for row in (
            _match_winner_side_row(match) for match in _general_matches(event_obj_id, round_key)
        ) if row
    ]
    return winners, {_winner_key(row): row for row in winners}


def _propose_round2(event_obj_id, bye_entrant_id=None, bye_key=None):
    """Return (winners, pairs, bye_entry) for Round 2.

    Pairing order is the Round 1 match order. The bye goes to, in order of
    priority: an explicitly chosen qualifier (``bye_key`` / ``bye_entrant_id``),
    otherwise the winner with the largest Round 1 points difference, otherwise
    the first qualifier when that difference is tied (confirmed 2026-11-08).

    The bye entrant is placed in the last slot and the last qualifier fills the
    vacated slot, so the other pairs keep their bracket order (confirmed
    2026-11-12).
    """
    event = _event_by_id(event_obj_id)
    plan = _draw_plan(event)
    stage2 = formats.stage_by_key(plan, '2') or {}
    round1_matches = _general_matches(event_obj_id, '1')

    winners = [
        row for row in (_match_winner_side_row(match) for match in round1_matches) if row
    ]

    bye_entry = None
    if stage2.get('byes') and len(winners) % 2 == 1:
        if bye_key:
            bye_entry = next(
                (row for row in winners if _winner_key(row) == bye_key),
                None
            )
        if bye_entry is None and bye_entrant_id is not None:
            bye_entry = next(
                (row for row in winners if str(row.get('entrant_id')) == str(bye_entrant_id)),
                None
            )
        if bye_entry is None:
            leaders = _round1_bye_leaders(round1_matches, event.get('general_type'))
            if len(leaders) == 1:
                leader_key = leaders[0]['key']
                bye_entry = next(
                    (row for row in winners if _winner_key(row) == leader_key),
                    None
                )
        if bye_entry is None and winners:
            # Points difference is tied (or no scores yet): keep the draw order and
            # let the manager pick the bye on the Round 2 page.
            bye_entry = winners[0]

    pairs = _general_round2_pairs(winners, bye_entry) if bye_entry else [
        (winners[index], winners[index + 1] if index + 1 < len(winners) else None)
        for index in range(0, len(winners), 2)
    ]
    return winners, pairs, bye_entry


def _generate_general_round2(event_obj_id, bye_entrant_id=None, bye_key=None,
                             manual_pairs=None, manual_bye=None):
    """Build Round 2 from the Round 1 winners.

    By default the automatic rules apply: pairs follow the Round 1 order and the
    winner with the largest points difference gets the bye (a tie falls back to
    the first qualifier). The bye drops to the last slot and the last qualifier
    takes its place, so nobody after the bye shifts up. ``bye_key`` forces a
    qualifier, and ``manual_pairs`` / ``manual_bye`` replace the pairings a
    manager entered by hand.
    """
    if manual_pairs is not None:
        pairs, bye_entry = manual_pairs, manual_bye
    else:
        _, pairs, bye_entry = _propose_round2(
            event_obj_id, bye_entrant_id=bye_entrant_id, bye_key=bye_key
        )

    for round_key in ('2', '3', 'sf', 'bronze', 'gold'):
        core.GeneralMatch.query.filter_by(event_id=event_obj_id, round=round_key).delete()

    match_number = 1
    for left, right in pairs:
        left = left or {}
        right = right or {}
        _create_general_match(
            event_obj_id,
            2,
            match_number,
            left.get('house_id'),
            right.get('house_id'),
            left.get('label') or 'N/A',
            right.get('label') or 'N/A',
            entrant1_id=left.get('entrant_id'),
            entrant2_id=right.get('entrant_id'),
        )
        match_number += 1

    if bye_entry:
        # The bye is a real row so the winner list stays 3 (or 4) strong.
        _create_general_match(
            event_obj_id,
            2,
            match_number,
            bye_entry.get('house_id'),
            None,
            bye_entry.get('label') or 'N/A',
            'BYE',
            entrant1_id=bye_entry.get('entrant_id'),
        )
        _store_event_extra(event_obj_id, {
            'bye_entrant_id': bye_entry.get('entrant_id'),
            'bye_label': bye_entry.get('label'),
        })
    else:
        _clear_event_extra_keys(event_obj_id, ('bye_entrant_id', 'bye_label'))

    core.db.session.commit()


def _clear_general_match_result(row, *, keep_bye=False):
    """Forget a result but keep the fixture, its draw slots and any bye marker.

    Used when a manager corrects the participants of an existing Round 2 match:
    the old score belonged to the old pair, so the match goes back to pending
    and must be entered again.
    """
    row.score1 = None
    row.score2 = None
    row.left1 = None
    row.left2 = None
    row.set_scores = None
    row.winner_id = None
    row.status = 'pending'
    extra = dict(row.extra) if isinstance(row.extra, dict) else {}
    extra.pop('winner_entrant_id', None)
    if not keep_bye:
        extra.pop('bye', None)
    row.extra = extra or None


def _remap_general_round2(event_obj_id, pairs, bye_entry, *, clear_later=False):
    """Correct the participants of the existing Round 2 rows in place.

    Unlike ``_generate_general_round2`` this never deletes Round 2: only the
    sides of the fixtures the manager changed are rewritten. A changed fixture
    loses its score (and therefore its winner) so it can be entered again; an
    unchanged fixture keeps its result. Returns ``(changed, later_cleared)``.
    """
    matches = _general_matches(event_obj_id, '2')
    non_bye = [match for match in matches if not match.get('bye')]
    bye_match = next((match for match in matches if match.get('bye')), None)
    changed = 0

    for match, (left, right) in zip(non_bye, pairs):
        row = core.db.session.get(core.GeneralMatch, int(match['_id']))
        if row is None:
            continue
        old_sides = (_side_key(match, 1), _side_key(match, 2))
        new_sides = (_winner_key(left), _winner_key(right))
        if old_sides == new_sides:
            continue
        row.house1_id = left.get('house_id')
        row.house2_id = right.get('house_id')
        row.house1_name = left.get('label') or 'N/A'
        row.house2_name = right.get('label') or 'N/A'
        row.entrant1_id = left.get('entrant_id')
        row.entrant2_id = right.get('entrant_id')
        _clear_general_match_result(row)
        changed += 1

    if bye_match and bye_entry:
        row = core.db.session.get(core.GeneralMatch, int(bye_match['_id']))
        if row is not None and _side_key(bye_match, 1) != _winner_key(bye_entry):
            row.house1_id = bye_entry.get('house_id')
            row.house2_id = None
            row.house1_name = bye_entry.get('label') or 'N/A'
            row.house2_name = 'BYE'
            row.entrant1_id = bye_entry.get('entrant_id')
            row.entrant2_id = None
            # A bye always advances, so it stays completed with a fresh winner.
            row.score1 = 0
            row.score2 = 0
            row.set_scores = None
            row.winner_id = bye_entry.get('house_id')
            row.status = 'completed'
            extra = dict(row.extra) if isinstance(row.extra, dict) else {}
            if bye_entry.get('entrant_id'):
                extra['winner_entrant_id'] = bye_entry.get('entrant_id')
            else:
                extra.pop('winner_entrant_id', None)
            extra['bye'] = True
            row.extra = extra
            changed += 1

    if changed:
        _store_event_extra(event_obj_id, {'round2_manual': True})
    core.db.session.commit()

    later_cleared = False
    if clear_later and changed:
        _clear_general_stage(event_obj_id, '3')
        later_cleared = True
        if bye_entry:
            _store_event_extra(event_obj_id, {
                'bye_entrant_id': bye_entry.get('entrant_id'),
                'bye_label': bye_entry.get('label'),
            })
        else:
            _clear_event_extra_keys(event_obj_id, ('bye_entrant_id', 'bye_label'))
        core.db.session.commit()

    return changed, later_cleared


def _generate_general_round3(event_obj_id):
    plan = _draw_plan(_event_by_id(event_obj_id))
    round2_matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='2'
    ).order_by(core.GeneralMatch.match_number).all())

    winners = []
    seen = set()
    for match in round2_matches:
        row = _match_winner_side_row(match)
        if not row:
            continue
        key = row.get('entrant_id') or row.get('house_id')
        if key in seen:
            continue
        seen.add(key)
        winners.append(row)

    stage3 = formats.stage_by_key(plan, '3') or {}
    expected = stage3.get('entrants_in', 3)
    if len(winners) != expected:
        return False

    core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').delete()

    pairings = formats.ROUND_ROBIN_PAIRINGS[:len(winners)]
    for idx, (a, b) in enumerate(pairings, start=1):
        left = winners[a]
        right = winners[b]
        _create_general_match(
            event_obj_id,
            3,
            idx,
            left.get('house_id'),
            right.get('house_id'),
            left.get('label') or 'N/A',
            right.get('label') or 'N/A',
            entrant1_id=left.get('entrant_id'),
            entrant2_id=right.get('entrant_id'),
        )

    core.db.session.commit()
    return True


def _general_side_key(match, entrant_field, house_field):
    """Identity of one side of a general match: the draw slot, else the house."""
    entrant_id = match.get(entrant_field)
    if entrant_id:
        return f"e{entrant_id}"
    return match.get(house_field)


def _general_matches(event_obj_id, round_key):
    return _rows_to_dicts(
        core.GeneralMatch.query
        .filter_by(event_id=event_obj_id, round=str(round_key))
        .order_by(core.GeneralMatch.match_number)
        .all()
    )


def _match_loser_side_row(match):
    """Describe the losing side of a finished match."""
    side = _winner_side(match)
    if side is None:
        return None
    other = 2 if side == 1 else 1
    return {
        'house_id': match.get('house1_id' if other == 1 else 'house2_id'),
        'entrant_id': match.get('entrant1_id' if other == 1 else 'entrant2_id'),
        'label': match.get('house1_name' if other == 1 else 'house2_name'),
    }


def _propose_semifinals(event_obj_id):
    """Return (finalists, pairs) for the 14-player semifinals, in match order."""
    finalists = [
        row for row in (_match_winner_side_row(match) for match in _general_matches(event_obj_id, '2'))
        if row
    ]
    if len(finalists) != 4:
        return finalists, None
    return finalists, [(finalists[0], finalists[1]), (finalists[2], finalists[3])]


def _generate_general_semifinals(event_obj_id, manual_pairs=None):
    """Create the 4-player semifinals from Round 2 (14-player draw)."""
    finalists, pairs = _propose_semifinals(event_obj_id)
    if manual_pairs is not None:
        pairs = manual_pairs
    if not pairs or len(pairs) != 2:
        return False

    for round_key in ('sf', 'bronze', 'gold'):
        core.GeneralMatch.query.filter_by(event_id=event_obj_id, round=round_key).delete()

    for index, (left, right) in enumerate(pairs, start=1):
        _create_general_match(
            event_obj_id,
            'sf',
            index,
            left.get('house_id'),
            right.get('house_id'),
            left.get('label') or 'N/A',
            right.get('label') or 'N/A',
            entrant1_id=left.get('entrant_id'),
            entrant2_id=right.get('entrant_id'),
        )
    core.db.session.commit()
    return True


def _parse_manual_pairs(form, rows_by_key, match_count, need_bye):
    """Read pair<i>_side1 / pair<i>_side2 (+ bye_winner) and validate the draw.

    Returns ``(pairs, bye_entry)`` or ``None`` when the submission is incomplete,
    repeats a side, or leaves a qualified side without a match.
    """
    used = []
    pairs = []
    for index in range(1, match_count + 1):
        left_key = (form.get(f'pair{index}_side1') or '').strip()
        right_key = (form.get(f'pair{index}_side2') or '').strip()
        if not left_key or not right_key or left_key == right_key:
            return None
        for key in (left_key, right_key):
            if key not in rows_by_key or key in used:
                return None
            used.append(key)
        pairs.append((rows_by_key[left_key], rows_by_key[right_key]))

    bye_key = (form.get('bye_winner') or '').strip()
    bye_entry = None
    if need_bye:
        if not bye_key or bye_key not in rows_by_key or bye_key in used:
            return None
        bye_entry = rows_by_key[bye_key]
        used.append(bye_key)
    elif bye_key:
        return None

    if len(used) != len(rows_by_key):
        return None
    return pairs, bye_entry


def _round2_remap_rows(matches):
    """Describe the existing Round 2 fixtures for the in-place editor."""
    rows = []
    bye = None
    for match in matches:
        if match.get('bye'):
            bye = {
                'number': match.get('match_number'),
                'key': _side_key(match, 1),
                'label': match.get('house1_name') or '',
            }
            continue
        rows.append({
            'number': match.get('match_number'),
            'left': _side_key(match, 1),
            'right': _side_key(match, 2),
            'left_label': match.get('house1_name') or '',
            'right_label': match.get('house2_name') or '',
            'score1': match.get('score1'),
            'score2': match.get('score2'),
            'set_scores': match.get('set_scores') or [],
            'status': match.get('status'),
        })
    return rows, bye


def _parse_remap_slots(form, rows_by_key, match_numbers, need_bye):
    """Read the in-place Round 2 fixture editor and validate the draw.

    Field names are ``remap<match_number>_side1`` / ``remap<match_number>_side2``
    so the form can sit next to the existing (rebuild) manual-pairing panel
    without sharing field names. Returns ``(pairs, bye_entry)`` or ``None``.
    """
    used = []
    pairs = []
    for number in match_numbers:
        left_key = (form.get(f'remap{number}_side1') or '').strip()
        right_key = (form.get(f'remap{number}_side2') or '').strip()
        if not left_key or not right_key or left_key == right_key:
            return None
        for key in (left_key, right_key):
            if key not in rows_by_key or key in used:
                return None
            used.append(key)
        pairs.append((rows_by_key[left_key], rows_by_key[right_key]))

    bye_key = (form.get('remap_bye') or '').strip()
    bye_entry = None
    if need_bye:
        if not bye_key or bye_key not in rows_by_key or bye_key in used:
            return None
        bye_entry = rows_by_key[bye_key]
        used.append(bye_key)
    elif bye_key:
        return None

    if len(used) != len(rows_by_key):
        return None
    return pairs, bye_entry


def _generate_general_medals(event_obj_id):
    """Create the 3rd-place match (semifinal losers) and the final (winners)."""
    semifinals = _general_matches(event_obj_id, 'sf')
    winners, losers = [], []
    for match in semifinals:
        winner = _match_winner_side_row(match)
        loser = _match_loser_side_row(match)
        if not winner or not loser:
            return False
        winners.append(winner)
        losers.append(loser)
    if len(winners) != 2:
        return False

    for round_key in ('bronze', 'gold'):
        core.GeneralMatch.query.filter_by(event_id=event_obj_id, round=round_key).delete()

    for round_key, left, right in (
        ('bronze', losers[0], losers[1]),
        ('gold', winners[0], winners[1]),
    ):
        _create_general_match(
            event_obj_id,
            round_key,
            1,
            left.get('house_id'),
            right.get('house_id'),
            left.get('label') or 'N/A',
            right.get('label') or 'N/A',
            entrant1_id=left.get('entrant_id'),
            entrant2_id=right.get('entrant_id'),
        )
    core.db.session.commit()
    return True


def _apply_final4_podium(event_obj_id):
    """Award 1st/2nd/3rd from the final and the 3rd-place match."""
    gold = next((m for m in _general_matches(event_obj_id, 'gold')), None)
    bronze = next((m for m in _general_matches(event_obj_id, 'bronze')), None)
    if not gold or not bronze:
        return False
    if gold.get('status') != 'completed' or bronze.get('status') != 'completed':
        return False

    gold_winner = _match_winner_side_row(gold)
    gold_loser = _match_loser_side_row(gold)
    bronze_winner = _match_winner_side_row(bronze)
    if not (gold_winner and gold_loser and bronze_winner):
        return False

    ranking = {}
    for position, row in (('1st', gold_winner), ('2nd', gold_loser), ('3rd', bronze_winner)):
        key = f"e{row['entrant_id']}" if row.get('entrant_id') else row.get('house_id')
        if key:
            ranking[key] = position
    if len(ranking) < 3:
        return False
    return _apply_final_ranking(event_obj_id, ranking)


def _apply_general_match_form(row, match, form, form_errors, event):
    """Apply one match row's submitted result.

    Returns 'saved', 'skipped' or 'error'. Shared by the 4-player final stage so
    badminton keeps its set-based entry and arm wrestling its winner dropdown.
    """
    if match.get('bye'):
        return 'skipped'

    match_id = str(match['_id'])
    general_type = event.get('general_type')

    if general_type in ('armwrestling', 'dodgeball', 'tug_of_war'):
        if general_type == 'dodgeball' and _general_apply_dodgeball_dq(row, match, match_id, form):
            return 'saved'
        side = _winner_side_from_form(match, form.get(f'winner_{match_id}'))
        if side is None:
            return 'skipped'
        _apply_general_winner(row, match, side)
        return 'saved'

    if general_type == 'badminton':
        result = _process_badminton_match_submission(match_id, form, form_errors)
        if result is None:
            return 'skipped'
        _apply_fields(row, {
            'status': result['status'],
            'score1': result['score1'],
            'score2': result['score2'],
            'set_scores': result['set_scores'],
        })
        if result['winner_id'] in (1, 2):
            _apply_general_winner(row, match, result['winner_id'])
        return 'saved'

    score1_raw = (form.get(f'score1_{match_id}') or '').strip()
    score2_raw = (form.get(f'score2_{match_id}') or '').strip()
    if score1_raw == '' or score2_raw == '':
        return 'skipped'
    try:
        score1 = int(score1_raw)
        score2 = int(score2_raw)
    except ValueError:
        form_errors[f'match_{match_id}'] = 'Scores must be whole numbers.'
        return 'error'
    if score1 == score2:
        form_errors[f'match_{match_id}'] = 'Scores cannot be tied!'
        return 'error'

    row.score1 = score1
    row.score2 = score2
    _apply_general_winner(row, match, 1 if score1 > score2 else 2)
    return 'saved'


def _compute_general_standings(round3_matches, general_type):
    """Rank the round-robin finalists.

    Rows are keyed by draw slot (``e<id>``) when the event has entrants, so two
    players from the same house stay separate; legacy events fall back to the
    house id, which keeps their behaviour identical.
    """
    standings = {}

    def side_row(match, side):
        if side == 1:
            key = _general_side_key(match, 'entrant1_id', 'house1_id')
            return key, {
                'key': key,
                'house_id': match.get('house1_id'),
                'entrant_id': match.get('entrant1_id'),
                'house_name': match.get('house1_name') or 'N/A',
            }
        key = _general_side_key(match, 'entrant2_id', 'house2_id')
        return key, {
            'key': key,
            'house_id': match.get('house2_id'),
            'entrant_id': match.get('entrant2_id'),
            'house_name': match.get('house2_name') or 'N/A',
        }

    for match in round3_matches:
        for side in (1, 2):
            key, info = side_row(match, side)
            if not key:
                continue
            if key not in standings:
                standings[key] = {
                    **info,
                    'wins': 0,
                    'losses': 0,
                    'points_for': 0,
                    'points_against': 0,
                    'survivors': 0
                }

        if match.get('status') != 'completed':
            continue

        key1, _ = side_row(match, 1)
        key2, _ = side_row(match, 2)
        score1 = match.get('score1', 0)
        score2 = match.get('score2', 0)
        if general_type == 'badminton':
            # score1/score2 are games won; the rulebook tiebreak compares rally points.
            points1 = points2 = 0
            for set_score in match.get('set_scores') or []:
                try:
                    points1 += int(set_score[0] or 0)
                    points2 += int(set_score[1] or 0)
                except (TypeError, ValueError, IndexError):
                    continue
        else:
            points1, points2 = score1, score2
        if key1:
            standings[key1]['points_for'] += points1
            standings[key1]['points_against'] += points2
        if key2:
            standings[key2]['points_for'] += points2
            standings[key2]['points_against'] += points1

        winner_side = _winner_side(match)
        if winner_side == 1 and key1:
            standings[key1]['wins'] += 1
            if key2:
                standings[key2]['losses'] += 1
            if general_type == 'dodgeball':
                standings[key1]['survivors'] += match.get('left1', 0) or 0
        elif winner_side == 2 and key2:
            standings[key2]['wins'] += 1
            if key1:
                standings[key1]['losses'] += 1
            if general_type == 'dodgeball':
                standings[key2]['survivors'] += match.get('left2', 0) or 0

    ranked = list(standings.values())
    for row in ranked:
        row['diff'] = row['points_for'] - row['points_against']
        house = _house_by_id(row['house_id'])
        if not row.get('house_name') or row['house_name'] == 'N/A':
            row['house_name'] = house['name'] if house else row['house_id']

    if general_type == 'dodgeball':
        ranked.sort(key=lambda x: (x['wins'], x['survivors'], x['house_name']), reverse=True)
    elif general_type == 'badminton':
        # Rulebook: games won first, then rally points.
        ranked.sort(key=lambda x: (x['wins'], x['points_for'], x['house_name']), reverse=True)
    elif general_type == 'tennis':
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    else:
        ranked.sort(key=lambda x: (x['wins'], x['diff'], x['points_for'], x['house_name']), reverse=True)
    return ranked


@core.app.route('/<key>/management/general/<string:event_id>/entrants/')
@login_required
def management_general_entrants(key, event_id):
    """Legacy URL.

    Draw seats, participant names and the draw size all live on the Round 1
    sheet now, so old bookmarks land there instead of a 404.
    """
    flash('Draw seats and participant names are entered on the Round 1 page.', 'info')
    return redirect(url_for('management_general_round1', key=key, event_id=event_id))


@core.app.route('/<key>/management/general/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_general_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    # The bracket type follows the sport and gender (male 10 / female 14 for the
    # individual sports), so no manual draw-size step is needed here.
    houses = _all_houses(core.House.name)
    entrants = _event_entrants(event_obj_id)
    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    plan = formats.plan_for(draw_size or formats.DEFAULT_DRAW_SIZE)
    stage1 = formats.stage_by_key(plan, '1') or {}
    matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='1'
    ).order_by(core.GeneralMatch.match_number).all())

    stage2_byes = bool((formats.stage_by_key(plan, '2') or {}).get('byes'))
    bye_candidates = []
    if stage2_byes:
        winner_rows, _ = _stage_winners(event_obj_id, '1')
        bye_diffs = {
            _winner_key(row): diff
            for diff, row in _round1_bye_ranking(matches, event.get('general_type'))
        }
        for row in winner_rows:
            # NB: do not name this ``key`` 鈥?that is the management URL key.
            candidate_key = _winner_key(row)
            label = row.get('label') or row.get('house_id')
            diff = bye_diffs.get(candidate_key)
            bye_candidates.append({
                'key': candidate_key,
                'label': f"{label} (+{diff})" if diff is not None else label,
            })
    selected_bye = event.get('pending_bye_key') or ''

    draw_rows = []
    if draw_mode and not matches:
        by_slot = {entrant['slot_no']: entrant for entrant in entrants}
        for index in range(1, stage1.get('matches', 6) + 1):
            left = by_slot.get(2 * index - 1) or {}
            right = by_slot.get(2 * index) or {}
            # No automatic pairing: empty boxes until the manager picks the
            # houses (saved seats from an earlier save are shown as they were).
            draw_rows.append({
                'index': index,
                'house1': left.get('house_id') or '',
                'name1': left.get('player_name') or '',
                'house2': right.get('house_id') or '',
                'name2': right.get('player_name') or '',
            })

    if request.method == 'POST' and request.form.get('action') == 'clear_stage':
        _clear_general_stage(event_obj_id, '1')
        flash('Round 1 results cleared. The draw sheet is back 鈥?edit the houses or names and save again.', 'info')
        return redirect(url_for('management_general_round1', key=key, event_id=event_id))

    if request.method == 'POST':
        if not matches:
            if draw_mode:
                match_count = stage1.get('matches', 6)
                if request.form.get('match1_house1') is not None:
                    # Round 1 doubles as the draw sheet: pick the house and type
                    # the participant name for both sides of every match.
                    slots = []
                    for i in range(1, match_count + 1):
                        house1_id = (request.form.get(f'match{i}_house1') or '').strip()
                        house2_id = (request.form.get(f'match{i}_house2') or '').strip()
                        if not house1_id or not house2_id \
                                or not _house_by_id(house1_id) or not _house_by_id(house2_id):
                            flash('Choose a house for both sides of every match.', 'error')
                            return redirect(request.url)
                        # Names are only needed in the 14-player draw, where one
                        # house can enter two players.
                        if draw_size == 14:
                            name1 = (request.form.get(f'match{i}_name1') or '').strip() or None
                            name2 = (request.form.get(f'match{i}_name2') or '').strip() or None
                        else:
                            name1 = name2 = None
                        slots.append((2 * i - 1, house1_id, name1))
                        slots.append((2 * i, house2_id, name2))

                    if draw_size != 14:
                        houses_used = [house_id for _, house_id, _ in slots]
                        if len(set(houses_used)) != len(houses_used):
                            flash('Each house can only appear once in this draw.', 'error')
                            return redirect(request.url)

                    core.EventEntrant.query.filter_by(event_id=event_obj_id).delete()
                    for slot_no, house_id, player_name in slots:
                        core.db.session.add(core.EventEntrant(
                            event_id=event_obj_id,
                            slot_no=slot_no,
                            house_id=house_id,
                            player_name=player_name,
                            status='active',
                        ))
                    core.db.session.commit()

                    # Persist the bracket type so later rounds keep the same plan
                    # even for events created before the format field existed.
                    _store_event_extra(event_obj_id, {
                        'format': {'draw_size': draw_size, 'bye_rule': 'points_diff'},
                    })
                    core.db.session.commit()

                    entrants = _event_entrants(event_obj_id)
                    entrant_labels = _entrant_labels(entrants)
                    by_slot = {entrant['slot_no']: entrant for entrant in entrants}
                    for i in range(1, match_count + 1):
                        left = by_slot.get(2 * i - 1)
                        right = by_slot.get(2 * i)
                        _create_general_match(
                            event_obj_id,
                            1,
                            i,
                            left['house_id'] if left else None,
                            right['house_id'] if right else None,
                            entrant_labels.get(left['_id'], 'N/A') if left else 'N/A',
                            entrant_labels.get(right['_id'], 'N/A') if right else 'N/A',
                            entrant1_id=left['_id'] if left else None,
                            entrant2_id=right['_id'] if right else None,
                        )
                else:
                    # Older form: pick existing draw slots by id.
                    for i in range(1, match_count + 1):
                        side1 = _entrant_by_id(request.form.get(f'match{i}_entrant1'))
                        side2 = _entrant_by_id(request.form.get(f'match{i}_entrant2'))
                        _create_general_match(
                            event_obj_id,
                            1,
                            i,
                            side1['house_id'] if side1 else None,
                            side2['house_id'] if side2 else None,
                            entrant_labels.get(side1['_id'], 'N/A') if side1 else 'N/A',
                            entrant_labels.get(side2['_id'], 'N/A') if side2 else 'N/A',
                            entrant1_id=side1['_id'] if side1 else None,
                            entrant2_id=side2['_id'] if side2 else None,
                        )
            else:
                for i in range(1, 7):
                    house1_id = request.form.get(f'match{i}_house1') or None
                    house2_id = request.form.get(f'match{i}_house2') or None
                    house1 = _house_by_id(house1_id) if house1_id else None
                    house2 = _house_by_id(house2_id) if house2_id else None
                    _create_general_match(
                        event_obj_id,
                        1,
                        i,
                        house1_id,
                        house2_id,
                        house1['name'] if house1 else 'N/A',
                        house2['name'] if house2 else 'N/A'
                    )
            core.db.session.commit()
            flash('Round 1 matchups created!', 'success')
            return redirect(url_for('management_general_round1', key=key, event_id=event_id))

        # Update scores or winners
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            row = core.db.session.get(core.GeneralMatch, int(match_id))
            if row is None:
                continue
            if winner_only:
                if event.get('general_type') == 'dodgeball' and _general_apply_dodgeball_dq(
                        row, match, match_id, request.form):
                    continue
                side = _winner_side_from_form(match, request.form.get(f'winner_{match_id}'))
                if side is None:
                    continue
                _apply_general_winner(row, match, side)
            else:
                if event.get('general_type') == 'badminton':
                    score1_raw = request.form.get(f'score1_{match_id}', '')
                    score2_raw = request.form.get(f'score2_{match_id}', '')
                    if score1_raw == '' or score2_raw == '':
                        continue
                    score1 = int(score1_raw)
                    score2 = int(score2_raw)
                    if score1 == score2:
                        flash('Scores cannot be tied!', 'error')
                        return redirect(request.url)

                    row.score1 = score1
                    row.score2 = score2
                    _apply_general_winner(row, match, 1 if score1 > score2 else 2)
                    continue

                score1_raw = request.form.get(f'score1_{match_id}', '')
                score2_raw = request.form.get(f'score2_{match_id}', '')
                if score1_raw == '' or score2_raw == '':
                    continue
                score1 = int(score1_raw)
                score2 = int(score2_raw)
                if score1 == score2:
                    flash('Scores cannot be tied!', 'error')
                    return redirect(request.url)

                row.score1 = score1
                row.score2 = score2
                _apply_general_winner(row, match, 1 if score1 > score2 else 2)
        if stage2_byes:
            _store_event_extra(event_obj_id, {
                'pending_bye_key': (request.form.get('round2_bye') or '').strip() or None,
            })
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='1').all())
        all_completed = all(m.get('status') == 'completed' for m in matches)
        if all_completed:
            has_r2 = core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='2').count() > 0
            if not has_r2 or request.form.get('rebuild_later'):
                if has_r2:
                    _reverse_podium_points(event_obj_id)
                bye_choice = (request.form.get('round2_bye') or '').strip() \
                    or (event.get('pending_bye_key') or '')
                if bye_choice:
                    _, winners_now = _stage_winners(event_obj_id, '1')
                    if bye_choice not in winners_now:
                        flash('The selected Round 2 bye is not a qualifier; the automatic bye was used instead.', 'error')
                        bye_choice = ''
                    else:
                        flash(f"Round 2 generated with {winners_now[bye_choice].get('label')} receiving the bye.", 'info')
                _generate_general_round2(event_obj_id, bye_key=bye_choice or None)
                _clear_event_extra_keys(event_obj_id, ('pending_bye_key',))
                core.db.session.commit()
                flash('Round 1 completed! Round 2 generated.', 'success')
                return redirect(url_for('management_general_round2', key=key, event_id=event_id))
            flash('Round 1 scores updated. Round 2/3 kept; tick "rebuild later rounds" to regenerate.', 'info')
            return redirect(url_for('management_general_round1', key=key, event_id=event_id))

        flash('Round 1 scores updated!', 'success')
        return redirect(url_for('management_general_round1', key=key, event_id=event_id))

    return render_template('management_general_round1.html',
                         key=key,
                         event=event,
                         houses=houses,
                         matches=matches,
                         entrants=entrants,
                         entrant_labels=entrant_labels,
                         draw_mode=draw_mode,
                         plan=plan,
                         draw_rows=draw_rows,
                         stage2_byes=stage2_byes,
                         bye_candidates=bye_candidates,
                         selected_bye=selected_bye,
                         first_stage_matches=stage1.get('matches', 6),
                         has_later_rounds=core.GeneralMatch.query.filter_by(
                             event_id=event_obj_id, round='2').count() > 0)


@core.app.route('/<key>/management/general/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_general_round2(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    plan = _draw_plan(event)
    stage2 = formats.stage_by_key(plan, '2') or {}
    next_stage = formats.next_stage(plan, '2')
    entrants = _event_entrants(event_obj_id)
    draw_size = _event_draw_size(event)
    draw_mode = draw_size is not None
    # The in-place fixture editor is for the 2026 10/14-player individual draws.
    remap_mode = draw_size in (10, 14)
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    round1_matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='1'
    ).order_by(core.GeneralMatch.match_number).all())
    bye_leaders = _round1_bye_leaders(round1_matches, event.get('general_type')) \
        if stage2.get('byes') else []
    bye_ties = bye_leaders if len(bye_leaders) > 1 else []
    bye_candidate = bye_leaders[0] if len(bye_leaders) == 1 else None
    bye_diffs = {}
    if stage2.get('byes'):
        bye_diffs = {
            _winner_key(row): diff
            for diff, row in _round1_bye_ranking(round1_matches, event.get('general_type'))
        }
    bye_options = []
    if stage2.get('byes'):
        for match in round1_matches:
            row = _match_winner_side_row(match)
            if row and row.get('entrant_id'):
                bye_options.append({
                    'entrant_id': row['entrant_id'],
                    'label': row.get('label') or row.get('house_id'),
                })
    bye_label = None

    matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='2'
    ).order_by(core.GeneralMatch.match_number).all())

    round1_winners, winners_by_key = _stage_winners(event_obj_id, '1')
    round1_complete = bool(round1_matches) and all(
        m.get('status') == 'completed' for m in round1_matches
    )
    _, proposed_pairs, proposed_bye = _propose_round2(event_obj_id) \
        if round1_complete else ([], [], None)

    def _key_of(row):
        return _winner_key(row) if row else None

    if matches:
        pair_rows = [
            {'left': _side_key(m, 1), 'right': _side_key(m, 2)}
            for m in matches if not m.get('bye')
        ]
        current_bye = next(
            (_side_key(m, 1) for m in matches if m.get('bye')), None
        )
        bye_match = next((m for m in matches if m.get('bye')), None)
        current_bye_label = bye_match.get('house1_name') if bye_match else None
    else:
        pair_rows = [
            {'left': _key_of(left), 'right': _key_of(right)}
            for left, right in proposed_pairs
        ]
        current_bye = _key_of(proposed_bye)
        current_bye_label = proposed_bye.get('label') if proposed_bye else None
    pair_rows = [
        {'index': index, 'left': row.get('left'), 'right': row.get('right')}
        for index, row in enumerate(pair_rows, start=1)
    ]
    winner_options = []
    for row in round1_winners:
        # NB: do not name this ``key`` 鈥?that is the management URL key.
        option_key = _winner_key(row)
        label = row.get('label') or row.get('house_id')
        diff = bye_diffs.get(option_key)
        winner_options.append({
            'key': option_key,
            'label': f"{label} (+{diff})" if diff is not None else label,
        })

    remap_rows, remap_bye = _round2_remap_rows(matches) if remap_mode else ([], None)
    remap_options = [
        {'key': _winner_key(row), 'label': row.get('label') or row.get('house_id')}
        for row in round1_winners
    ]

    if request.method == 'POST' and request.form.get('action') == 'clear_stage':
        _clear_general_stage(event_obj_id, '2')
        flash('Round 2 and all later results cleared. Round 1 results are kept.', 'info')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    if request.method == 'POST' and request.form.get('action') == 'remap_round2':
        if not remap_mode or not remap_rows:
            flash('This event has no 10/14-player Round 2 fixtures to adjust.', 'error')
            return redirect(request.url)
        if not round1_complete or not round1_winners:
            flash('Finish every Round 1 match before adjusting the Round 2 matchups.', 'error')
            return redirect(request.url)
        submitted = _parse_remap_slots(
            request.form, winners_by_key,
            [row['number'] for row in remap_rows], bool(remap_bye),
        )
        if submitted is None:
            flash('Incomplete matchups: every qualifier must appear exactly once, '
                  'the bye must be one of them, and nobody can play themselves.', 'error')
            return redirect(request.url)
        pairs, bye_entry = submitted
        clear_later = bool(request.form.get('rebuild_later'))
        changed, later_cleared = _remap_general_round2(
            event_obj_id, pairs, bye_entry, clear_later=clear_later,
        )
        if not changed:
            flash('No matchup changed; the existing Round 2 results were left untouched.', 'info')
        elif later_cleared:
            flash('Round 2 matchups updated. Changed fixtures need new scores; later rounds were cleared and must be regenerated.', 'success')
        else:
            flash('Round 2 matchups updated. Changed fixtures need new scores; later rounds were kept.', 'success')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    if request.method == 'POST' and request.form.get('action') == 'pair_round2':
        if not round1_complete or not round1_winners:
            flash('Finish every Round 1 match before setting the Round 2 pairings.', 'error')
            return redirect(request.url)
        submitted = _parse_manual_pairs(
            request.form, winners_by_key,
            stage2.get('matches', 3), bool(stage2.get('byes')),
        )
        if submitted is None:
            flash('Incomplete pairings: every qualifier must appear exactly once '
                  'and the bye must be one of them.', 'error')
            return redirect(request.url)
        pairs, bye_entry = submitted
        _reverse_podium_points(event_obj_id)
        _generate_general_round2(event_obj_id, manual_pairs=pairs, manual_bye=bye_entry)
        flash('Round 2 pairings saved.', 'success')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    if request.method == 'POST' and request.form.get('action') == 'rebuild_bye':
        chosen = request.form.get('bye_entrant_id')
        if not chosen:
            flash('Choose the entrant who receives the bye.', 'error')
            return redirect(request.url)
        _reverse_podium_points(event_obj_id)
        _generate_general_round2(event_obj_id, bye_entrant_id=chosen)
        flash('Round 2 rebuilt with the selected bye.', 'success')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    if request.method == 'POST':
        form_errors = {}
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            row = core.db.session.get(core.GeneralMatch, int(match_id))
            if row is None:
                continue
            if match.get('bye'):
                continue
            if winner_only:
                if event.get('general_type') == 'dodgeball' and _general_apply_dodgeball_dq(
                        row, match, match_id, request.form):
                    continue
                side = _winner_side_from_form(match, request.form.get(f'winner_{match_id}'))
                if side is None:
                    continue
                _apply_general_winner(row, match, side)
                continue

            if event.get('general_type') == 'badminton':
                badminton_result = _process_badminton_match_submission(match_id, request.form, form_errors)
                if badminton_result is None:
                    continue
                _apply_fields(row, {
                    'status': badminton_result['status'],
                    'score1': badminton_result['score1'],
                    'score2': badminton_result['score2'],
                    'set_scores': badminton_result['set_scores']
                })
                if badminton_result['winner_id'] in (1, 2):
                    _apply_general_winner(row, match, badminton_result['winner_id'])
                continue

            score1_raw = request.form.get(f'score1_{match_id}', '')
            score2_raw = request.form.get(f'score2_{match_id}', '')
            if score1_raw == '' or score2_raw == '':
                continue
            score1 = int(score1_raw)
            score2 = int(score2_raw)
            if score1 == score2:
                flash('Scores cannot be tied!', 'error')
                return redirect(request.url)

            row.score1 = score1
            row.score2 = score2
            _apply_general_winner(row, match, 1 if score1 > score2 else 2)
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='2').all())
        remap_rows, remap_bye = _round2_remap_rows(matches) if remap_mode else ([], None)
        if form_errors:
            flash(f'Not saved: {_error_summary(form_errors)}', 'error')
            return render_template('management_general_round2.html',
                                 key=key,
                                 event=event,
                                 matches=matches,
                                 plan=plan,
                                 stage2=stage2,
                                 draw_mode=draw_mode,
                                 entrants=entrants,
                                 entrant_labels=entrant_labels,
                                 bye_candidate=bye_candidate,
                                 bye_options=bye_options,
                                 bye_label=event.get('bye_label'),
                                 has_semifinals=bool(formats.stage_by_key(plan, 'sf')),
                                 pair_rows=pair_rows,
                                 winner_options=winner_options,
                                 current_bye=current_bye,
                                 current_bye_label=current_bye_label,
                                 bye_ties=bye_ties,
                                 can_pair=bool(round1_complete and round1_winners),
                                 remap_mode=remap_mode,
                                 remap_rows=remap_rows,
                                 remap_bye=remap_bye,
                                 remap_options=remap_options,
                                 form_data=request.form,
                                 form_errors=form_errors,
                                 has_later_rounds=(
                                     core.GeneralMatch.query.filter_by(
                                         event_id=event_obj_id, round='3').count() > 0
                                     or core.GeneralMatch.query.filter_by(
                                         event_id=event_obj_id, round='sf').count() > 0
                                 ))
        all_completed = all(m.get('status') == 'completed' for m in matches)
        if all_completed:
            has_later = (
                core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').count() > 0
                or core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='sf').count() > 0
            )
            if not has_later or request.form.get('rebuild_later'):
                if has_later:
                    _reverse_podium_points(event_obj_id)
                if next_stage and next_stage['kind'] == 'round_robin':
                    if not _generate_general_round3(event_obj_id):
                        flash('Round 2 completed, but unable to generate Round 3 (need exactly 3 finalists).', 'error')
                        return redirect(url_for('management_general_round2', key=key, event_id=event_id))
                    flash('Round 2 completed! Round 3 generated.', 'success')
                    return redirect(url_for('management_general_round3', key=key, event_id=event_id))
                if _generate_general_semifinals(event_obj_id):
                    flash('Round 2 completed! Semifinals generated.', 'success')
                    return redirect(url_for('management_general_final4', key=key, event_id=event_id))
                flash('Round 2 completed, but the semifinals need exactly 4 winners.', 'error')
                return redirect(url_for('management_general_round2', key=key, event_id=event_id))
            flash('Round 2 scores updated. Later rounds kept; tick "rebuild later rounds" to regenerate.', 'info')
            return redirect(url_for('management_general_round2', key=key, event_id=event_id))

        flash('Round 2 scores updated!', 'success')
        return redirect(url_for('management_general_round2', key=key, event_id=event_id))

    return render_template('management_general_round2.html',
                         key=key,
                         event=event,
                         matches=matches,
                         plan=plan,
                         stage2=stage2,
                         draw_mode=draw_mode,
                         entrants=entrants,
                         entrant_labels=entrant_labels,
                         bye_candidate=bye_candidate,
                         bye_options=bye_options,
                         bye_label=event.get('bye_label'),
                         has_semifinals=bool(formats.stage_by_key(plan, 'sf')),
                         pair_rows=pair_rows,
                         winner_options=winner_options,
                         current_bye=current_bye,
                         current_bye_label=current_bye_label,
                         bye_ties=bye_ties,
                         can_pair=bool(round1_complete and round1_winners),
                         remap_mode=remap_mode,
                         remap_rows=remap_rows,
                         remap_bye=remap_bye,
                         remap_options=remap_options,
                         form_data={},
                         form_errors={},
                         has_later_rounds=(
                             core.GeneralMatch.query.filter_by(
                                 event_id=event_obj_id, round='3').count() > 0
                             or core.GeneralMatch.query.filter_by(
                                 event_id=event_obj_id, round='sf').count() > 0
                         ))


@core.app.route('/<key>/management/general/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_general_round3(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    if formats.stage_by_key(_draw_plan(event), 'sf'):
        # 14-player draws finish with semifinals, not a round robin.
        return redirect(url_for('management_general_final4', key=key, event_id=event_id))

    matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(
        event_id=event_obj_id, round='3'
    ).order_by(core.GeneralMatch.match_number).all())
    entrants = _event_entrants(event_obj_id)
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    draw_mode = _event_draw_size(event) is not None

    if request.method == 'POST' and request.form.get('action') == 'clear_stage':
        _clear_general_stage(event_obj_id, '3')
        flash('Round 3 results cleared. Round 1 and Round 2 are kept.', 'info')
        return redirect(url_for('management_general_round3', key=key, event_id=event_id))

    if request.method == 'POST':
        if request.form.get('save_final_ranking'):
            standings_for_form = _compute_general_standings(
                matches, event.get('general_type')
            )
            valid_keys = [row['key'] for row in standings_for_form]
            ranking_map = _parse_final_ranking_form(request.form, valid_keys)
            if ranking_map is None:
                flash('Choose 1st, 2nd or 3rd for every finalist. Equal ranks are allowed.', 'error')
                return redirect(request.url)
            if _apply_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking could not be saved.', 'error')
            return redirect(url_for('management_general_round3', key=key, event_id=event_id))

        form_errors = {}
        winner_only = event.get('general_type') in ['armwrestling', 'dodgeball', 'tug_of_war']
        for match in matches:
            match_id = str(match['_id'])
            row = core.db.session.get(core.GeneralMatch, int(match_id))
            if row is None:
                continue
            if winner_only:
                if event.get('general_type') == 'dodgeball':
                    if _general_apply_dodgeball_dq(row, match, match_id, request.form):
                        row.left1 = 0
                        row.left2 = 0
                        continue
                    left1_raw = request.form.get(f'left1_{match_id}', '')
                    left2_raw = request.form.get(f'left2_{match_id}', '')
                    if left1_raw == '' or left2_raw == '':
                        continue
                    left1 = int(left1_raw)
                    left2 = int(left2_raw)
                    if (left1 == 0 and left2 == 0) or (left1 > 0 and left2 > 0):
                        flash('Dodgeball finals require one side to be 0 (the losing side).', 'error')
                        return redirect(request.url)
                    row.left1 = left1
                    row.left2 = left2
                    _apply_general_winner(row, match, 1 if left1 > left2 else 2)
                else:
                    side = _winner_side_from_form(match, request.form.get(f'winner_{match_id}'))
                    if side is None:
                        continue
                    _apply_general_winner(row, match, side)
            else:
                if event.get('general_type') == 'badminton':
                    badminton_result = _process_badminton_match_submission(match_id, request.form, form_errors)
                    if badminton_result is None:
                        continue
                    _apply_fields(row, {
                        'status': badminton_result['status'],
                        'score1': badminton_result['score1'],
                        'score2': badminton_result['score2'],
                        'set_scores': badminton_result['set_scores']
                    })
                    if badminton_result['winner_id'] in (1, 2):
                        _apply_general_winner(row, match, badminton_result['winner_id'])
                    continue

                if event.get('general_type') == 'tennis':
                    set_scores = []
                    has_error = False
                    winner_side = None
                    wins1 = 0
                    wins2 = 0
                    finished_at = None
                    valid_scores = {'0', '15', '30', '40', 'Win'}
                    for i in range(1, 8):
                        s1 = request.form.get(f'set{i}_1_{match_id}', '')
                        s2 = request.form.get(f'set{i}_2_{match_id}', '')
                        if s1 == '' and s2 == '':
                            continue
                        if s1 == '' or s2 == '':
                            form_errors[f'set{i}_{match_id}'] = 'Both sides are required.'
                            has_error = True
                            continue
                        if s1 not in valid_scores or s2 not in valid_scores:
                            form_errors[f'set{i}_{match_id}'] = 'Invalid score value.'
                            has_error = True
                            continue
                        if s1 == 'Win' and s2 == 'Win':
                            form_errors[f'set{i}_{match_id}'] = 'Only one side can be Win.'
                            has_error = True
                            continue
                        if s1 != 'Win' and s2 != 'Win':
                            form_errors[f'set{i}_{match_id}'] = 'Each completed set must include one winner.'
                            has_error = True
                            continue
                        if finished_at is not None:
                            form_errors[f'set{i}_{match_id}'] = 'Match already decided. Leave remaining sets blank.'
                            has_error = True
                            continue

                        set_scores.append((s1, s2))
                        if s1 == 'Win':
                            wins1 += 1
                        else:
                            wins2 += 1

                        if wins1 == 4 or wins2 == 4:
                            finished_at = i
                            winner_side = 1 if wins1 > wins2 else 2

                    if wins1 > 4 or wins2 > 4:
                        form_errors[f'match_{match_id}'] = 'Tennis finals must be won by the first side to 4 sets.'
                        has_error = True

                    if has_error:
                        continue

                    if set_scores:
                        row.score1 = wins1
                        row.score2 = wins2
                        row.set_scores = set_scores

                    if finished_at is None:
                        continue
                    _apply_general_winner(row, match, winner_side)
                    continue

                score1_raw = request.form.get(f'score1_{match_id}', '')
                score2_raw = request.form.get(f'score2_{match_id}', '')
                if score1_raw == '' or score2_raw == '':
                    continue
                score1 = int(score1_raw)
                score2 = int(score2_raw)
                if score1 == score2:
                    flash('Scores cannot be tied!', 'error')
                    return redirect(request.url)

                row.score1 = score1
                row.score2 = score2
                _apply_general_winner(row, match, 1 if score1 > score2 else 2)
        core.db.session.commit()
        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        if form_errors:
            matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').all())
            standings = _compute_general_standings(matches, event.get('general_type'))
            flash(f'Not saved: {_error_summary(form_errors)}', 'error')
            return render_template('management_general_round3.html',
                                 key=key,
                                 event=event,
                                 matches=matches,
                                 standings=standings,
                                 form_data=request.form,
                                 form_errors=form_errors,
                                 manual_has_tie=False,
                                 manual_finalists=[],
                                 manual_saved_ranking={})

        matches = _rows_to_dicts(core.GeneralMatch.query.filter_by(event_id=event_obj_id, round='3').all())
        all_completed = all(m.get('status') == 'completed' for m in matches)
        standings = _compute_general_standings(matches, event.get('general_type'))
        if all_completed and len(standings) >= 3:
            if _general_has_ranking_tie(standings, event.get('general_type')):
                flash('Round 3 complete. Some Houses are tied; please choose the final ranking manually.', 'info')
            else:
                auto_map = {
                    standings[0]['key']: '1st',
                    standings[1]['key']: '2nd',
                    standings[2]['key']: '3rd',
                }
                _apply_final_ranking(event_obj_id, auto_map)
                flash('Round 3 completed! Final ranking and House points updated.', 'success')
        else:
            flash('Round 3 scores updated!', 'success')

        return redirect(url_for('management_general_round3', key=key, event_id=event_id))

    standings = _compute_general_standings(matches, event.get('general_type'))
    all_completed = bool(matches) and all(m.get('status') == 'completed' for m in matches)
    has_tie = (
        all_completed
        and len(standings) >= 3
        and _general_has_ranking_tie(standings, event.get('general_type'))
    )
    saved_ranking = _placement_keys_map(event)

    # Unique standings are applied automatically; ties wait for a manual choice.
    if all_completed and len(standings) >= 3 and not has_tie:
        auto_map = {
            standings[0]['key']: '1st',
            standings[1]['key']: '2nd',
            standings[2]['key']: '3rd',
        }
        if saved_ranking != auto_map:
            _apply_final_ranking(event_obj_id, auto_map)
            event = _event_by_id(event_id)
            saved_ranking = auto_map

    return render_template('management_general_round3.html',
                         key=key,
                         event=event,
                         matches=matches,
                         standings=standings,
                         draw_mode=draw_mode,
                         entrant_labels=entrant_labels,
                         manual_has_tie=has_tie,
                         manual_finalists=standings,
                         manual_saved_ranking=saved_ranking)


# ============= Chess (3 boards per fixture) =============
CHESS_BOARDS_PER_MATCH = 3
CHESS_RESULTS = ('1-0', '0-1', '0.5-0.5')
CHESS_PAIRINGS_ROUND3 = [(0, 1), (0, 2), (1, 2)]


def _ensure_chess_boards(match):
    """Make sure every ChessMatch owns exactly three board rows."""
    existing = {
        board.board_number
        for board in core.ChessBoard.query.filter_by(match_id=match.id).all()
    }
    for number in range(1, CHESS_BOARDS_PER_MATCH + 1):
        if number in existing:
            continue
        core.db.session.add(core.ChessBoard(
            match_id=match.id,
            board_number=number,
            house1_id=match.house1_id,
            house2_id=match.house2_id,
            status='pending'
        ))


def _create_chess_match(event_obj_id, round_num, match_number, house1_id, house2_id):
    house1 = _house_by_id(house1_id) if house1_id else None
    house2 = _house_by_id(house2_id) if house2_id else None
    match = core.ChessMatch()
    _apply_fields(match, {
        'event_id': event_obj_id,
        'round': str(round_num),
        'match_number': match_number,
        'house1_id': house1_id,
        'house2_id': house2_id,
        'house1_name': house1['name'] if house1 else 'N/A',
        'house2_name': house2['name'] if house2 else 'N/A',
        'score1': 0,
        'score2': 0,
        'winner_id': None,
        'status': 'scheduled'
    })

    # A one-sided fixture is a walkover; a fully empty fixture is a dead slot.
    if house1_id and not house2_id:
        match.winner_id = house1_id
        match.status = 'completed'
    elif house2_id and not house1_id:
        match.winner_id = house2_id
        match.status = 'completed'
    elif not house1_id and not house2_id:
        match.status = 'completed'

    core.db.session.add(match)
    core.db.session.flush()
    _ensure_chess_boards(match)
    return match


def _chess_boards_by_match(matches):
    match_ids = [match['_id'] for match in matches]
    boards = {}
    if not match_ids:
        return boards
    rows = core.ChessBoard.query.filter(
        core.ChessBoard.match_id.in_(match_ids)
    ).order_by(core.ChessBoard.match_id, core.ChessBoard.board_number).all()
    for board in _rows_to_dicts(rows):
        boards.setdefault(board['match_id'], []).append(board)
    return boards


def _sync_chess_match_result(match):
    """Recompute score1/score2 and winner from the three board results.

    Board wins are 1 point, draws 0.5. A 1.5-1.5 team result needs a
    head-to-head tiebreak; any board edit clears the stored tiebreak.
    """
    boards = core.ChessBoard.query.filter_by(match_id=match.id).order_by(
        core.ChessBoard.board_number
    ).all()

    # Any board result change invalidates the previous tiebreak attempt.
    extra = dict(match.extra) if isinstance(match.extra, dict) else {}
    if 'chess_tiebreak' in extra:
        extra.pop('chess_tiebreak', None)
        match.extra = extra or None

    if not match.house1_id or not match.house2_id:
        return match.status == 'completed'

    score1 = sum(board.points1 or 0 for board in boards)
    score2 = sum(board.points2 or 0 for board in boards)
    match.score1 = float(score1)
    match.score2 = float(score2)

    finished = (
        len(boards) >= CHESS_BOARDS_PER_MATCH
        and all(board.result in CHESS_RESULTS for board in boards)
    )
    if not finished:
        match.winner_id = None
        match.status = 'pending'
    elif score1 > score2:
        match.winner_id = match.house1_id
        match.status = 'completed'
    elif score2 > score1:
        match.winner_id = match.house2_id
        match.status = 'completed'
    else:
        match.winner_id = None
        match.status = 'tiebreak_pending'
    return match.status == 'completed'


def _save_chess_boards(match, form, form_errors):
    # Editing any board invalidates the saved final ranking for this event.
    _clear_event_final_ranking(core.db.session.get(core.Event, match.event_id))
    boards = core.ChessBoard.query.filter_by(match_id=match.id).order_by(
        core.ChessBoard.board_number
    ).all()
    for board in boards:
        key = f"{match.id}_{board.board_number}"
        result = (form.get(f'result_{key}') or '').strip()

        if result and result not in CHESS_RESULTS:
            form_errors[key] = 'Each board must be 1-0, 0-1 or a 0.5-0.5 draw.'
            continue

        board.result = result or None
        if result == '1-0':
            board.points1 = 1
            board.points2 = 0
            board.status = 'completed'
        elif result == '0-1':
            board.points1 = 0
            board.points2 = 1
            board.status = 'completed'
        elif result == '0.5-0.5':
            board.points1 = 0.5
            board.points2 = 0.5
            board.status = 'completed'
        else:
            board.points1 = None
            board.points2 = None
            board.status = 'pending'

    _sync_chess_match_result(match)


def _record_chess_tiebreak(match, form):
    """Record the single head-to-head tiebreak game for a tied fixture.

    Returns a user-facing message. Raises ValueError for invalid input.
    Only the result is stored: player names are not required. A drawn
    tiebreak keeps the fixture pending and can be overwritten by the next
    attempt (no history is kept, per CORE decision).
    """
    if match.status != 'tiebreak_pending':
        raise ValueError('This fixture does not need a tiebreak.')

    result = (form.get(f'tiebreak_result_{match.id}') or '').strip()
    if result not in CHESS_RESULTS:
        raise ValueError('Tiebreak result must be 1-0, 0-1 or a 0.5-0.5 draw.')

    extra = dict(match.extra) if isinstance(match.extra, dict) else {}
    extra['chess_tiebreak'] = {'result': result}
    match.extra = extra

    if result == '0.5-0.5':
        match.winner_id = None
        match.status = 'tiebreak_pending'
        return 'Tiebreak drawn. Replay it with a new player.'

    match.winner_id = match.house1_id if result == '1-0' else match.house2_id
    match.status = 'completed'
    return 'Tiebreak saved.'


def _delete_chess_rounds(event_obj_id, rounds):
    round_values = [str(value) for value in rounds]
    matches = core.ChessMatch.query.filter(
        core.ChessMatch.event_id == event_obj_id,
        core.ChessMatch.round.in_(round_values)
    ).all()
    match_ids = [match.id for match in matches]
    if not match_ids:
        return
    core.ChessBoard.query.filter(core.ChessBoard.match_id.in_(match_ids)).delete(
        synchronize_session=False
    )
    core.ChessMatch.query.filter(core.ChessMatch.id.in_(match_ids)).delete(
        synchronize_session=False
    )


def _generate_chess_round2(event_obj_id):
    round1_matches = core.ChessMatch.query.filter_by(
        event_id=event_obj_id, round='1'
    ).order_by(core.ChessMatch.match_number).all()
    winners = [match.winner_id for match in round1_matches if match.winner_id]

    if len(winners) != 6:
        return False

    _delete_chess_rounds(event_obj_id, [2, 3])
    for index in range(0, 6, 2):
        _create_chess_match(event_obj_id, 2, index // 2 + 1, winners[index], winners[index + 1])
    core.db.session.commit()
    return True


def _generate_chess_round3(event_obj_id):
    round2_matches = core.ChessMatch.query.filter_by(
        event_id=event_obj_id, round='2'
    ).order_by(core.ChessMatch.match_number).all()

    winners = []
    for match in round2_matches:
        if match.winner_id and match.winner_id not in winners:
            winners.append(match.winner_id)

    if len(winners) != 3:
        return False

    _delete_chess_rounds(event_obj_id, [3])
    for index, (first, second) in enumerate(CHESS_PAIRINGS_ROUND3, start=1):
        _create_chess_match(event_obj_id, 3, index, winners[first], winners[second])
    core.db.session.commit()
    return True


def _chess_standings(event_obj_id):
    """Round-robin standings for display; final ranking stays a manual decision."""
    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3')
        .order_by(core.ChessMatch.match_number).all()
    )
    standings = {}

    for match in matches:
        house1_id = match.get('house1_id')
        house2_id = match.get('house2_id')
        for house_id in (house1_id, house2_id):
            if not house_id:
                continue
            if house_id not in standings:
                standings[house_id] = {
                    'house_id': house_id,
                    'team_wins': 0,
                    'team_losses': 0,
                    'board_points': 0.0,
                    'board_points_against': 0.0,
                    'head_to_head_wins': 0
                }

        if match.get('status') != 'completed':
            continue

        score1 = match.get('score1') or 0
        score2 = match.get('score2') or 0
        if house1_id:
            standings[house1_id]['board_points'] += score1
            standings[house1_id]['board_points_against'] += score2
        if house2_id:
            standings[house2_id]['board_points'] += score2
            standings[house2_id]['board_points_against'] += score1

        if match.get('winner_id') == house1_id:
            standings[house1_id]['team_wins'] += 1
            standings[house1_id]['head_to_head_wins'] += 1
            if house2_id:
                standings[house2_id]['team_losses'] += 1
        elif match.get('winner_id') == house2_id:
            standings[house2_id]['team_wins'] += 1
            standings[house2_id]['head_to_head_wins'] += 1
            if house1_id:
                standings[house1_id]['team_losses'] += 1

    ranked = list(standings.values())
    for row in ranked:
        row['board_diff'] = row['board_points'] - row['board_points_against']
        house = _house_by_id(row['house_id'])
        row['house_name'] = house['name'] if house else row['house_id']

    ranked.sort(key=lambda row: (
        -row['team_wins'],
        -row['head_to_head_wins'],
        -row['board_diff'],
        -row['board_points'],
        row['house_name']
    ))
    for index, row in enumerate(ranked, start=1):
        row['suggested_rank'] = index
    return ranked


def _chess_ranking_key(row):
    """Ranking criteria that decide 1st/2nd/3rd. House name is only display ordering."""
    return (
        row['team_wins'],
        row['head_to_head_wins'],
        row['board_diff'],
        row['board_points'],
    )


def _chess_has_ranking_tie(standings):
    keys = [_chess_ranking_key(row) for row in standings]
    return any(
        keys[index] == keys[index + 1]
        for index in range(len(keys) - 1)
    )


CHESS_POSITION_ORDER = ('1st', '2nd', '3rd')
CHESS_POSITIONS = {'1': '1st', '2': '2nd', '3': '3rd'}


def _chess_ranking_map_from_event(event):
    """Normalise stored chess_final_ranking into {house_id: '1st'|'2nd'|'3rd'}."""
    stored = event.get('chess_final_ranking') if isinstance(event, dict) else None
    if isinstance(stored, dict):
        return {
            house_id: position
            for house_id, position in stored.items()
            if position in CHESS_POSITION_ORDER
        }
    if isinstance(stored, list):
        return {
            house_id: CHESS_POSITION_ORDER[index]
            for index, house_id in enumerate(stored[:3])
            if house_id
        }
    return {}


def _apply_chess_ranking(event_obj_id, ranking_map):
    """Store the chosen final rank; House points are recomputed from events."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return False

    applied = []
    for house_id, position in ranking_map.items():
        player = _player_by_house(house_id)
        if not player:
            core.db.session.rollback()
            return False
        applied.append((house_id, position, player))

    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra['chess_final_ranking'] = ranking_map
    # Reuse the generic final-ranking map so equal ranks (e.g. three 1st)
    # award the same position points instead of being forced into 1/2/3.
    extra[FINAL_RANKING_KEY] = dict(ranking_map)
    event_model.extra = extra
    event_model.status = 2

    # Legacy podium columns are only used for the event list's winner label.
    ordered = sorted(applied, key=lambda item: CHESS_POSITION_ORDER.index(item[1]))
    event_model.manual_1st_player_id = ordered[0][2]['_id'] if len(ordered) > 0 else None
    event_model.manual_2nd_player_id = ordered[1][2]['_id'] if len(ordered) > 1 else None
    event_model.manual_3rd_player_id = ordered[2][2]['_id'] if len(ordered) > 2 else None

    core.db.session.commit()
    return True


def _save_chess_final_ranking(event_obj_id, ranking_map):
    return _apply_chess_ranking(event_obj_id, ranking_map)


def _reverse_chess_ranking(event_obj_id):
    """Clear the stored chess final ranking; points are recomputed from events."""
    event_model = core.db.session.get(core.Event, event_obj_id)
    if not event_model:
        return
    extra = dict(event_model.extra) if isinstance(event_model.extra, dict) else {}
    extra.pop('chess_final_ranking', None)
    extra.pop(FINAL_RANKING_KEY, None)
    event_model.extra = extra or None
    event_model.manual_1st_player_id = None
    event_model.manual_2nd_player_id = None
    event_model.manual_3rd_player_id = None
    event_model.status = 0


def _final4_needs_rebuild(event_obj_id):
    """True when the medal matches no longer match the current semifinal results."""
    semifinals = _general_matches(event_obj_id, 'sf')
    gold = next((m for m in _general_matches(event_obj_id, 'gold')), None)
    bronze = next((m for m in _general_matches(event_obj_id, 'bronze')), None)
    if not semifinals or not gold or not bronze:
        return False

    winners = [_match_winner_side_row(match) for match in semifinals]
    losers = [_match_loser_side_row(match) for match in semifinals]
    if not all(winners) or not all(losers):
        return False

    def side_keys(match):
        return {
            match.get('entrant1_id') or match.get('house1_id'),
            match.get('entrant2_id') or match.get('house2_id'),
        }

    expected_gold = {row.get('entrant_id') or row.get('house_id') for row in winners}
    expected_bronze = {row.get('entrant_id') or row.get('house_id') for row in losers}
    return side_keys(gold) != expected_gold or side_keys(bronze) != expected_bronze


@core.app.route('/<key>/management/general/<string:event_id>/final4/', methods=['GET', 'POST'])
@login_required
def management_general_final4(key, event_id):
    """Semifinals, 3rd-place match and final for the 14-player draw."""
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'general':
        flash('This page is only for General events', 'error')
        return redirect(url_for('management_events_list', key=key))

    plan = _draw_plan(event)
    semifinal_stage = formats.stage_by_key(plan, 'sf')
    if not semifinal_stage:
        flash('This event uses a round-robin final, not semifinals.', 'error')
        return redirect(url_for('management_general_round3', key=key, event_id=event_id))

    entrants = _event_entrants(event_obj_id)
    draw_mode = _event_draw_size(event) is not None
    entrant_labels = _entrant_labels(entrants) if entrants else {}
    form_errors = {}

    # Self-heal: Round 2 may be complete while the semifinals were never created
    # (for example after editing a Round 2 score). Skipped right after an
    # explicit clear, so the stage really stays empty until it is rebuilt.
    if request.method == 'GET' and request.args.get('cleared') != '1':
        semifinals = _general_matches(event_obj_id, 'sf')
        if not semifinals:
            round2 = _general_matches(event_obj_id, '2')
            if round2 and all(m.get('status') == 'completed' for m in round2):
                _generate_general_semifinals(event_obj_id)

    finalists, proposed_sf_pairs = _propose_semifinals(event_obj_id)
    finalists_by_key = {_winner_key(row): row for row in finalists}
    finalist_options = [
        {'key': _winner_key(row), 'label': row.get('label') or row.get('house_id')}
        for row in finalists
    ]
    existing_semifinals = _general_matches(event_obj_id, 'sf')
    if existing_semifinals:
        sf_rows = [
            {
                'index': index,
                'left': _side_key(match, 1),
                'right': _side_key(match, 2),
            }
            for index, match in enumerate(existing_semifinals, start=1)
        ]
    else:
        sf_rows = [
            {'index': index, 'left': _winner_key(left), 'right': _winner_key(right)}
            for index, (left, right) in enumerate(proposed_sf_pairs or [], start=1)
        ]

    if request.method == 'POST':
        if request.form.get('action') == 'clear_stage':
            _clear_general_stage(event_obj_id, 'sf')
            flash('Semifinals, medal matches and podium cleared. Round 1 and Round 2 are kept.', 'info')
            return redirect(url_for('management_general_final4', key=key, event_id=event_id,
                                    cleared=1))

        if request.form.get('action') == 'pair_semifinals':
            if len(finalists) != 4:
                flash('Round 2 must have exactly 4 winners before setting the semifinal pairings.', 'error')
                return redirect(request.url)
            submitted = _parse_manual_pairs(request.form, finalists_by_key, 2, False)
            if submitted is None:
                flash('Incomplete pairings: all four semifinalists must appear exactly once.', 'error')
                return redirect(request.url)
            pairs, _ = submitted
            _reverse_podium_points(event_obj_id)
            if _generate_general_semifinals(event_obj_id, manual_pairs=pairs):
                flash('Semifinal pairings saved.', 'success')
            else:
                flash('Unable to save the semifinal pairings.', 'error')
            return redirect(url_for('management_general_final4', key=key, event_id=event_id))

        if request.form.get('action') == 'rebuild_final4':
            _reverse_podium_points(event_obj_id)
            if _generate_general_semifinals(event_obj_id):
                flash('Semifinals rebuilt from Round 2. Re-enter the medal matches.', 'success')
            else:
                flash('Unable to rebuild: Round 2 must have exactly 4 winners.', 'error')
            return redirect(url_for('management_general_final4', key=key, event_id=event_id))

        _clear_event_final_ranking(core.db.session.get(core.Event, event_obj_id))
        core.db.session.commit()

        for round_key in ('sf', 'bronze', 'gold'):
            for match in _general_matches(event_obj_id, round_key):
                row = core.db.session.get(core.GeneralMatch, int(match['_id']))
                if row is None:
                    continue
                _apply_general_match_form(row, match, request.form, form_errors, event)
        core.db.session.commit()

        semifinals = _general_matches(event_obj_id, 'sf')
        if form_errors:
            flash(f'Not saved: {_error_summary(form_errors)}', 'error')
        elif semifinals and all(m.get('status') == 'completed' for m in semifinals) \
                and not _general_matches(event_obj_id, 'gold'):
            if _generate_general_medals(event_obj_id):
                flash('Semifinals complete! 3rd-place match and final generated.', 'success')
        if not form_errors:
            if _apply_final4_podium(event_obj_id):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Results saved. The podium is awarded once the final and the 3rd-place match are complete.', 'info')
        return redirect(url_for('management_general_final4', key=key, event_id=event_id))

    semifinals = _general_matches(event_obj_id, 'sf')
    bronze = next((m for m in _general_matches(event_obj_id, 'bronze')), None)
    gold = next((m for m in _general_matches(event_obj_id, 'gold')), None)
    round2 = _general_matches(event_obj_id, '2')
    round2_complete = bool(round2) and all(m.get('status') == 'completed' for m in round2)

    placements = event_placements(event)
    position_order = {'1st': 0, '2nd': 1, '3rd': 2}
    podium = []
    for row in sorted(placements, key=lambda item: position_order.get(item.get('position'), 9)):
        house = _house_by_id(row.get('house_id'))
        player_name = None
        if row.get('entrant_id'):
            entrant = _entrant_by_id(row['entrant_id'])
            player_name = ((entrant or {}).get('player_name') or '').strip() or None
        podium.append({
            'position': row['position'],
            'house_name': house['name'] if house else row.get('house_id'),
            'player_name': player_name,
        })

    return render_template('management_general_final4.html',
                           key=key,
                           event=event,
                           plan=plan,
                           draw_mode=draw_mode,
                           entrant_labels=entrant_labels,
                           round2_matches=round2,
                           round2_complete=round2_complete,
                           semifinals=semifinals,
                           bronze=bronze,
                           gold=gold,
                           sf_rows=sf_rows,
                           finalist_options=finalist_options,
                           can_pair_semis=len(finalists) == 4,
                           needs_rebuild=_final4_needs_rebuild(event_obj_id),
                           podium=podium,
                           form_errors=form_errors)


@core.app.route('/<key>/management/chess/<string:event_id>/round1/', methods=['GET', 'POST'])
@login_required
def management_chess_round1(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'chess':
        flash('This page is only for Chess events', 'error')
        return redirect(url_for('management_events_list', key=key))

    houses = _all_houses(core.House.name)
    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='1')
        .order_by(core.ChessMatch.match_number).all()
    )

    if request.method == 'POST':
        tiebreak_match_id = request.form.get('save_tiebreak')
        if tiebreak_match_id:
            match = (core.db.session.get(core.ChessMatch, int(tiebreak_match_id))
                     if tiebreak_match_id.isdigit() else None)
            if not match or match.event_id != event_obj_id or str(match.round) != '1':
                flash('Invalid tiebreak fixture.', 'error')
                return redirect(request.url)
            try:
                message = _record_chess_tiebreak(match, request.form)
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            core.db.session.commit()
            flash(message, 'success' if match.status == 'completed' else 'info')

            has_r2 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2').count() > 0
            if match.status == 'completed' and not has_r2:
                matches = _rows_to_dicts(
                    core.ChessMatch.query.filter_by(event_id=event_obj_id, round='1')
                    .order_by(core.ChessMatch.match_number).all()
                )
                if matches and all(m.get('status') == 'completed' for m in matches):
                    if _generate_chess_round2(event_obj_id):
                        flash('Round 1 complete. Round 2 fixtures generated.', 'success')
                        return redirect(url_for('management_chess_round2', key=key, event_id=event_id))
            return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

        if not matches:
            for index in range(1, 7):
                house1_id = request.form.get(f'match{index}_house1') or None
                house2_id = request.form.get(f'match{index}_house2') or None
                if house1_id and house1_id == house2_id:
                    flash('A House cannot be paired against itself.', 'error')
                    return redirect(request.url)
                _create_chess_match(event_obj_id, 1, index, house1_id, house2_id)
            core.db.session.commit()
            flash('Round 1 fixtures created. Enter the three board results for each fixture.', 'success')
            return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

        form_errors = {}
        match_rows = core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='1'
        ).order_by(core.ChessMatch.match_number).all()
        for match in match_rows:
            if not match.house1_id or not match.house2_id:
                continue
            _save_chess_boards(match, request.form, form_errors)
        core.db.session.commit()

        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round='1')
            .order_by(core.ChessMatch.match_number).all()
        )
        if form_errors:
            flash('Not saved: each board must be 1-0, 0-1 or a 0.5-0.5 draw.', 'error')
        elif matches and all(match.get('status') == 'completed' for match in matches):
            has_r2 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2').count() > 0
            if not has_r2 or request.form.get('rebuild_later'):
                if has_r2:
                    _reverse_chess_ranking(event_obj_id)
                if _generate_chess_round2(event_obj_id):
                    flash('Round 1 complete. Round 2 fixtures generated.', 'success')
                    return redirect(url_for('management_chess_round2', key=key, event_id=event_id))
                flash('Round 1 complete, but exactly 6 winning Houses are required for Round 2.', 'error')
            else:
                flash('Round 1 board results saved. Round 2/3 kept; tick "rebuild later rounds" to regenerate.', 'info')
        else:
            flash('Round 1 board results saved.', 'success')
        return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

    return render_template(
        'management_chess_round1.html',
        key=key,
        event=event,
        houses=houses,
        matches=matches,
        boards=_chess_boards_by_match(matches),
        board_count=CHESS_BOARDS_PER_MATCH,
        form_errors={},
        form_data={},
        has_later_rounds=core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='2').count() > 0
    )


@core.app.route('/<key>/management/chess/<string:event_id>/round2/', methods=['GET', 'POST'])
@login_required
def management_chess_round2(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'chess':
        flash('This page is only for Chess events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2')
        .order_by(core.ChessMatch.match_number).all()
    )

    if not matches:
        if _generate_chess_round2(event_obj_id):
            return redirect(url_for('management_chess_round2', key=key, event_id=event_id))
        flash('Round 2 has not been generated yet. Complete Round 1 first.', 'error')
        return redirect(url_for('management_chess_round1', key=key, event_id=event_id))

    if request.method == 'POST':
        tiebreak_match_id = request.form.get('save_tiebreak')
        if tiebreak_match_id:
            match = (core.db.session.get(core.ChessMatch, int(tiebreak_match_id))
                     if tiebreak_match_id.isdigit() else None)
            if not match or match.event_id != event_obj_id or str(match.round) != '2':
                flash('Invalid tiebreak fixture.', 'error')
                return redirect(request.url)
            try:
                message = _record_chess_tiebreak(match, request.form)
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            core.db.session.commit()
            flash(message, 'success' if match.status == 'completed' else 'info')

            has_r3 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3').count() > 0
            if match.status == 'completed' and not has_r3:
                matches = _rows_to_dicts(
                    core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2')
                    .order_by(core.ChessMatch.match_number).all()
                )
                if matches and all(m.get('status') == 'completed' for m in matches):
                    if _generate_chess_round3(event_obj_id):
                        flash('Round 2 complete. Round 3 generated.', 'success')
                        return redirect(url_for('management_chess_round3', key=key, event_id=event_id))
            return redirect(url_for('management_chess_round2', key=key, event_id=event_id))

        form_errors = {}
        match_rows = core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='2'
        ).order_by(core.ChessMatch.match_number).all()
        for match in match_rows:
            if not match.house1_id or not match.house2_id:
                continue
            _save_chess_boards(match, request.form, form_errors)
        core.db.session.commit()

        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round='2')
            .order_by(core.ChessMatch.match_number).all()
        )
        if form_errors:
            flash('Not saved: each board must be 1-0, 0-1 or a 0.5-0.5 draw.', 'error')
        elif matches and all(match.get('status') == 'completed' for match in matches):
            has_r3 = core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3').count() > 0
            if not has_r3 or request.form.get('rebuild_later'):
                if has_r3:
                    _reverse_chess_ranking(event_obj_id)
                if _generate_chess_round3(event_obj_id):
                    flash('Round 2 complete. Round 3 round-robin generated.', 'success')
                    return redirect(url_for('management_chess_round3', key=key, event_id=event_id))
                flash('Round 2 complete, but exactly 3 winning Houses are required for Round 3.', 'error')
            else:
                flash('Round 2 board results saved. Round 3 kept; tick "rebuild later rounds" to regenerate.', 'info')
        else:
            flash('Round 2 board results saved.', 'success')
        return redirect(url_for('management_chess_round2', key=key, event_id=event_id))

    return render_template(
        'management_chess_round2.html',
        key=key,
        event=event,
        matches=matches,
        boards=_chess_boards_by_match(matches),
        board_count=CHESS_BOARDS_PER_MATCH,
        form_errors={},
        form_data={},
        has_later_rounds=core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='3').count() > 0
    )


@core.app.route('/<key>/management/chess/<string:event_id>/round3/', methods=['GET', 'POST'])
@login_required
def management_chess_round3(key, event_id):
    event_obj_id = _parse_event_id(event_id)
    if event_obj_id is None:
        flash('Invalid event ID', 'error')
        return redirect(url_for('management_events_list', key=key))

    event = _event_by_id(event_id)
    if not event:
        flash('Event not found', 'error')
        return redirect(url_for('management_events_list', key=key))

    if event.get('event_type') != 'chess':
        flash('This page is only for Chess events', 'error')
        return redirect(url_for('management_events_list', key=key))

    matches = _rows_to_dicts(
        core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3')
        .order_by(core.ChessMatch.match_number).all()
    )

    if not matches:
        if _generate_chess_round3(event_obj_id):
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))
        flash('Round 3 has not been generated yet. Complete Round 2 first.', 'error')
        return redirect(url_for('management_chess_round2', key=key, event_id=event_id))

    if request.method == 'POST':
        ranking_fields = [field for field in request.form if field.startswith('rank_')]
        if ranking_fields:
            valid_ids = [row['house_id'] for row in _chess_standings(event_obj_id)]
            ranking_map = {}
            invalid = False

            for house_id in valid_ids:
                raw_rank = (request.form.get(f'rank_{house_id}') or '').strip()
                if raw_rank not in CHESS_POSITIONS:
                    invalid = True
                    break
                ranking_map[house_id] = CHESS_POSITIONS[raw_rank]

            if invalid or len(ranking_map) != len(valid_ids):
                flash('Choose 1st, 2nd or 3rd for every House. Equal ranks are allowed.', 'error')
                return redirect(request.url)

            if _save_chess_final_ranking(event_obj_id, ranking_map):
                flash('Final ranking saved and House points awarded.', 'success')
            else:
                flash('Final ranking saved, but House points could not be awarded automatically.', 'error')
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

        tiebreak_match_id = request.form.get('save_tiebreak')
        if tiebreak_match_id:
            match = (core.db.session.get(core.ChessMatch, int(tiebreak_match_id))
                     if tiebreak_match_id.isdigit() else None)
            if not match or match.event_id != event_obj_id or str(match.round) != '3':
                flash('Invalid tiebreak fixture.', 'error')
                return redirect(request.url)
            try:
                message = _record_chess_tiebreak(match, request.form)
            except ValueError as exc:
                core.db.session.rollback()
                flash(str(exc), 'error')
                return redirect(request.url)
            core.db.session.commit()
            flash(message, 'success' if match.status == 'completed' else 'info')
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

        form_errors = {}
        match_rows = core.ChessMatch.query.filter_by(
            event_id=event_obj_id, round='3'
        ).order_by(core.ChessMatch.match_number).all()
        for match in match_rows:
            if not match.house1_id or not match.house2_id:
                continue
            _save_chess_boards(match, request.form, form_errors)
        core.db.session.commit()

        if form_errors:
            flash('Not saved: each board must be 1-0, 0-1 or a 0.5-0.5 draw.', 'error')
            return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

        matches = _rows_to_dicts(
            core.ChessMatch.query.filter_by(event_id=event_obj_id, round='3')
            .order_by(core.ChessMatch.match_number).all()
        )
        all_completed = bool(matches) and all(
            match.get('status') == 'completed' for match in matches
        )
        standings = _chess_standings(event_obj_id)

        if all_completed and len(standings) >= 3:
            if _chess_has_ranking_tie(standings):
                flash('Round 3 complete. Some Houses are tied; please choose the final ranking manually.', 'info')
            else:
                auto_map = {
                    standings[0]['house_id']: '1st',
                    standings[1]['house_id']: '2nd',
                    standings[2]['house_id']: '3rd',
                }
                if _save_chess_final_ranking(event_obj_id, auto_map):
                    flash('Round 3 complete. Final ranking generated automatically and House points awarded.', 'success')
                else:
                    flash('Round 3 complete. Final ranking generated, but House points could not be awarded automatically.', 'error')
        else:
            flash('Round 3 board results saved.', 'success')
        return redirect(url_for('management_chess_round3', key=key, event_id=event_id))

    standings = _chess_standings(event_obj_id)
    all_completed = bool(matches) and all(
        match.get('status') == 'completed' for match in matches
    )
    has_tie = _chess_has_ranking_tie(standings)
    saved_ranking = _chess_ranking_map_from_event(event)

    # Unique ranking: apply it automatically. Only tied records need a manual choice.
    if all_completed and len(standings) >= 3 and not has_tie:
        auto_map = {
            standings[0]['house_id']: '1st',
            standings[1]['house_id']: '2nd',
            standings[2]['house_id']: '3rd',
        }
        if saved_ranking != auto_map:
            _save_chess_final_ranking(event_obj_id, auto_map)
            saved_ranking = auto_map
            event = _event_by_id(event_id)

    return render_template(
        'management_chess_round3.html',
        key=key,
        event=event,
        matches=matches,
        boards=_chess_boards_by_match(matches),
        board_count=CHESS_BOARDS_PER_MATCH,
        standings=standings,
        all_completed=all_completed,
        has_tie=has_tie,
        saved_ranking=saved_ranking,
        form_errors={},
        form_data={}
    )
