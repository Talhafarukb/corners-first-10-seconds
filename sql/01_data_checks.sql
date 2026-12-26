-- STAGE 1: is the data complete and safe to use?
-- These queries only look at the data. They do not change it.
-- A corner is an event where event_type = 'Pass' and sub_type = 'Corner'.


-- How many matches and corners do we have per tournament?
-- LEFT JOIN keeps matches that have no corners, so the average is fair.
-- name: overview
WITH per_match AS (
    SELECT m.tournament, m.match_id,
           COUNT(e.event_id)                                       AS events,
           SUM(e.event_type = 'Pass' AND e.sub_type = 'Corner')    AS corners,
           SUM(e.event_type = 'Shot' AND e.period <= 4)            AS shots
    FROM matches m
    LEFT JOIN events e ON e.match_id = m.match_id
    GROUP BY m.tournament, m.match_id
)
SELECT tournament,
       COUNT(*)                                AS matches,
       SUM(events)                             AS events,
       SUM(corners)                            AS corners,
       ROUND(1.0 * SUM(corners) / COUNT(*), 2) AS corners_per_match,
       MIN(corners)                            AS fewest_in_a_match,
       MAX(corners)                            AS most_in_a_match,
       SUM(shots)                              AS shots_excl_shootouts
FROM per_match
GROUP BY tournament
UNION ALL
SELECT 'All', COUNT(*), SUM(events), SUM(corners),
       ROUND(1.0 * SUM(corners) / COUNT(*), 2), MIN(corners), MAX(corners), SUM(shots)
FROM per_match;


-- Which fields are empty on corners?
-- name: missing_values_corners
WITH corners AS (
    SELECT * FROM events WHERE event_type = 'Pass' AND sub_type = 'Corner'
)
SELECT 'player' AS field, SUM(player IS NULL) AS missing, COUNT(*) AS corners FROM corners
UNION ALL SELECT 'team',            SUM(team IS NULL),            COUNT(*) FROM corners
UNION ALL SELECT 'start location',  SUM(x IS NULL OR y IS NULL),  COUNT(*) FROM corners
UNION ALL SELECT 'end location',    SUM(end_x IS NULL OR end_y IS NULL), COUNT(*) FROM corners
UNION ALL SELECT 'pass length',     SUM(pass_length IS NULL),     COUNT(*) FROM corners
UNION ALL SELECT 'pass height',     SUM(pass_height IS NULL),     COUNT(*) FROM corners
UNION ALL SELECT 'body part',       SUM(body_part IS NULL),       COUNT(*) FROM corners
UNION ALL SELECT 'delivery type (inswinging etc.)', SUM(pass_technique IS NULL), COUNT(*) FROM corners
-- An empty outcome is normal: StatsBomb leaves it blank when the pass is completed
UNION ALL SELECT 'outcome (blank = completed)', SUM(outcome IS NULL), COUNT(*) FROM corners;


-- Which fields are empty on the other events we will need later?
-- name: missing_values_events
SELECT 'event without a team' AS problem, COUNT(*) AS events FROM events WHERE team IS NULL
UNION ALL
SELECT 'shot without xG', COUNT(*) FROM events WHERE event_type = 'Shot' AND shot_xg IS NULL
UNION ALL
SELECT 'shot without an outcome', COUNT(*) FROM events WHERE event_type = 'Shot' AND outcome IS NULL
UNION ALL
SELECT 'on-ball event without a location', COUNT(*) FROM events
WHERE x IS NULL AND event_type IN ('Pass', 'Ball Receipt*', 'Carry', 'Shot', 'Clearance',
      'Ball Recovery', 'Interception', 'Block', 'Duel', 'Dribble', 'Miscontrol')
UNION ALL
SELECT 'goalkeeper event without a location', COUNT(*) FROM events
WHERE x IS NULL AND event_type = 'Goal Keeper';


-- Is anything stored twice?
-- name: duplicates
SELECT 'match listed twice' AS problem,
       COUNT(*) - COUNT(DISTINCT match_id) AS found FROM matches
UNION ALL
SELECT 'same teams on the same date twice',
       COUNT(*) - COUNT(DISTINCT match_date || home_team || away_team) FROM matches
