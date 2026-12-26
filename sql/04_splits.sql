-- STAGE 4: the main results again, for each tournament and each score.
-- If a pattern is real, it should mostly point the same way in every group.
-- Groups with fewer than 50 corners are marked "too small".
-- The 95% intervals are added by src/reliability.py.

-- name: d1_delivery_by_tournament
SELECT tournament, delivery_type, COUNT(*) AS corners,
       ROUND(100.0 * AVG(has_shot), 1)     AS shot_pct,
       ROUND(100.0 * AVG(xg), 2)           AS xg_per_100_corners,
       ROUND(100.0 * AVG(counter_20s), 1)  AS counter_20s_pct,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis WHERE delivery_type IN ('Inswinger', 'Outswinger', 'Short')
GROUP BY 1, 2;

-- The score is taken just before the corner, from the attacking team's view.
-- name: d2_delivery_by_score
SELECT CASE WHEN goal_difference > 0 THEN 'winning'
            WHEN goal_difference < 0 THEN 'losing' ELSE 'drawing' END AS score,
       delivery_type, COUNT(*) AS corners,
       ROUND(100.0 * AVG(has_shot), 1)     AS shot_pct,
       ROUND(100.0 * AVG(xg), 2)           AS xg_per_100_corners,
       ROUND(100.0 * AVG(counter_20s), 1)  AS counter_20s_pct,
       CASE WHEN COUNT(*) < 50 THEN 'too small' ELSE '' END AS note
FROM analysis WHERE delivery_type IN ('Inswinger', 'Outswinger', 'Short')
GROUP BY 1, 2;

-- Do teams choose differently depending on the score?
-- name: d3_choice_by_score
SELECT CASE WHEN goal_difference > 0 THEN 'winning'
            WHEN goal_difference < 0 THEN 'losing' ELSE 'drawing' END AS score,
       COUNT(*) AS corners,
       ROUND(100.0 * AVG(delivery_type = 'Inswinger'), 1)  AS inswinger_pct,
       ROUND(100.0 * AVG(delivery_type = 'Outswinger'), 1) AS outswinger_pct,
       ROUND(100.0 * AVG(delivery_type = 'Short'), 1)      AS short_pct
FROM analysis GROUP BY 1;

-- Which teams take the most of each type? One team could drive a result.
-- name: d4_delivery_by_team
SELECT attacking_team, COUNT(*) AS corners,
       SUM(delivery_type = 'Inswinger')  AS inswingers,
       SUM(delivery_type = 'Outswinger') AS outswingers,
       SUM(delivery_type = 'Short')      AS short_corners
FROM analysis GROUP BY 1 ORDER BY corners DESC;
