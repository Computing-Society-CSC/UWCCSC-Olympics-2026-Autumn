-- =============================================================================
-- UWCCSC Olympics 2026 - MySQL schema
-- Generated to match the SQLAlchemy models defined in backend/core.py.
-- Target: MySQL 5.7+ / 8.0 (JSON column type required).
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
-- Schema 变更（2026）：新增 house Domus（id = P3，金色）
-- -----------------------------------------------------------------------------
-- house 总数保持 12，赛制与晋级逻辑不变。应用启动只会补种缺失的 house/player，
-- 不会删除旧数据；若数据库中曾存在 F0 Faculty Team，执行下面语句一次性清理
-- （幂等，可重复运行）。
-- =============================================================================

-- 单独执行本段时先选中数据库，否则 Workbench 会报 Error 1046；
-- 也可以在左侧 SCHEMAS 里双击 olympics2026。
USE `olympics2026`;

-- 1) 若已有事件把 F0 的 player 记为获奖者，先清空这些引用，
--    否则 events.manual_*_player_id 的外键会阻止下一步删除 player
UPDATE `events` e
JOIN `players` p
    ON p.`house_id1` = 'F0' OR p.`house_id2` = 'F0'
SET e.`manual_1st_player_id` = IF(e.`manual_1st_player_id` = p.`id`, NULL, e.`manual_1st_player_id`),
    e.`manual_2nd_player_id` = IF(e.`manual_2nd_player_id` = p.`id`, NULL, e.`manual_2nd_player_id`),
    e.`manual_3rd_player_id` = IF(e.`manual_3rd_player_id` = p.`id`, NULL, e.`manual_3rd_player_id`)
WHERE p.`id` IN (e.`manual_1st_player_id`, e.`manual_2nd_player_id`, e.`manual_3rd_player_id`);

-- 2) 清理 F0 的 player 记录
DELETE FROM `players` WHERE `house_id1` = 'F0' OR `house_id2` = 'F0';

-- 3) 删除 Faculty Team 本身
DELETE FROM `houses` WHERE `id` = 'F0';

-- 4) 统一 house id 为 'P3'（与 A3 / B3 / C6 一致）。
--    由于 utf8mb4_unicode_ci 大小写不敏感，'p3' 与 'P3' 被视为同一个主键，
--    UPDATE / ON DUPLICATE KEY UPDATE 都不会改变已存储的大小写。
--    REPLACE 的语义是"先删冲突行再插入"，因此能真正写入大写 'P3'。
--    注意：若已录入成绩数据，请先备份（本段会重建 Domus 这一行）。
SET FOREIGN_KEY_CHECKS = 0;

REPLACE INTO `houses` (`id`, `name`, `color`, `points`, `participation_points`, `color_name`)
VALUES ('P3', 'Domus', '#D4AF37', 0, 0, 'Gold');

UPDATE `players`
SET `house_id1` = 'P3', `name` = 'P3 Domus'
WHERE `house_id1` IN ('p3', 'P3');

SET FOREIGN_KEY_CHECKS = 1;
