-- STAGE 3: compare shots, xG and counter-attacks.
--   Part A: what a team can CHOOSE (the delivery)
--   Part B: what HAPPENS NEXT (first contact and second ball)
--   Part C: the RISK (counter-attacks within 20 seconds)
-- Every result shows the number of corners. These are simple rates. Stage 4 tests
-- how reliable they are, so do not read a difference as proven yet.


-- One extra table: split each corner's shots by when they happened.
-- A "first-contact shot" is a shot by the first player to touch the ball, within
-- 1 second (usually a header at goal). There, the first contact IS the shot,
-- so we count it apart from the shots that come later.
DROP TABLE IF EXISTS shot_split;
CREATE TABLE shot_split AS
WITH shots AS (
    SELECT ce.corner_id, ce.is_attack, ce.shot_xg, ce.seconds_after,
           COALESCE(ce.event_index >= f.event_index AND ce.player = f.player
                    AND ce.seconds_after - f.seconds_after <= 1, 0) AS at_first_contact,
           COALESCE(ce.event_index >= sb.event_index, 0)            AS from_second_ball
    FROM corner_events ce
    LEFT JOIN first_contact f ON f.corner_id = ce.corner_id
    LEFT JOIN second_ball sb  ON sb.corner_id = ce.corner_id
    WHERE ce.event_type = 'Shot'
)
SELECT c.corner_id,
       COALESCE(MAX(s.is_attack = 1 AND seconds_after <= 10 AND at_first_contact = 1), 0)
           AS first_contact_shot,
       COALESCE(MAX(s.is_attack = 1 AND seconds_after <= 10 AND at_first_contact = 0), 0)
           AS later_shot,
       COALESCE(1 - EXP(SUM(CASE WHEN s.is_attack = 1 AND seconds_after <= 10
                                  AND from_second_ball = 1 THEN LN(1 - shot_xg) END)), 0)
           AS second_ball_xg,
       COALESCE(1 - EXP(SUM(CASE WHEN s.is_attack = 0 THEN LN(1 - shot_xg) END)), 0)
           AS counter_xg_20s,
       COALESCE(MAX(s.is_attack = 1), 0) AS has_shot_20s,
       COALESCE(1 - EXP(SUM(CASE WHEN s.is_attack = 1 THEN LN(1 - shot_xg) END)), 0) AS xg_20s
FROM corners c
LEFT JOIN shots s ON s.corner_id = c.corner_id
GROUP BY c.corner_id;

DROP VIEW IF EXISTS analysis;
CREATE VIEW analysis AS
SELECT t.*, s.first_contact_shot, s.later_shot, s.second_ball_xg, s.counter_xg_20s,
       s.has_shot_20s, s.xg_20s
FROM corner_table t JOIN shot_split s ON s.corner_id = t.corner_id;


-- PART A. WHAT A TEAM CAN CHOOSE

-- name: a1_delivery_chances
SELECT delivery_type, COUNT(*) AS corners,
       SUM(has_shot)                           AS corners_with_shot,
       ROUND(100.0 * AVG(has_shot), 1)         AS shot_pct,
       ROUND(SUM(xg), 2)                       AS total_xg,
       ROUND(100.0 * AVG(xg), 2)               AS xg_per_100_corners,
       SUM(goals)                              AS goals,
       SUM(penalty_won)                        AS penalties_won,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis GROUP BY 1 ORDER BY corners DESC;

-- Does the answer change with another short-corner cut-off?
-- Changing the cut-off moves corners between "Short" and the other groups.
-- name: a2_short_cutoff_test
WITH options(yards) AS (VALUES (15), (20), (25), (30)),
regrouped AS (
    SELECT yards, has_shot, xg, counter_20s,
           CASE WHEN pass_length < yards              THEN 'Short'
                WHEN pass_technique = 'Inswinging'    THEN 'Inswinger'
                WHEN pass_technique = 'Outswinging'   THEN 'Outswinger' END AS delivery
    FROM options CROSS JOIN analysis
    WHERE delivery_type <> 'Direct shot'
)
SELECT 'under ' || yards || ' yards' AS short_means, delivery, COUNT(*) AS corners,
       ROUND(100.0 * AVG(has_shot), 1) AS shot_pct,
       ROUND(100.0 * AVG(xg), 2) AS xg_per_100_corners,
       ROUND(100.0 * AVG(counter_20s), 1) AS counter_20s_pct
FROM regrouped WHERE delivery IS NOT NULL
GROUP BY yards, delivery
UNION ALL
SELECT 'any ground pass', 'Short', COUNT(*), ROUND(100.0 * AVG(has_shot), 1),
       ROUND(100.0 * AVG(xg), 2), ROUND(100.0 * AVG(counter_20s), 1)
FROM analysis WHERE pass_height = 'Ground Pass';

-- Where do the shots come from? The two parts can overlap in one corner.
-- name: a3_delivery_route
SELECT delivery_type, COUNT(*) AS corners,
       ROUND(100.0 * AVG(first_contact = 'attack'), 1) AS attack_first_contact_pct,
       ROUND(100.0 * AVG(first_contact_shot), 1)       AS first_contact_shot_pct,
       ROUND(100.0 * AVG(later_shot), 1)               AS later_shot_pct,
       ROUND(100.0 * AVG(second_ball = 'attack'), 1)   AS attack_second_ball_pct,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis WHERE delivery_type <> 'Direct shot'
