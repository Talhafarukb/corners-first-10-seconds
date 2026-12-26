-- STAGE 5: two extra facts for the coach report.

-- name: f1_basics
SELECT (SELECT COUNT(*) FROM matches) AS matches, COUNT(*) AS corners,
       SUM(delivery_type IN ('Inswinger', 'Outswinger', 'Straight')) AS corners_in_the_air
FROM analysis;

-- Where is the second ball won? Position from the corner-taking team's view.
-- The penalty box starts at x = 102 and runs from y = 18 to y = 62.
-- name: f2_where_second_balls_are_won
SELECT CASE WHEN sb.att_x >= 102 AND sb.att_y BETWEEN 18 AND 62 THEN 'inside the box'
            WHEN sb.att_x >= 84  AND sb.att_y BETWEEN 18 AND 62 THEN 'central, up to 18 yards outside the box'
            WHEN sb.att_x >= 84                                 THEN 'wide, level with those areas'
            ELSE 'further back' END AS area,
       COUNT(*) AS second_balls,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_of_all,
       SUM(sb.is_attack) AS won_by_attack,
       SUM(t.shot_from_second_ball) AS followed_by_a_shot
FROM second_ball sb
JOIN corner_table t ON t.corner_id = sb.corner_id
WHERE t.delivery_type IN ('Inswinger', 'Outswinger', 'Straight')
GROUP BY 1 ORDER BY 2 DESC;