UNION ALL
SELECT 'event ID used twice', COUNT(*) - COUNT(DISTINCT event_id) FROM events
UNION ALL
SELECT 'event number used twice in a match',
       COUNT(*) - COUNT(DISTINCT match_id || '-' || event_index) FROM events
UNION ALL
-- The same corner entered twice would show as two corners by one team within 3 seconds
SELECT 'two corners by the same team within 3 seconds', COUNT(*)
FROM events a
JOIN events b ON  b.match_id = a.match_id AND b.period = a.period AND b.team = a.team
              AND b.event_index > a.event_index
              AND b.period_seconds - a.period_seconds <= 3
WHERE a.event_type = 'Pass' AND a.sub_type = 'Corner'
  AND b.event_type = 'Pass' AND b.sub_type = 'Corner';


-- Can we trust the order of events, the clock and the coordinates?
-- name: consistency
WITH ordered AS (
    SELECT period_seconds, LAG(period_seconds) OVER (
                  PARTITION BY match_id, period ORDER BY event_index) AS previous_seconds
    FROM events
),
corners AS (
    SELECT * FROM events WHERE event_type = 'Pass' AND sub_type = 'Corner'
)
SELECT 'matches with a gap in the event numbers' AS problem, COUNT(*) AS found
FROM (SELECT match_id FROM events GROUP BY match_id HAVING MAX(event_index) <> COUNT(*))
UNION ALL
SELECT 'events where the clock goes backwards', COUNT(*) FROM ordered
WHERE period_seconds < previous_seconds
UNION ALL
SELECT 'corners not taken from a corner of the attacking end', COUNT(*) FROM corners
WHERE NOT (x >= 118 AND (y <= 2 OR y >= 78))
UNION ALL
SELECT 'corners during a penalty shootout', COUNT(*) FROM corners WHERE period = 5
UNION ALL
SELECT 'corners where the taker is not the team in possession', COUNT(*) FROM corners
WHERE team <> possession_team
UNION ALL
SELECT 'corners not labelled "From Corner"', COUNT(*) FROM corners
WHERE play_pattern <> 'From Corner'
UNION ALL
SELECT 'possessions labelled "From Corner" with no corner pass', COUNT(*)
FROM (SELECT match_id, possession FROM events
      WHERE play_pattern = 'From Corner'
      GROUP BY match_id, possession
      HAVING SUM(event_type = 'Pass' AND sub_type = 'Corner') = 0);


-- Independent check: do goals counted from events match the official score?
-- An own goal is stored as 'Own Goal For' under the team that benefits.
-- Period 5 is the penalty shootout, which does not count in the score.
-- name: score_check
WITH goals AS (
    SELECT match_id, team, COUNT(*) AS goals
    FROM events
    WHERE period <= 4
      AND ((event_type = 'Shot' AND outcome = 'Goal') OR event_type = 'Own Goal For')
    GROUP BY match_id, team
)
SELECT m.tournament,
       COUNT(*)                                       AS matches,
       SUM(m.home_score + m.away_score)               AS official_goals,
       SUM(COALESCE(h.goals, 0) + COALESCE(a.goals, 0)) AS goals_in_events,
       SUM(m.home_score <> COALESCE(h.goals, 0)
        OR m.away_score <> COALESCE(a.goals, 0))      AS matches_that_differ
FROM matches m
LEFT JOIN goals h ON h.match_id = m.match_id AND h.team = m.home_team
LEFT JOIN goals a ON a.match_id = m.match_id AND a.team = m.away_team
GROUP BY m.tournament;


-- Delivery type by tournament, including the blanks.
-- name: delivery_types
SELECT COALESCE(pass_technique, '(blank)')      AS delivery_type,
       SUM(m.tournament = 'Euro 2024')          AS euro_2024,
       SUM(m.tournament = 'Copa America 2024')  AS copa_america_2024,
       SUM(m.tournament = 'World Cup 2022')     AS world_cup_2022,
       COUNT(*)                                 AS corners,
       ROUND(MIN(pass_length), 1)               AS shortest,
       ROUND(AVG(pass_length), 1)               AS average_length,
       ROUND(MAX(pass_length), 1)               AS longest
FROM events e
JOIN matches m ON m.match_id = e.match_id
WHERE event_type = 'Pass' AND sub_type = 'Corner'
GROUP BY 1
ORDER BY corners DESC;


