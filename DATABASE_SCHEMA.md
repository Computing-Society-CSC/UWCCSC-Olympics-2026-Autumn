# Database Schema Map (olympics2026)

This document reflects the database structure **as used in code** (no extra assumptions).

## Database
- Name: `olympics2026`

## Collections

### `houses`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | string | Yes | House code (e.g., `A3`) |
| `name` | string | Yes |  |
| `color` | string | Yes | Hex color |
| `color_name` | string | Yes | Display name |
| `points` | int | Yes | Competition points |
| `participation_points` | int | Yes | Participation points |

---

### `players`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `name` | string | Yes |  |
| `house_id1` | string | Yes | House code |
| `house_id2` | string or null | Yes |  |
| `medals` | int | Yes |  |
| `created_at` | datetime | Yes |  |
| `gender` | string | No | `male` or `female` (used by some sports) |

---

### `events`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId or int | Yes | Mixed usage in code |
| `name` | string | Yes |  |
| `start_time` | string | Yes | `YYYY-MM-DD HH:MM` |
| `end_time` | string | Yes | `YYYY-MM-DD HH:MM` |
| `status` | int | Yes |  |
| `category` | string | Yes | `Individual`, `Team`, `House`, etc. |
| `description` | string | Yes |  |
| `location` | string | Yes |  |
| `event_type` | string | Yes | `general`, `knockout`, `team`, `individual`, `mixed`, `eating` |
| `created_at` | datetime | Yes |  |
| `manual_1st_player_id` | ObjectId or null | Yes | Manual winner |
| `manual_2nd_player_id` | ObjectId or null | Yes | Manual winner |
| `manual_3rd_player_id` | ObjectId or null | Yes | Manual winner |
| `knockout_players` | int | No | Knockout |
| `knockout_format` | string | No | Knockout |
| `final_type` | string | No | Knockout |
| `match_format` | string | No | Knockout/Individual/Team |
| `sport_type` | string | No | Knockout (badminton) |
| `rules` | object | No | Knockout/Individual/Eating |
| `team_sport` | string | No | Team |
| `game_duration` | string | No | Team |
| `players_on_court` | string | No | Team |
| `substitutions` | string | No | Team |
| `net_height` | string | No | Volleyball |
| `female_goals_double` | bool | No | Football |
| `all_girls_special` | bool | No | Football |
| `players_per_team` | string | No | Dodgeball/Tug of War |
| `var_challenge` | string | No | Dodgeball |
| `win_condition` | string | No | Tug of War / Arm Wrestling |
| `individual_type` | string | No | Individual |
| `gender` | string | No | Individual |
| `qualification` | string | No | Individual |
| `finalists` | int | No | Individual |
| `qualifying_format` | string | No | Darts |
| `qualifying_rounds` | int | No | Darts |
| `qualifying_darts` | int | No | Darts |
| `final_format` | string | No | Darts |
| `final_rule` | string | No | Darts |
| `mixed_type` | string | No | Mixed |
| `archery_darts_type` | string | No | Archery & Darts (`archery`, `darts`) |
| `general_type` | string | No | General bracket subtype |
| `eating_rounds` | int | No | Eating |
| `scoring_system` | string | No | Eating |
| `points_distribution` | string | No | Eating |

---

### `matches` (knockout bracket)

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId or int | Yes |  |
| `round` | int | Yes | 0–3 |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `created_at` | datetime | Yes |  |
| `winner_id` | ObjectId or null | No |  |
| `player1_id` | ObjectId or null | No |  |
| `player2_id` | ObjectId or null | No |  |
| `last_match1_id` | ObjectId or null | No |  |
| `last_match2_id` | ObjectId or null | No |  |
| `position` | int | No | Round 0 |
| `match_number` | int | No |  |
| `match_type` | string | No |  |
| `match_display` | string | No |  |

---

### `team_matches`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | string | Yes |  |
| `team1_id` | string | Yes | House code |
| `team2_id` | string | Yes | House code |
| `start_time` | string | Yes |  |
| `court` | string | Yes |  |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `winner_id` | string or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |
| `set_scores` | list[list[int]] | No | Optional set scores (badminton/tennis) |

---

### `individual_heats`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `heat_number` | int | Yes |  |
| `players` | list[ObjectId] | Yes |  |
| `results` | list[object] | Yes | `{player_id, time, rank}` |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `relay_teams`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `house_id` | string | Yes |  |
| `house_name` | string | Yes |  |
| `players` | list[object] | Yes | `{player_id, player_name, position}` |
| `lane` | int or string | Yes |  |
| `heat` | int or string | Yes |  |
| `result_time` | float or null | Yes |  |
| `disqualified` | bool | Yes |  |
| `rank` | int or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `mixed_teams`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `house_id` | string | Yes |  |
| `house_name` | string | Yes |  |
| `players` | list[object] | Yes | 2 players |
| `qualifying_score` | int | Yes |  |
| `qualifying_rank` | int or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |
| `result_time` | float | No | Kayak |
| `rank` | int | No | Kayak |
| `disqualified` | bool | No | Kayak |

---

