-- =============================================================================
-- UWCCSC Olympics 2026 - MySQL schema
-- Generated to match the SQLAlchemy models defined in backend/core.py.
-- Target: MySQL 5.7+ / 8.0 (JSON column type required).
--
-- Deprecated columns/tables kept for migration continuity and removed at the
-- end of this file: houses.points, events.mixed_type,
-- football_round1_matches.team1_houses/team2_houses, mixed_teams, mixed_finals.
--
-- Usage:
--   mysql -u <user> -p < database/schema_mysql.sql
-- or paste into a MySQL client.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS `olympics2026`
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_unicode_ci;

USE `olympics2026`;

-- -----------------------------------------------------------------------------
-- houses
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `houses` (
    `id`                   VARCHAR(8)   NOT NULL,
    `name`                 VARCHAR(80)  NOT NULL,
    `color`               VARCHAR(16)  NOT NULL DEFAULT '#133a55',
    `points`               DOUBLE       NOT NULL DEFAULT 0,
    `participation_points` DOUBLE       NOT NULL DEFAULT 0,
    `color_name`           VARCHAR(40)  NOT NULL DEFAULT 'House',
    PRIMARY KEY (`id`),
    UNIQUE KEY `ix_houses_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- players
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `players` (
    `id`         VARCHAR(36)  NOT NULL,
    `name`       VARCHAR(120) NOT NULL,
    `medals`     INT          NOT NULL DEFAULT 0,
    `house_id1`  VARCHAR(8)   NOT NULL,
    `house_id2`  VARCHAR(8)   NULL,
    `created_at` DATETIME     NOT NULL,
    PRIMARY KEY (`id`),
    KEY `ix_players_name` (`name`),
    KEY `ix_players_house_id1` (`house_id1`),
    KEY `ix_players_house_id2` (`house_id2`),
    CONSTRAINT `fk_players_house1` FOREIGN KEY (`house_id1`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_players_house2` FOREIGN KEY (`house_id2`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- events
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `events` (
    `id`                    INT          NOT NULL AUTO_INCREMENT,
    `name`                  VARCHAR(180) NOT NULL,
    `start_time`            DATETIME     NOT NULL,
    `end_time`             DATETIME      NOT NULL,
    `status`                INT          NOT NULL DEFAULT 0,
    `category`              VARCHAR(40)  NOT NULL DEFAULT 'Individual',
    `location`              VARCHAR(120) NOT NULL DEFAULT 'TBD',
    `event_type`            VARCHAR(40)  NOT NULL DEFAULT 'general',
    `mixed_type`            VARCHAR(40)  NULL,
    `archery_darts_type`    VARCHAR(40)  NULL,
    `general_type`          VARCHAR(40)  NULL,
    `track_field_type`      VARCHAR(40)  NULL,
    `qualification`         VARCHAR(120) NULL,
    `manual_1st_player_id`  VARCHAR(36)  NULL,
    `manual_2nd_player_id`  VARCHAR(36)  NULL,
    `manual_3rd_player_id`  VARCHAR(36)  NULL,
    `extra`                 JSON         NULL,
    `created_at`            DATETIME     NOT NULL,
    PRIMARY KEY (`id`),
    KEY `ix_events_start_time` (`start_time`),
    KEY `ix_events_end_time` (`end_time`),
    KEY `ix_events_status` (`status`),
    KEY `ix_events_event_type` (`event_type`),
    CONSTRAINT `fk_events_player1` FOREIGN KEY (`manual_1st_player_id`) REFERENCES `players` (`id`),
    CONSTRAINT `fk_events_player2` FOREIGN KEY (`manual_2nd_player_id`) REFERENCES `players` (`id`),
    CONSTRAINT `fk_events_player3` FOREIGN KEY (`manual_3rd_player_id`) REFERENCES `players` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- settings
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `settings` (
    `key`   VARCHAR(80) NOT NULL,
    `value` TEXT        NULL,
    PRIMARY KEY (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- Timed-lane result tables (share the same column set, plus their own id)
--   track_field_heats, track_field_finals, swimming_heats,
--   swimming_finals, kayaking_results
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `track_field_heats` (
    `id`           INT         NOT NULL AUTO_INCREMENT,
    `event_id`     INT         NOT NULL,
    `heat_number`  INT         NULL,
    `lane_number`  INT         NOT NULL,
    `house_id`     VARCHAR(8)  NULL,
    `minutes`      INT         NULL,
    `seconds`      DOUBLE      NULL,
    `time_total`   DOUBLE      NULL,
    `rank`         INT         NULL,
    `status`       VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`        JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_track_field_heats_event_id` (`event_id`),
    KEY `ix_track_field_heats_house_id` (`house_id`),
    CONSTRAINT `fk_track_field_heats_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_track_field_heats_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `track_field_finals` (
    `id`           INT         NOT NULL AUTO_INCREMENT,
    `event_id`     INT         NOT NULL,
    `heat_number`  INT         NULL,
    `lane_number`  INT         NOT NULL,
    `house_id`     VARCHAR(8)  NULL,
    `minutes`      INT         NULL,
    `seconds`      DOUBLE      NULL,
    `time_total`   DOUBLE      NULL,
    `rank`         INT         NULL,
    `status`       VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`        JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_track_field_finals_event_id` (`event_id`),
    KEY `ix_track_field_finals_house_id` (`house_id`),
    CONSTRAINT `fk_track_field_finals_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_track_field_finals_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `swimming_heats` (
    `id`           INT         NOT NULL AUTO_INCREMENT,
    `event_id`     INT         NOT NULL,
    `heat_number`  INT         NULL,
    `lane_number`  INT         NOT NULL,
    `house_id`     VARCHAR(8)  NULL,
    `minutes`      INT         NULL,
    `seconds`      DOUBLE      NULL,
    `time_total`   DOUBLE      NULL,
    `rank`         INT         NULL,
    `status`       VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`        JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_swimming_heats_event_id` (`event_id`),
    KEY `ix_swimming_heats_house_id` (`house_id`),
    CONSTRAINT `fk_swimming_heats_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_swimming_heats_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `swimming_finals` (
    `id`           INT         NOT NULL AUTO_INCREMENT,
    `event_id`     INT         NOT NULL,
    `heat_number`  INT         NULL,
    `lane_number`  INT         NOT NULL,
    `house_id`     VARCHAR(8)  NULL,
    `minutes`      INT         NULL,
    `seconds`      DOUBLE      NULL,
    `time_total`   DOUBLE      NULL,
    `rank`         INT         NULL,
    `status`       VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`        JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_swimming_finals_event_id` (`event_id`),
    KEY `ix_swimming_finals_house_id` (`house_id`),
    CONSTRAINT `fk_swimming_finals_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_swimming_finals_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `kayaking_results` (
    `id`           INT         NOT NULL AUTO_INCREMENT,
    `event_id`     INT         NOT NULL,
    `heat_number`  INT         NULL,
    `lane_number`  INT         NOT NULL,
    `house_id`     VARCHAR(8)  NULL,
    `minutes`      INT         NULL,
    `seconds`      DOUBLE      NULL,
    `time_total`   DOUBLE      NULL,
    `rank`         INT         NULL,
    `status`       VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`        JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_kayaking_results_event_id` (`event_id`),
    KEY `ix_kayaking_results_house_id` (`house_id`),
    CONSTRAINT `fk_kayaking_results_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_kayaking_results_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- track_field_long_jump
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `track_field_long_jump` (
    `id`        INT         NOT NULL AUTO_INCREMENT,
    `event_id`  INT         NOT NULL,
    `house_id`  VARCHAR(8)  NULL,
    `attempt1`  DOUBLE      NULL,
    `attempt2`  DOUBLE      NULL,
    `attempt3`  DOUBLE      NULL,
    `best`      DOUBLE      NULL,
    `rank`      INT         NULL,
    `status`    VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`     JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_track_field_long_jump_event_id` (`event_id`),
    KEY `ix_track_field_long_jump_house_id` (`house_id`),
    CONSTRAINT `fk_track_field_long_jump_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_track_field_long_jump_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- Match tables (share the same column set, plus their own id)
--   general_matches, football_round1_matches,
--   football_round2_matches, football_round3_matches
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `general_matches` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `event_id`      INT         NOT NULL,
    `match_number`  INT         NOT NULL,
    `round`         VARCHAR(20) NULL,
    `house1_id`     VARCHAR(8)  NULL,
    `house2_id`     VARCHAR(8)  NULL,
    `house1_name`   VARCHAR(80) NULL,
    `house2_name`   VARCHAR(80) NULL,
    `score1`        INT         NULL,
    `score2`        INT         NULL,
    `left1`         INT         NULL,
    `left2`         INT         NULL,
    `winner_id`     VARCHAR(8)  NULL,
    `set_scores`    JSON        NULL,
    `status`        VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`         JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_general_matches_event_id` (`event_id`),
    KEY `ix_general_matches_house1_id` (`house1_id`),
    KEY `ix_general_matches_house2_id` (`house2_id`),
    KEY `ix_general_matches_winner_id` (`winner_id`),
    CONSTRAINT `fk_general_matches_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_general_matches_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_general_matches_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_general_matches_winner` FOREIGN KEY (`winner_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `football_round1_matches` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `event_id`      INT         NOT NULL,
    `match_number`  INT         NOT NULL,
    `round`         VARCHAR(20) NULL,
    `house1_id`     VARCHAR(8)  NULL,
    `house2_id`     VARCHAR(8)  NULL,
    `house1_name`   VARCHAR(80) NULL,
    `house2_name`   VARCHAR(80) NULL,
    `score1`        INT         NULL,
    `score2`        INT         NULL,
    `left1`         INT         NULL,
    `left2`         INT         NULL,
    `winner_id`     VARCHAR(8)  NULL,
    `set_scores`    JSON        NULL,
    `status`        VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`         JSON        NULL,
    `team1_houses`  JSON        NULL,
    `team2_houses`  JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_football_round1_matches_event_id` (`event_id`),
    KEY `ix_football_round1_matches_house1_id` (`house1_id`),
    KEY `ix_football_round1_matches_house2_id` (`house2_id`),
    KEY `ix_football_round1_matches_winner_id` (`winner_id`),
    CONSTRAINT `fk_football_round1_matches_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_football_round1_matches_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_football_round1_matches_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_football_round1_matches_winner` FOREIGN KEY (`winner_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `football_round2_matches` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `event_id`      INT         NOT NULL,
    `match_number`  INT         NOT NULL,
    `round`         VARCHAR(20) NULL,
    `house1_id`     VARCHAR(8)  NULL,
    `house2_id`     VARCHAR(8)  NULL,
    `house1_name`   VARCHAR(80) NULL,
    `house2_name`   VARCHAR(80) NULL,
    `score1`        INT         NULL,
    `score2`        INT         NULL,
    `left1`         INT         NULL,
    `left2`         INT         NULL,
    `winner_id`     VARCHAR(8)  NULL,
    `set_scores`    JSON        NULL,
    `status`        VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`         JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_football_round2_matches_event_id` (`event_id`),
    KEY `ix_football_round2_matches_house1_id` (`house1_id`),
    KEY `ix_football_round2_matches_house2_id` (`house2_id`),
    KEY `ix_football_round2_matches_winner_id` (`winner_id`),
    CONSTRAINT `fk_football_round2_matches_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_football_round2_matches_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_football_round2_matches_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_football_round2_matches_winner` FOREIGN KEY (`winner_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `football_round3_matches` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `event_id`      INT         NOT NULL,
    `match_number`  INT         NOT NULL,
    `round`         VARCHAR(20) NULL,
    `house1_id`     VARCHAR(8)  NULL,
    `house2_id`     VARCHAR(8)  NULL,
    `house1_name`   VARCHAR(80) NULL,
    `house2_name`   VARCHAR(80) NULL,
    `score1`        INT         NULL,
    `score2`        INT         NULL,
    `left1`         INT         NULL,
    `left2`         INT         NULL,
    `winner_id`     VARCHAR(8)  NULL,
    `set_scores`    JSON        NULL,
    `status`        VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`         JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_football_round3_matches_event_id` (`event_id`),
    KEY `ix_football_round3_matches_house1_id` (`house1_id`),
    KEY `ix_football_round3_matches_house2_id` (`house2_id`),
    KEY `ix_football_round3_matches_winner_id` (`winner_id`),
    CONSTRAINT `fk_football_round3_matches_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_football_round3_matches_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_football_round3_matches_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_football_round3_matches_winner` FOREIGN KEY (`winner_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- eating_rounds
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `eating_rounds` (
    `id`          INT         NOT NULL AUTO_INCREMENT,
    `event_id`    INT         NOT NULL,
    `result_type` VARCHAR(40) NULL,
    `round`       INT         NULL,
    `rank`        INT         NOT NULL,
    `house_id`    VARCHAR(8)  NOT NULL,
    `points`      INT         NULL,
    `status`      VARCHAR(20) NOT NULL DEFAULT 'completed',
    `extra`       JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_eating_rounds_event_id` (`event_id`),
    KEY `ix_eating_rounds_result_type` (`result_type`),
    KEY `ix_eating_rounds_house_id` (`house_id`),
    CONSTRAINT `fk_eating_rounds_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_eating_rounds_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- archery_darts_qualifying
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `archery_darts_qualifying` (
    `id`        INT         NOT NULL AUTO_INCREMENT,
    `event_id`  INT         NOT NULL,
    `house_id`  VARCHAR(8)  NOT NULL,
    `score`     DOUBLE      NULL,
    `rank`      INT         NULL,
    `status`    VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`     JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_archery_darts_qualifying_event_id` (`event_id`),
    KEY `ix_archery_darts_qualifying_house_id` (`house_id`),
    CONSTRAINT `fk_archery_darts_qualifying_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_archery_darts_qualifying_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- archery_darts_finals (match table)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `archery_darts_finals` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `event_id`      INT         NOT NULL,
    `match_number`  INT         NOT NULL,
    `round`         VARCHAR(20) NULL,
    `house1_id`     VARCHAR(8)  NULL,
    `house2_id`     VARCHAR(8)  NULL,
    `house1_name`   VARCHAR(80) NULL,
    `house2_name`   VARCHAR(80) NULL,
    `score1`        INT         NULL,
    `score2`        INT         NULL,
    `left1`         INT         NULL,
    `left2`         INT         NULL,
    `winner_id`     VARCHAR(8)  NULL,
    `set_scores`    JSON        NULL,
    `status`        VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`         JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_archery_darts_finals_event_id` (`event_id`),
    KEY `ix_archery_darts_finals_house1_id` (`house1_id`),
    KEY `ix_archery_darts_finals_house2_id` (`house2_id`),
    KEY `ix_archery_darts_finals_winner_id` (`winner_id`),
    CONSTRAINT `fk_archery_darts_finals_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_archery_darts_finals_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_archery_darts_finals_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_archery_darts_finals_winner` FOREIGN KEY (`winner_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- mixed_teams
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `mixed_teams` (
    `id`        INT          NOT NULL AUTO_INCREMENT,
    `event_id`  INT          NULL,
    `name`      VARCHAR(120) NULL,
    `payload`   JSON         NULL,
    PRIMARY KEY (`id`),
    KEY `ix_mixed_teams_event_id` (`event_id`),
    CONSTRAINT `fk_mixed_teams_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- mixed_finals
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `mixed_finals` (
    `id`        INT  NOT NULL AUTO_INCREMENT,
    `event_id`  INT  NULL,
    `payload`   JSON NULL,
    PRIMARY KEY (`id`),
    KEY `ix_mixed_finals_event_id` (`event_id`),
    CONSTRAINT `fk_mixed_finals_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- End of schema. Houses/players are also auto-seeded by core.init_default_data()
-- on first application start.
-- =============================================================================

-- =============================================================================
-- 2026 schema change: add the gold Domus house (id = P3).
-- -----------------------------------------------------------------------------
-- Keep 12 houses; tournament and advancement rules are unchanged. Startup only seeds missing
-- houses and players, so it does not remove old data. If F0 Faculty Team existed, run the
-- idempotent cleanup below.
-- =============================================================================

-- Select the database before running this section to avoid Workbench Error 1046,
-- or double-click olympics2026 under SCHEMAS.
USE `olympics2026`;

-- 1) Clear winner references to F0 players first; otherwise the
--    events.manual_*_player_id foreign keys block player deletion.
UPDATE `events` e
JOIN `players` p
    ON p.`house_id1` = 'F0' OR p.`house_id2` = 'F0'
SET e.`manual_1st_player_id` = IF(e.`manual_1st_player_id` = p.`id`, NULL, e.`manual_1st_player_id`),
    e.`manual_2nd_player_id` = IF(e.`manual_2nd_player_id` = p.`id`, NULL, e.`manual_2nd_player_id`),
    e.`manual_3rd_player_id` = IF(e.`manual_3rd_player_id` = p.`id`, NULL, e.`manual_3rd_player_id`)
WHERE p.`id` IN (e.`manual_1st_player_id`, e.`manual_2nd_player_id`, e.`manual_3rd_player_id`);

-- 2) Delete F0 player records.
DELETE FROM `players` WHERE `house_id1` = 'F0' OR `house_id2` = 'F0';

-- 3) Delete Faculty Team.
DELETE FROM `houses` WHERE `id` = 'F0';

-- 4) Normalize the house id to 'P3' to match A3, B3, and C6.
--    utf8mb4_unicode_ci treats 'p3' and 'P3' as the same primary key, so UPDATE and
--    ON DUPLICATE KEY UPDATE preserve the stored case. REPLACE removes the conflicting row
--    before insertion, allowing uppercase 'P3'. Back up recorded results first because this
--    section rebuilds the Domus row.
SET FOREIGN_KEY_CHECKS = 0;

REPLACE INTO `houses` (`id`, `name`, `color`, `points`, `participation_points`, `color_name`)
VALUES ('P3', 'Domus', '#D4AF37', 0, 0, 'Gold');

UPDATE `players`
SET `house_id1` = 'P3', `name` = 'P3 Domus'
WHERE `house_id1` IN ('p3', 'P3');

SET FOREIGN_KEY_CHECKS = 1;

-- =============================================================================
-- Schema change: 2026-11-03
-- Add Chess (3-board team matches).
-- -----------------------------------------------------------------------------
-- New event_type = 'chess':
--   12 Houses -> 6 fixtures -> 3 fixtures -> 3-team round robin.
--   Each fixture plays Board 1 / 2 / 3 against the opposite board.
--   Board win = 1 point, board loss = 0; draws are not allowed.
--   The final 1st/2nd/3rd order is stored in events.extra JSON and may contain
--   equal ranks (for example, all three Houses can be marked 1st).
-- Both tables use IF NOT EXISTS, so this section is safe to run repeatedly.
-- =============================================================================

USE `olympics2026`;

-- chess_matches: one House-vs-House fixture. score1/score2 = boards won (0-3).
CREATE TABLE IF NOT EXISTS `chess_matches` (
    `id`            INT         NOT NULL AUTO_INCREMENT,
    `event_id`      INT         NOT NULL,
    `match_number`  INT         NOT NULL,
    `round`         VARCHAR(20) NULL,
    `house1_id`     VARCHAR(8)  NULL,
    `house2_id`     VARCHAR(8)  NULL,
    `house1_name`   VARCHAR(80) NULL,
    `house2_name`   VARCHAR(80) NULL,
    `score1`        INT         NULL,
    `score2`        INT         NULL,
    `left1`         INT         NULL,
    `left2`         INT         NULL,
    `winner_id`     VARCHAR(8)  NULL,
    `set_scores`    JSON        NULL,
    `status`        VARCHAR(20) NOT NULL DEFAULT 'pending',
    `extra`         JSON        NULL,
    PRIMARY KEY (`id`),
    KEY `ix_chess_matches_event_id` (`event_id`),
    KEY `ix_chess_matches_house1_id` (`house1_id`),
    KEY `ix_chess_matches_house2_id` (`house2_id`),
    KEY `ix_chess_matches_winner_id` (`winner_id`),
    CONSTRAINT `fk_chess_matches_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_chess_matches_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_chess_matches_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_chess_matches_winner` FOREIGN KEY (`winner_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- chess_boards: one board (1-3) inside a fixture.
-- result is '1-0' or '0-1' (no draws); points1/points2 hold the board points.
-- player1_name / player2_name are optional legacy columns and are not required
-- by the management UI.
CREATE TABLE IF NOT EXISTS `chess_boards` (
    `id`            INT          NOT NULL AUTO_INCREMENT,
    `match_id`      INT          NOT NULL,
    `board_number`  INT          NOT NULL,
    `player1_name`  VARCHAR(120) NULL,
    `player2_name`  VARCHAR(120) NULL,
    `house1_id`     VARCHAR(8)   NULL,
    `house2_id`     VARCHAR(8)   NULL,
    `result`        VARCHAR(8)   NULL,
    `points1`       INT          NULL,
    `points2`       INT          NULL,
    `status`        VARCHAR(20)  NOT NULL DEFAULT 'pending',
    `extra`         JSON         NULL,
    PRIMARY KEY (`id`),
    KEY `ix_chess_boards_match_id` (`match_id`),
    KEY `ix_chess_boards_house1_id` (`house1_id`),
    KEY `ix_chess_boards_house2_id` (`house2_id`),
    CONSTRAINT `fk_chess_boards_match` FOREIGN KEY (`match_id`) REFERENCES `chess_matches` (`id`),
    CONSTRAINT `fk_chess_boards_house1` FOREIGN KEY (`house1_id`) REFERENCES `houses` (`id`),
    CONSTRAINT `fk_chess_boards_house2` FOREIGN KEY (`house2_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- Schema change: 2026-11-05
-- Fixes for info/Known_Issues_2026.md (P0-3 / P1-7 / P1-20 / P3-30 / P3-31)
-- -----------------------------------------------------------------------------
-- 1) events.gender: explicit Male / Female / Mixed value for individual events.
--    It replaces the old "match the word male in the event name" check when
--    applying the B3/C5 placement multiplier.
-- 2) players.medals: removed because medals are not tracked in this system.
-- 3) houses.points: removed; rankings are recomputed from event results.
-- 4) events.mixed_type: unused legacy column.
-- 5) football_round1_matches.team1_houses / team2_houses: unused after the
--    12 -> 6 -> 3 football redesign.
-- 6) mixed_teams / mixed_finals: unused legacy tables.
--
-- The checks below make this section safe to run on both a fresh schema and an
-- existing database (ADD/DROP COLUMN are skipped when already applied).
-- =============================================================================

USE `olympics2026`;

-- 1) events.gender
SET @has_gender := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'events'
      AND COLUMN_NAME = 'gender'
);
SET @sql := IF(
    @has_gender = 0,
    'ALTER TABLE `events` ADD COLUMN `gender` VARCHAR(10) NULL AFTER `category`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 2) players.medals
SET @has_medals := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'players'
      AND COLUMN_NAME = 'medals'
);
SET @sql := IF(
    @has_medals > 0,
    'ALTER TABLE `players` DROP COLUMN `medals`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 3) houses.points
SET @has_house_points := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'houses'
      AND COLUMN_NAME = 'points'
);
SET @sql := IF(
    @has_house_points > 0,
    'ALTER TABLE `houses` DROP COLUMN `points`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 4) events.mixed_type
SET @has_mixed_type := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'events'
      AND COLUMN_NAME = 'mixed_type'
);
SET @sql := IF(
    @has_mixed_type > 0,
    'ALTER TABLE `events` DROP COLUMN `mixed_type`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 5) football_round1_matches.team1_houses / team2_houses
SET @has_team1_houses := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'football_round1_matches'
      AND COLUMN_NAME = 'team1_houses'
);
SET @sql := IF(
    @has_team1_houses > 0,
    'ALTER TABLE `football_round1_matches` DROP COLUMN `team1_houses`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_team2_houses := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'football_round1_matches'
      AND COLUMN_NAME = 'team2_houses'
);
SET @sql := IF(
    @has_team2_houses > 0,
    'ALTER TABLE `football_round1_matches` DROP COLUMN `team2_houses`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 6) mixed_teams / mixed_finals
DROP TABLE IF EXISTS `mixed_finals`;
DROP TABLE IF EXISTS `mixed_teams`;

-- =============================================================================
-- Schema change: 2026-11-05
-- Chess: individual draws (0.5) and a head-to-head tiebreak.
-- -----------------------------------------------------------------------------
-- Chess matches/boards now store half points, so score1/score2 and points1/2
-- must be FLOAT. No new table is needed: the single tiebreak attempt is stored
-- in chess_matches.extra JSON under "chess_tiebreak" (no history kept).
-- Safe to run more than once; MODIFY is idempotent.
-- =============================================================================

USE `olympics2026`;

ALTER TABLE `chess_matches`
    MODIFY `score1` FLOAT NULL,
    MODIFY `score2` FLOAT NULL;

ALTER TABLE `chess_boards`
    MODIFY `points1` FLOAT NULL,
    MODIFY `points2` FLOAT NULL;

-- =============================================================================
-- Schema change: 2026-11-05
-- Track & Field relay: record the optional run-up-zone +5s penalty.
-- -----------------------------------------------------------------------------
-- penalty is seconds added to time_total. Existing rows default to 0.
-- The information_schema guards make this section safe to re-run.
-- =============================================================================

SET @sql = IF(
    (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE()
       AND TABLE_NAME = 'track_field_heats'
       AND COLUMN_NAME = 'penalty') = 0,
    'ALTER TABLE `track_field_heats` ADD COLUMN `penalty` FLOAT NOT NULL DEFAULT 0',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql = IF(
    (SELECT COUNT(*) FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE()
       AND TABLE_NAME = 'track_field_finals'
       AND COLUMN_NAME = 'penalty') = 0,
    'ALTER TABLE `track_field_finals` ADD COLUMN `penalty` FLOAT NOT NULL DEFAULT 0',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- =============================================================================
-- Schema change: 2026-11-08
-- Individual draws (10 / 14 players) and entrant-level placements.
-- -----------------------------------------------------------------------------
-- Why: the 2026 schedule splits badminton / tennis / table tennis / arm
-- wrestling into Male (10 players) and Female (14 players) events. A draw slot
-- is a player, not a house: an all-girls house may enter two players, and two
-- players from the same house are ranked and scored separately (confirmed
-- 2026-11-08). That cannot be stored as events.extra['final_ranking'] =
-- {house_id: position}, so this change adds:
--
--   1) event_entrants   - one row per draw slot (10, 12 or 14 per event)
--   2) event_placements - one row per 1st/2nd/3rd place, entrant-aware
--   3) general_matches.entrant1_id / entrant2_id - which slot played which
--
-- Legacy 12-house events keep working unchanged: they simply have no rows in
-- event_entrants. Safe to run more than once (IF NOT EXISTS + guarded ALTER).
-- =============================================================================

USE `olympics2026`;

CREATE TABLE IF NOT EXISTS `event_entrants` (
    `id`          INT          NOT NULL AUTO_INCREMENT,
    `event_id`    INT          NOT NULL,
    `slot_no`     INT          NOT NULL,
    `house_id`    VARCHAR(8)   NOT NULL,
    `player_name` VARCHAR(120) NULL,
    `seed`        INT          NULL,
    `status`      VARCHAR(20)  NOT NULL DEFAULT 'active',
    `extra`       JSON         NULL,
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_event_entrants_event_slot` (`event_id`, `slot_no`),
    KEY `ix_event_entrants_event_id` (`event_id`),
    KEY `ix_event_entrants_house_id` (`house_id`),
    CONSTRAINT `fk_event_entrants_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_event_entrants_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `event_placements` (
    `id`         INT          NOT NULL AUTO_INCREMENT,
    `event_id`   INT          NOT NULL,
    `position`   VARCHAR(8)   NOT NULL,
    `entrant_id` INT          NULL,
    `house_id`   VARCHAR(8)   NOT NULL,
    `label`      VARCHAR(120) NULL,
    PRIMARY KEY (`id`),
    KEY `ix_event_placements_event_id` (`event_id`),
    KEY `ix_event_placements_entrant_id` (`entrant_id`),
    KEY `ix_event_placements_house_id` (`house_id`),
    CONSTRAINT `fk_event_placements_event` FOREIGN KEY (`event_id`) REFERENCES `events` (`id`),
    CONSTRAINT `fk_event_placements_entrant` FOREIGN KEY (`entrant_id`) REFERENCES `event_entrants` (`id`),
    CONSTRAINT `fk_event_placements_house` FOREIGN KEY (`house_id`) REFERENCES `houses` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- general_matches: the two draw slots of a fixture. NULL for the legacy
-- 12-house bracket and for every other event type.
SET @has_entrant1 := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'general_matches'
      AND COLUMN_NAME = 'entrant1_id'
);
SET @sql := IF(
    @has_entrant1 = 0,
    'ALTER TABLE `general_matches`
        ADD COLUMN `entrant1_id` INT NULL AFTER `extra`,
        ADD COLUMN `entrant2_id` INT NULL AFTER `entrant1_id`,
        ADD KEY `ix_general_matches_entrant1_id` (`entrant1_id`),
        ADD KEY `ix_general_matches_entrant2_id` (`entrant2_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- =============================================================================
-- End of 2026-11-08 section.
-- Run this before restarting the app: the ORM now maps the new columns, so a
-- database without them will fail on the first general-event query.
-- =============================================================================

-- =============================================================================
-- Schema change: 2026-11-11
-- Kayaking is an individual timed event (10 male / 14 female participants).
-- -----------------------------------------------------------------------------
-- Why: each kayaking lane used to belong to a whole house. The 2026 format
-- enters 10 male or 14 female participants, and a house may enter two players
-- in the 14-player event. ``kayaking_results.entrant_id`` links a timed lane to
-- one row in ``event_entrants``; ranking and points then use the existing
-- entrant-level ``event_placements`` rows.
--
-- Safe for live data:
--   * only a NULLable column and an index are added;
--   * no table is rebuilt, dropped or truncated;
--   * legacy 12-house rows keep entrant_id = NULL and stay readable.
--
-- Safe to run more than once (information_schema guards).
-- =============================================================================

USE `olympics2026`;

SET @has_kayaking_entrant := (
    SELECT COUNT(*)
    FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'kayaking_results'
      AND COLUMN_NAME = 'entrant_id'
);
SET @sql := IF(
    @has_kayaking_entrant = 0,
    'ALTER TABLE `kayaking_results`
        ADD COLUMN `entrant_id` INT NULL AFTER `house_id`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_kayaking_entrant_index := (
    SELECT COUNT(*)
    FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'kayaking_results'
      AND INDEX_NAME = 'ix_kayaking_results_entrant_id'
);
SET @sql := IF(
    @has_kayaking_entrant_index = 0,
    'ALTER TABLE `kayaking_results`
        ADD KEY `ix_kayaking_results_entrant_id` (`entrant_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- =============================================================================
-- End of 2026-11-11 section.
-- =============================================================================

-- Align existing Archery events with Team scoring.
UPDATE `events`
SET `category` = 'Team'
WHERE `event_type` = 'archery_darts'
  AND `archery_darts_type` = 'archery'
  AND `category` <> 'Team';

-- =============================================================================
-- Schema change: 2026-11-16
-- Individual track & field and swimming are split into Male (10) / Female (14)
-- events. A lane now belongs to a draw slot instead of a whole house, so two
-- participants from the same all-girls house stay separate.
-- -----------------------------------------------------------------------------
-- Adds one nullable column and one index to each result table:
--   track_field_heats, track_field_finals, track_field_long_jump,
--   swimming_heats, swimming_finals
-- Existing rows keep entrant_id = NULL and remain readable. No table, column or
-- result row is dropped, renamed or rewritten. Safe to run more than once.
-- =============================================================================

USE `olympics2026`;

-- track_field_heats.entrant_id
SET @has_entrant := (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'track_field_heats'
      AND COLUMN_NAME = 'entrant_id'
);
SET @sql := IF(
    @has_entrant = 0,
    'ALTER TABLE `track_field_heats` ADD COLUMN `entrant_id` INT NULL AFTER `house_id`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_entrant_index := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'track_field_heats'
      AND INDEX_NAME = 'ix_track_field_heats_entrant_id'
);
SET @sql := IF(
    @has_entrant_index = 0,
    'ALTER TABLE `track_field_heats` ADD KEY `ix_track_field_heats_entrant_id` (`entrant_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- track_field_finals.entrant_id
SET @has_entrant := (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'track_field_finals'
      AND COLUMN_NAME = 'entrant_id'
);
SET @sql := IF(
    @has_entrant = 0,
    'ALTER TABLE `track_field_finals` ADD COLUMN `entrant_id` INT NULL AFTER `house_id`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_entrant_index := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'track_field_finals'
      AND INDEX_NAME = 'ix_track_field_finals_entrant_id'
);
SET @sql := IF(
    @has_entrant_index = 0,
    'ALTER TABLE `track_field_finals` ADD KEY `ix_track_field_finals_entrant_id` (`entrant_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- track_field_long_jump.entrant_id
SET @has_entrant := (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'track_field_long_jump'
      AND COLUMN_NAME = 'entrant_id'
);
SET @sql := IF(
    @has_entrant = 0,
    'ALTER TABLE `track_field_long_jump` ADD COLUMN `entrant_id` INT NULL AFTER `house_id`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_entrant_index := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'track_field_long_jump'
      AND INDEX_NAME = 'ix_track_field_long_jump_entrant_id'
);
SET @sql := IF(
    @has_entrant_index = 0,
    'ALTER TABLE `track_field_long_jump` ADD KEY `ix_track_field_long_jump_entrant_id` (`entrant_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- swimming_heats.entrant_id
SET @has_entrant := (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'swimming_heats'
      AND COLUMN_NAME = 'entrant_id'
);
SET @sql := IF(
    @has_entrant = 0,
    'ALTER TABLE `swimming_heats` ADD COLUMN `entrant_id` INT NULL AFTER `house_id`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_entrant_index := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'swimming_heats'
      AND INDEX_NAME = 'ix_swimming_heats_entrant_id'
);
SET @sql := IF(
    @has_entrant_index = 0,
    'ALTER TABLE `swimming_heats` ADD KEY `ix_swimming_heats_entrant_id` (`entrant_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- swimming_finals.entrant_id
SET @has_entrant := (
    SELECT COUNT(*) FROM information_schema.COLUMNS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'swimming_finals'
      AND COLUMN_NAME = 'entrant_id'
);
SET @sql := IF(
    @has_entrant = 0,
    'ALTER TABLE `swimming_finals` ADD COLUMN `entrant_id` INT NULL AFTER `house_id`',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @has_entrant_index := (
    SELECT COUNT(*) FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = 'swimming_finals'
      AND INDEX_NAME = 'ix_swimming_finals_entrant_id'
);
SET @sql := IF(
    @has_entrant_index = 0,
    'ALTER TABLE `swimming_finals` ADD KEY `ix_swimming_finals_entrant_id` (`entrant_id`)',
    'SELECT 1'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- =============================================================================
-- End of 2026-11-16 section.
-- =============================================================================