-- Are the blanks simply short corners? Count corners by length in steps of 5 yards.
-- name: length_by_delivery
SELECT 5 * CAST(pass_length / 5 AS INTEGER)      AS length_from,
       5 * CAST(pass_length / 5 AS INTEGER) + 5  AS length_below,
       COUNT(*)                                  AS corners,
       SUM(pass_technique IS NULL)               AS blank_delivery_type,
       SUM(pass_technique IS NOT NULL)           AS known_delivery_type
FROM events
WHERE event_type = 'Pass' AND sub_type = 'Corner'
GROUP BY 1, 2
ORDER BY 1;


-- The corners with a blank delivery type that are NOT obviously short passes.
-- name: long_corners_without_type
SELECT m.tournament, e.match_id, e.event_index, e.minute, e.second, e.team, e.player,
       ROUND(e.pass_length, 1) AS pass_length, e.pass_height, e.outcome
FROM events e
JOIN matches m ON m.match_id = e.match_id
WHERE e.event_type = 'Pass' AND e.sub_type = 'Corner'
  AND e.pass_technique IS NULL AND e.pass_length >= 25
ORDER BY e.pass_length DESC;


-- Details of the events where the clock goes backwards.
-- name: clock_problems
WITH ordered AS (
    SELECT match_id, event_index, period, period_seconds, event_type, team,
           LAG(period_seconds) OVER w AS previous_seconds,
           LAG(event_type)     OVER w AS previous_type
    FROM events
    WINDOW w AS (PARTITION BY match_id, period ORDER BY event_index)
)
SELECT o.match_id, o.event_index, o.period, o.previous_type, o.previous_seconds,
       o.event_type, o.period_seconds,
       ROUND(o.previous_seconds - o.period_seconds, 3) AS seconds_backwards,
       -- Could a corner window be affected? Measured from the last correct clock time.
       ROUND(o.previous_seconds - (
           SELECT MAX(c.period_seconds) FROM events c
           WHERE c.match_id = o.match_id AND c.period = o.period
             AND c.event_index < o.event_index
             AND c.event_type = 'Pass' AND c.sub_type = 'Corner'), 1) AS seconds_since_last_corner
FROM ordered o
WHERE o.period_seconds < o.previous_seconds;


-- Possessions labelled "From Corner" that contain no corner pass: what are they?
-- name: from_corner_without_corner
SELECT match_id, possession, period, MIN(minute) AS minute, possession_team,
       COUNT(*) AS events, GROUP_CONCAT(event_type, ' > ') AS what_happened
FROM (SELECT * FROM events WHERE play_pattern = 'From Corner' ORDER BY match_id, event_index)
GROUP BY match_id, possession
HAVING SUM(event_type = 'Pass' AND sub_type = 'Corner') = 0;


-- Corners hit straight at goal are stored as a shot, not a pass, so the
-- definition "a pass with type Corner" misses them. List them all.
-- name: direct_corner_shots
SELECT m.tournament, e.match_id, e.event_index, e.minute, e.second, e.team, e.player,
       e.x, e.y, e.outcome, ROUND(e.shot_xg, 3) AS xg
FROM events e
JOIN matches m ON m.match_id = e.match_id
WHERE e.event_type = 'Shot' AND e.sub_type = 'Corner'
ORDER BY e.match_id;


-- Is a blank delivery type explained by the ball being played along the ground?
-- name: delivery_by_height
SELECT pass_height,
       COUNT(*)                         AS corners,
       SUM(pass_technique IS NULL)      AS blank_delivery_type,
       SUM(pass_technique IS NOT NULL)  AS known_delivery_type
FROM events
WHERE event_type = 'Pass' AND sub_type = 'Corner'
GROUP BY pass_height;


-- Corners per team per match, to compare with an official match report.
-- name: corners_by_match
SELECT m.tournament, m.match_date, m.stage, m.match_id, m.home_team, m.away_team,
       m.home_score || '-' || m.away_score           AS score,
       COALESCE(SUM(e.team = m.home_team), 0)        AS home_corners,
       COALESCE(SUM(e.team = m.away_team), 0)        AS away_corners
FROM matches m
LEFT JOIN events e ON e.match_id = m.match_id AND e.sub_type = 'Corner'
                  AND e.event_type IN ('Pass', 'Shot')
GROUP BY m.match_id
ORDER BY m.match_date, m.match_id;