### `mixed_finals`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | string | Yes | `semi_final_1`, `semi_final_2`, `bronze_final`, `gold_final` |
| `team1_id` | ObjectId or null | Yes |  |
| `team2_id` | ObjectId or null | Yes |  |
| `team1_name` | string | Yes |  |
| `team2_name` | string | Yes |  |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `winner_id` | ObjectId or null | Yes |  |
| `status` | string | Yes |  |

---

### `football_teams`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `house_id` | string | Yes |  |
| `house_name` | string | Yes |  |
| `players` | list[object] | Yes | `{player_id, player_name, gender, position}` |
| `is_all_girls` | bool | Yes |  |
| `round1_combined_with` | string or null | Yes |  |
| `round2_qualified` | bool | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `football_matches`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | int | Yes | 1–3 |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `female_goals1` | int | Yes |  |
| `female_goals2` | int | Yes |  |
| `total_score1` | int | Yes |  |
| `total_score2` | int | Yes |  |
| `winner_id` | string or null | Yes |  |
| `status` | string | Yes |  |
| `team1_id` | string | No |  |
| `team2_id` | string | No |  |
| `team1_name` | string | No |  |
| `team2_name` | string | No |  |
| `team1_is_all_girls` | bool | No |  |
| `team2_is_all_girls` | bool | No |  |
| `team1_house1_id` | string | No | Round 1 combined |
| `team1_house2_id` | string | No | Round 1 combined |
| `team2_house1_id` | string | No | Round 1 combined |
| `team2_house2_id` | string | No | Round 1 combined |
| `team1_house1_name` | string | No | Round 1 combined |
| `team1_house2_name` | string | No | Round 1 combined |
| `team2_house1_name` | string | No | Round 1 combined |
| `team2_house2_name` | string | No | Round 1 combined |
| `team1_players` | list[object] | No | Round 1 combined |
| `team2_players` | list[object] | No | Round 1 combined |
| `match_num` | int | No | Finals |
| `winner_house_ids` | list[string] | No | Round 1 combined |

---

### `dodgeball_teams`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `house_id` | string | Yes |  |
| `house_name` | string | Yes |  |
| `players` | list[object] | Yes | 20 players |
| `var_challenges_left` | int | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `dodgeball_matches`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | int | Yes |  |
| `team1_id` | string | Yes |  |
| `team2_id` | string | Yes |  |
| `team1_name` | string | Yes |  |
| `team2_name` | string | Yes |  |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `players_left1` | int | Yes |  |
| `players_left2` | int | Yes |  |
| `baseline_position` | string | Yes |  |
| `var_used1` | bool | Yes |  |
| `var_used2` | bool | Yes |  |
| `winner_id` | string or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |
| `match_index` | int | No | Finals |

---

### `tugofwar_teams`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `house_id` | string | Yes |  |
| `house_name` | string | Yes |  |
| `players` | list[object] | Yes |  |
| `female_count` | int | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `tugofwar_matches`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | int | Yes |  |
| `team1_id` | string | Yes |  |
| `team2_id` | string | Yes |  |
| `team1_name` | string | Yes |  |
| `team2_name` | string | Yes |  |
| `winner_id` | string or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `armwrestling_matches`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | int | Yes |  |
| `player1_id` | ObjectId or null | Yes |  |
| `player2_id` | ObjectId or null | Yes |  |
| `winner_id` | ObjectId or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `darts_qualifying`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `player_id` | ObjectId | Yes |  |
| `qualifying_score` | int | Yes |  |
| `status` | string | Yes |  |
| `rank` | int | No |  |
| `qualified` | bool | No |  |

---

### `darts_finals`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | string | Yes | `semi1`, `semi2`, `bronze`, `gold` |
| `player1_id` | ObjectId | Yes |  |
| `player2_id` | ObjectId | Yes |  |
| `score1` | int | Yes | Starts at 301 |
| `score2` | int | Yes | Starts at 301 |
| `winner_id` | ObjectId or null | Yes |  |
| `status` | string | Yes |  |

---

### `archery_darts_qualifying`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `house_id` | string | Yes |  |
| `house_name` | string | Yes |  |
| `score` | int | Yes |  |
| `rank` | int | No |  |
| `qualified` | bool | No | Top 4 |
| `status` | string | Yes |  |

---

### `archery_darts_finals`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | string | Yes | `semi1`, `semi2`, `bronze`, `gold` |
| `house1_id` | string or null | Yes |  |
| `house2_id` | string or null | Yes |  |
| `house1_name` | string | Yes |  |
| `house2_name` | string | Yes |  |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `winner_id` | string or null | Yes |  |
| `status` | string | Yes |  |

---

### `general_matches`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | int | Yes | 1, 2, 3 |
| `match_number` | int | Yes | Order matters |
| `house1_id` | string or null | Yes |  |
| `house2_id` | string or null | Yes |  |
| `house1_name` | string | Yes |  |
| `house2_name` | string | Yes |  |
| `score1` | int | Yes |  |
| `score2` | int | Yes |  |
| `winner_id` | string or null | Yes |  |
| `status` | string | Yes |  |
| `created_at` | datetime | Yes |  |

---

### `eating_rounds`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | ObjectId | Yes |  |
| `event_id` | ObjectId | Yes |  |
| `round` | int | Yes |  |
| `house_id` | string | Yes |  |
| `rank` | int | Yes |  |
| `points` | int | Yes |  |
| `status` | string | Yes |  |
