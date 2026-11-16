# formats.py - tournament draw plans derived from the number of entrants.
"""Draw plans for the 2026-11 schedule revision.

The rulebook used to run every bracket on 12 houses (6 -> 3 -> 3-team round
robin). The 2026 individual events are split by gender and use:

* 10 players (male):   5 matches -> 2 matches + 1 bye -> 3-player round robin
* 14 players (female): 7 matches -> 3 matches + 1 bye -> semifinals
                       -> 3rd place match + final

Instead of hard-coding those numbers per sport, a plan is derived from the draw
size. ``12`` stays the default so every pre-existing event keeps the old
behaviour byte for byte.
"""

DEFAULT_DRAW_SIZE = 12
SUPPORTED_DRAW_SIZES = (10, 12, 14)

# Individual sports that use the 10/14-player draw (2026 revision). An event for
# one of these sports is a draw even if no ``format`` was saved yet.
DRAW_GENERAL_TYPES = ('badminton', 'tennis', 'table_tennis', 'armwrestling')
DRAW_SIZE_BY_GENDER = {'Male': 10, 'Female': 14}

# Kayaking is a timed event, not a bracket, but it uses the same 10 male /
# 14 female participant split as the individual draw sports.
DRAW_EVENT_TYPES = ('general', 'kayaking')

# 2026-11-16: individual track & field and swimming events are also split by
# gender. The baseline is 12 houses; the all-girls houses (B3/C5) do not enter
# the male event, and their displaced female participants become extra slots in
# the female event, so male = 10 and female = 14.
TIMED_DRAW_SIZE_BY_GENDER = {'Male': 10, 'Female': 14}
TIMED_HEAT_LAYOUT = {10: (5, 5), 12: (4, 4, 4), 14: (5, 5, 5)}
TIMED_FINALS_LANES = 6
# Finals are seeded by qualifying place, matching the printed track sheets:
# lane 1 = 5th, lane 2 = 3rd, lane 3 = 1st, lane 4 = 2nd, lane 5 = 4th,
# lane 6 = 6th.
TIMED_FINAL_LANE_BY_RANK = {1: 3, 2: 4, 3: 2, 4: 5, 5: 1, 6: 6}


def is_swimming_relay(event):
    """True for the mixed 4x50 relay (a house team event, not an individual draw)."""
    if not isinstance(event, dict):
        return False
    if event.get('event_type') == 'swimming_relay':
        return True
    return (
        event.get('event_type') == 'swimming'
        and event.get('swimming_type') == 'relay'
    )


def timed_draw_size(event):
    """Draw size for individual timed events, or None for legacy/relay events.

    Only an explicitly Male/Female event gets the 10/14 model. A legacy Mixed
    event keeps the old 12-house page, which preserves every recorded result.
    """
    if not isinstance(event, dict):
        return None
    event_type = event.get('event_type')
    if event_type == 'track_field':
        return TIMED_DRAW_SIZE_BY_GENDER.get(event.get('gender'))
    if event_type in ('swimming', 'swimming_relay'):
        if is_swimming_relay(event):
            return None
        return TIMED_DRAW_SIZE_BY_GENDER.get(event.get('gender'))
    return None


def heat_lane_counts(draw_size, single_race=False):
    """Return the number of lanes in each heat.

    800 m is one race; every other timed event uses the printed 2/3-heat
    layout. ``12`` is the legacy layout so old events render byte for byte.
    """
    if single_race:
        try:
            return (max(int(draw_size), 1),)
        except (TypeError, ValueError):
            return (12,)
    try:
        size = int(draw_size)
    except (TypeError, ValueError):
        size = DEFAULT_DRAW_SIZE
    return TIMED_HEAT_LAYOUT.get(size, TIMED_HEAT_LAYOUT[DEFAULT_DRAW_SIZE])


def heat_slots(draw_size, single_race=False):
    """Return ``[(heat_number, lane_number), ...]`` in page order."""
    return [
        (heat_number, lane_number)
        for heat_number, lane_count in enumerate(
            heat_lane_counts(draw_size, single_race=single_race), start=1
        )
        for lane_number in range(1, lane_count + 1)
    ]