GROUP BY 1 ORDER BY corners DESC;

-- Do short corners catch up if we give them 20 seconds instead of 10?
-- name: a4_delivery_20_seconds
SELECT delivery_type, COUNT(*) AS corners,
       ROUND(100.0 * AVG(has_shot), 1)      AS shot_pct_10s,
       ROUND(100.0 * AVG(has_shot_20s), 1)  AS shot_pct_20s,
       ROUND(100.0 * AVG(xg), 2)            AS xg_per_100_10s,
       ROUND(100.0 * AVG(xg_20s), 2)        AS xg_per_100_20s,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis WHERE delivery_type <> 'Direct shot'
GROUP BY 1 ORDER BY corners DESC;


-- PART B. WHAT HAPPENS NEXT (partly an outcome, not a choice)

-- Part B, c2 and c3 use only corners played in the air (inswinger, outswinger, straight).
-- A short or ground pass goes to a team-mate's feet, so the attack gets the first
-- touch almost automatically, which would distort the comparison.
-- name: b1_first_contact
SELECT first_contact, COUNT(*) AS corners,
       SUM(has_shot)                             AS corners_with_shot,
       ROUND(100.0 * AVG(has_shot), 1)           AS shot_pct,
       ROUND(100.0 * AVG(first_contact_shot), 1) AS first_contact_shot_pct,
       ROUND(100.0 * AVG(later_shot), 1)         AS later_shot_pct,
       ROUND(100.0 * AVG(xg), 2)                 AS xg_per_100_corners,
       SUM(goals)                                AS goals
FROM analysis WHERE delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1 ORDER BY corners DESC;

-- Second ball: shots from the moment someone controls the loose ball.
-- "nobody" is always 0, because a shot counts as control. Compare attack v defence.
-- name: b2_second_ball
SELECT second_ball, COUNT(*) AS corners,
       SUM(shot_from_second_ball)                    AS corners_with_shot_after,
       ROUND(100.0 * AVG(shot_from_second_ball), 1)  AS shot_after_pct,
       ROUND(100.0 * AVG(second_ball_xg), 2)         AS xg_after_per_100
FROM analysis WHERE second_ball <> 'no loose ball' AND delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1 ORDER BY corners DESC;

-- Same comparison, split by who made the first contact.
-- name: b3_first_then_second
SELECT first_contact, second_ball, COUNT(*) AS corners,
       SUM(shot_from_second_ball)                    AS corners_with_shot_after,
       ROUND(100.0 * AVG(shot_from_second_ball), 1)  AS shot_after_pct,
       ROUND(100.0 * AVG(second_ball_xg), 2)         AS xg_after_per_100,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis
WHERE second_ball IN ('attack', 'defence') AND delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1, 2;

-- How good are the two kinds of shot?
-- name: b4_shot_quality
SELECT CASE WHEN f.player = ce.player AND ce.event_index >= f.event_index
                 AND ce.seconds_after - f.seconds_after <= 1
            THEN 'first-contact shot' ELSE 'later shot' END AS shot_kind,
       COUNT(*) AS shots, ROUND(AVG(ce.shot_xg), 3) AS xg_per_shot,
       SUM(ce.outcome = 'Goal') AS goals
FROM corner_events ce
JOIN corner_table t ON t.corner_id = ce.corner_id
LEFT JOIN first_contact f ON f.corner_id = ce.corner_id
WHERE ce.event_type = 'Shot' AND ce.is_attack = 1 AND ce.seconds_after <= 10
  AND t.delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1;


-- PART C. RISK

-- name: c1_counter_by_delivery
SELECT delivery_type, COUNT(*) AS corners,
       SUM(counter_10s) AS counters_10s, SUM(counter_20s) AS counters_20s,
       ROUND(100.0 * AVG(counter_20s), 1) AS counter_20s_pct,
       SUM(counter_shot_20s) AS counters_with_shot,
       ROUND(SUM(counter_xg_20s), 2) AS counter_xg,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis GROUP BY 1
UNION ALL
SELECT 'All', COUNT(*), SUM(counter_10s), SUM(counter_20s),
       ROUND(100.0 * AVG(counter_20s), 1), SUM(counter_shot_20s), ROUND(SUM(counter_xg_20s), 2), ''
FROM analysis
ORDER BY corners DESC;

-- name: c2_counter_by_first_contact
SELECT first_contact,
       CASE WHEN first_contact <> 'defence' THEN '-'
            WHEN first_contact_event = 'Goal Keeper' AND second_ball = 'no loose ball'
                 THEN 'goalkeeper catch'
            WHEN first_contact_event = 'Goal Keeper' THEN 'goalkeeper punch or save'
            WHEN first_contact_event = 'Clearance'   THEN 'clearance'
            ELSE 'other' END AS detail,
       COUNT(*) AS corners, SUM(counter_20s) AS counters_20s,
       ROUND(100.0 * AVG(counter_20s), 1) AS counter_20s_pct,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis WHERE delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1, 2 ORDER BY 1, corners DESC;

-- name: c3_counter_by_second_ball
SELECT second_ball, COUNT(*) AS corners, SUM(counter_20s) AS counters_20s,
       ROUND(100.0 * AVG(counter_20s), 1) AS counter_20s_pct
FROM analysis WHERE delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1 ORDER BY corners DESC;