def _lane_has_participant(lane):
    return bool(lane.get('house_id') or lane.get('entrant_id'))


def _lane_key(lane):
    return lane.get('_id', id(lane))


def _time_key(lane):
    total = lane.get('time_total')
    return (total is None, total if total is not None else 0)


def track_qualifiers(heats, lanes=TIMED_FINALS_LANES):
    """Heat winners plus the fastest remaining runners, filling ``lanes``.

    This is the printed track rule: every heat winner advances, then the next
    fastest times fill the final. A two-heat male event therefore takes 2 heat
    winners + 4 fastest; a three-heat female event takes 3 + 3.
    """
    timed = [
        lane for lane in heats
        if _lane_has_participant(lane) and lane.get('time_total') is not None
    ]
    by_heat = {}
    for lane in timed:
        by_heat.setdefault(lane.get('heat_number') or 1, []).append(lane)

    heat_winners = [
        min(rows, key=lambda row: row['time_total'])
        for _, rows in sorted(by_heat.items())
    ]
    winner_keys = {_lane_key(winner) for winner in heat_winners}
    remaining = sorted(
        [lane for lane in timed if _lane_key(lane) not in winner_keys],
        key=_time_key,
    )
    need = max(0, lanes - len(heat_winners))
    fastest_next = remaining[:need]
    return heat_winners, fastest_next, heat_winners + fastest_next


def fastest_qualifiers(heats, lanes=TIMED_FINALS_LANES):
    """Fastest ``lanes`` participants overall (swimming prelims rule)."""
    timed = [
        lane for lane in heats
        if _lane_has_participant(lane) and lane.get('time_total') is not None
    ]
    return sorted(timed, key=_time_key)[:lanes]


def seed_final_lanes(qualifiers):
    """Return ``[(lane_number, row), ...]`` seeded by qualifying time."""
    ordered = sorted(qualifiers, key=_time_key)
    return [
        (TIMED_FINAL_LANE_BY_RANK.get(rank, rank), row)
        for rank, row in enumerate(ordered, start=1)
    ]

# Ordered pairs used by the 3-player round robin (matches 1, 2 and 3).
ROUND_ROBIN_PAIRINGS = ((0, 1), (0, 2), (1, 2))


def pair_round_with_bye(entrants, bye_index):
    """Return ``(pairs, bye_entry)`` for the 10/14-player Round 2.

    ``entrants`` are the qualifying entrants in bracket order. The printed
    bracket reserves the last slot for the bye. When ``bye_index`` points at a
    different entrant, that entrant moves to the last slot and the last entrant
    fills the vacated slot; every other pairing keeps its position, so the
    entrants after the bye no longer shift up one slot.

    Without a bye (``bye_index`` is ``None``/out of range) the entrants are
    paired in order and an odd last entrant is left unpaired (``None``).
    """
    ordered = list(entrants)
    if not ordered:
        return [], None
    if bye_index is None or bye_index < 0 or bye_index >= len(ordered):
        pairs = [
            (ordered[index], ordered[index + 1] if index + 1 < len(ordered) else None)
            for index in range(0, len(ordered), 2)
        ]
        return pairs, None

    last = len(ordered) - 1
    bye_entry = ordered[bye_index]
    if bye_index != last:
        ordered[bye_index], ordered[last] = ordered[last], ordered[bye_index]
    pairs = [(ordered[index], ordered[index + 1]) for index in range(0, last, 2)]
    return pairs, bye_entry


def default_draw_size(event):
    """Draw size implied by the sport and gender, or None for other events."""
    if not isinstance(event, dict) or event.get('event_type') not in DRAW_EVENT_TYPES:
        return None
    if event.get('event_type') == 'general':
        if event.get('general_type') not in DRAW_GENERAL_TYPES:
            return None
    return DRAW_SIZE_BY_GENDER.get(event.get('gender') or 'Mixed', DEFAULT_DRAW_SIZE)


def _pairs(key, label, entrants_in, matches, byes=0, source='winners'):
    return {
        'key': key,
        'label': label,
        'kind': 'pairs',
        'entrants_in': entrants_in,
        'matches': matches,
        'byes': byes,
        'entrants_out': matches + byes,
        'source': source,
    }


def _round_robin(key, label, entrants_in, matches):
    return {
        'key': key,
        'label': label,
        'kind': 'round_robin',
        'entrants_in': entrants_in,
        'matches': matches,
        'byes': 0,
        'entrants_out': entrants_in,
        'source': 'winners',
    }


def _plan_12():
    return {
        'draw_size': 12,
        'label': '12-house bracket (6 -> 3 -> round robin)',
        'stages': [
            _pairs('1', 'Round 1', 12, 6),
            _pairs('2', 'Round 2', 6, 3),
            _round_robin('3', 'Round Robin', 3, 3),
        ],
    }


def _plan_10():
    return {
        'draw_size': 10,
        'label': '10-player bracket (5 -> 2 + bye -> round robin)',
        'stages': [
            _pairs('1', 'Round 1', 10, 5),
            _pairs('2', 'Round 2', 5, 2, byes=1),
            _round_robin('3', 'Round Robin', 3, 3),
        ],
    }


def _plan_14():
    return {
        'draw_size': 14,
        'label': '14-player bracket (7 -> 3 + bye -> semifinals -> final)',
        'stages': [
            _pairs('1', 'Round 1', 14, 7),
            _pairs('2', 'Round 2', 7, 3, byes=1),
            _pairs('sf', 'Semifinals', 4, 2),
            _pairs('bronze', '3rd Place Match', 2, 1, source='losers'),
            _pairs('gold', 'Final', 2, 1),
        ],
    }


_PLANS = {
    10: _plan_10(),
    12: _plan_12(),
    14: _plan_14(),
}


def normalize_draw_size(value):
    """Return a supported draw size, falling back to the 12-house bracket."""
    try:
        size = int(value)
    except (TypeError, ValueError):
        return DEFAULT_DRAW_SIZE
    return size if size in _PLANS else DEFAULT_DRAW_SIZE


def plan_for(draw_size):
    """Return the stage plan for ``draw_size`` (defaults to the 12-house plan)."""
    return _PLANS[normalize_draw_size(draw_size)]


def plan_for_event(event, has_matches=False):
    """Return the event's plan.

    Uses the saved ``format.draw_size`` first, then the sport/gender default for
    individual draws that were created before the format field existed (only when
    the event has no fixtures yet), and finally the legacy 12-house plan.

    Management/public routes hand over a model dict with ``extra`` merged to the
    top level, so ``format`` is looked up in both places.
    """
    if not isinstance(event, dict):
        return _PLANS[DEFAULT_DRAW_SIZE]
    fmt = event.get('format')
    if not isinstance(fmt, dict):
        extra = event.get('extra')
        fmt = extra.get('format') if isinstance(extra, dict) else None
    size = fmt.get('draw_size') if isinstance(fmt, dict) else None
    if size:
        return plan_for(size)

    default_size = default_draw_size(event)
    if default_size is not None and not has_matches:
        return plan_for(default_size)
    return _PLANS[DEFAULT_DRAW_SIZE]


def stage_by_key(plan, key):
    for stage in plan['stages']:
        if stage['key'] == str(key):
            return stage
    return None


def stage_index(plan, key):
    for index, stage in enumerate(plan['stages']):
        if stage['key'] == str(key):
            return index
    return -1


def next_stage(plan, key):
    index = stage_index(plan, key)
    if index < 0 or index + 1 >= len(plan['stages']):
        return None
    return plan['stages'][index + 1]


def is_round_robin(plan, key):
    stage = stage_by_key(plan, key)
    return bool(stage and stage['kind'] == 'round_robin')


def total_matches(plan):
    return sum(stage['matches'] for stage in plan['stages'])
