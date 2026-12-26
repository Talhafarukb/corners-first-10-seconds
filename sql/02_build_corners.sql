-- STAGE 2: build corner_table, with one row per corner.
-- Steps: settings > corners > stops > corner_events > first_contact
--        > second_ball > window_results > corner_table


-- STEP 0. The numbers we chose. Change them here and nowhere else.
DROP TABLE IF EXISTS settings;
CREATE TABLE settings AS
SELECT 10 AS window_seconds,    -- main window after the corner
       20 AS counter_seconds,   -- longer window, used only for counter-attacks
       25 AS short_yards;       -- a corner pass shorter than this is a short corner


-- STEP 1. List the corners. A corner is a pass OR a direct shot with type "Corner".
DROP TABLE IF EXISTS corners;
CREATE TABLE corners AS
SELECT ROW_NUMBER() OVER (ORDER BY m.match_date, e.match_id, e.event_index) AS corner_id,
       m.tournament, e.match_id, e.event_index, e.period, e.minute, e.second,
       e.period_seconds,
       e.team   AS attacking_team,
       CASE WHEN e.team = m.home_team THEN m.away_team ELSE m.home_team END AS defending_team,
       e.player AS taker,
       e.y      AS corner_y,       -- near 0 = left side, near 80 = right side
       e.end_x, e.end_y, e.pass_length, e.pass_height, e.pass_technique,
       CASE WHEN e.event_type = 'Shot'               THEN 'Direct shot'
            WHEN e.pass_length < s.short_yards       THEN 'Short'
            WHEN e.pass_technique = 'Inswinging'     THEN 'Inswinger'
            WHEN e.pass_technique = 'Outswinging'    THEN 'Outswinger'
            WHEN e.pass_technique = 'Straight'       THEN 'Straight'
            ELSE 'Long ground pass' END AS delivery_type
FROM events e
JOIN matches m ON m.match_id = e.match_id
CROSS JOIN settings s
WHERE e.event_type IN ('Pass', 'Shot') AND e.sub_type = 'Corner';


-- STEP 2. List every event that can end a window early.
DROP TABLE IF EXISTS stops;
CREATE TABLE stops AS
SELECT match_id, period, event_index, period_seconds,
       CASE WHEN (event_type = 'Shot' AND outcome = 'Goal')
              OR event_type LIKE 'Own Goal%'          THEN 'goal'
            WHEN event_type = 'Half End'              THEN 'end of half'
            WHEN sub_type = 'Corner'                  THEN 'new corner'
            WHEN event_type = 'Referee Ball-Drop'     THEN 'restart: drop ball'
            ELSE 'restart: ' || LOWER(sub_type) END AS reason
FROM events
WHERE event_type IN ('Half End', 'Referee Ball-Drop', 'Own Goal Against', 'Own Goal For')
   OR (event_type = 'Shot' AND outcome = 'Goal')
   OR (event_type IN ('Pass', 'Shot')
       AND sub_type IN ('Corner', 'Free Kick', 'Throw-in', 'Goal Kick', 'Kick Off', 'Penalty'));
CREATE INDEX idx_stops ON stops (match_id, period, event_index);

-- The first stop after each corner.
-- A direct corner that goes straight in is its own stop, so it may match itself.
DROP TABLE IF EXISTS corner_stop;
CREATE TABLE corner_stop AS
SELECT c.corner_id, s.event_index AS stop_index, s.reason AS stop_reason,
       s.period_seconds - c.period_seconds AS stop_after
FROM corners c
JOIN stops s ON  s.match_id = c.match_id AND s.period = c.period
WHERE s.event_index = (
    SELECT MIN(s2.event_index) FROM stops s2
    WHERE s2.match_id = c.match_id AND s2.period = c.period
      AND (s2.event_index > c.event_index
           OR (s2.event_index = c.event_index AND s2.reason = 'goal')));


-- STEP 3. Every event in the 20 seconds after each corner, up to the stop.
-- A goal belongs to the window. A restart does not.
--
-- Coordinates: StatsBomb always shows a team attacking towards x = 120.
-- We turn the defending team's events around, so att_x and att_y always use the
-- view of the team that took the corner.
--
-- is_touch:   the player really touched the ball.
-- is_control: the player had the ball under control, or played it on purpose
--             to a team-mate.
DROP TABLE IF EXISTS corner_events;
CREATE TABLE corner_events AS
SELECT c.corner_id, e.event_index,
       ROUND(e.period_seconds - c.period_seconds, 3) AS seconds_after,
       e.duration, e.event_type, e.sub_type, e.outcome, e.team, e.player,
       e.team = c.attacking_team AS is_attack,
       CASE WHEN e.team = c.attacking_team THEN e.x     ELSE 120 - e.x     END AS att_x,
       CASE WHEN e.team = c.attacking_team THEN e.y     ELSE 80  - e.y     END AS att_y,
       CASE WHEN e.team = c.attacking_team THEN e.end_x ELSE 120 - e.end_x END AS att_end_x,
       CASE WHEN e.team = c.attacking_team THEN e.end_y ELSE 80  - e.end_y END AS att_end_y,
       e.shot_xg, e.aerial_won, e.penalty_foul,
       CASE WHEN e.event_type IN ('Pass', 'Carry', 'Shot', 'Clearance', 'Interception',
                                  'Ball Recovery', 'Miscontrol', 'Dribble', 'Block',
                                  'Own Goal Against') THEN 1
            -- "Incomplete" means the ball never reached this player
            WHEN e.event_type = 'Ball Receipt*' AND e.outcome IS NULL THEN 1
            -- "Shot Faced" and "Goal Conceded" do not mean the keeper touched it
            WHEN e.event_type = 'Goal Keeper'
                 AND e.sub_type NOT IN ('Shot Faced', 'Goal Conceded') THEN 1
            WHEN e.event_type = 'Duel' AND e.sub_type = 'Tackle' THEN 1
            ELSE 0 END AS is_touch,
       CASE WHEN e.event_type IN ('Carry', 'Shot') THEN 1
            WHEN e.event_type IN ('Pass', 'Ball Receipt*') AND e.outcome IS NULL THEN 1
            WHEN e.event_type = 'Ball Recovery' AND e.recovery_failed = 0 THEN 1
            WHEN e.event_type = 'Interception' AND e.outcome IN ('Won', 'Success In Play') THEN 1
            WHEN e.event_type = 'Dribble' AND e.outcome = 'Complete' THEN 1
            WHEN e.event_type = 'Goal Keeper' AND e.sub_type = 'Collected'
                 AND e.outcome <> 'Fail' THEN 1
            WHEN e.event_type = 'Goal Keeper' AND e.outcome = 'Claim' THEN 1
            ELSE 0 END AS is_control
FROM corners c
CROSS JOIN settings s
JOIN corner_stop cs ON cs.corner_id = c.corner_id
JOIN events e ON  e.match_id = c.match_id
              AND e.event_index BETWEEN c.event_index AND cs.stop_index
WHERE e.period = c.period
  AND e.period_seconds - c.period_seconds BETWEEN 0 AND s.counter_seconds
  AND (e.event_index < cs.stop_index OR cs.stop_reason = 'goal')
  -- Skip the corner pass itself, but keep a direct corner because it is a shot
  AND (e.event_index > c.event_index OR e.event_type = 'Shot');
CREATE INDEX idx_corner_events ON corner_events (corner_id, event_index);


-- STEP 4. First contact: the first touch in the window by anyone except the taker.
-- contested = 1 if a header duel or a 50/50 happened within 1 second of that touch.
DROP TABLE IF EXISTS first_contact;
CREATE TABLE first_contact AS
WITH ranked AS (
    SELECT ce.*, ROW_NUMBER() OVER (PARTITION BY ce.corner_id ORDER BY ce.event_index) AS n
    FROM corner_events ce
    JOIN corners c ON c.corner_id = ce.corner_id
    CROSS JOIN settings s
    WHERE ce.is_touch = 1 AND ce.player <> c.taker
      AND ce.seconds_after <= s.window_seconds
)
SELECT r.corner_id, r.event_index, r.seconds_after, r.event_type, r.sub_type,
       r.team, r.player, r.is_attack, r.is_control, r.att_x, r.att_y,
       EXISTS (SELECT 1 FROM corner_events d
               WHERE d.corner_id = r.corner_id
                 AND ABS(d.seconds_after - r.seconds_after) <= 1
                 AND (d.sub_type = 'Aerial Lost' OR d.aerial_won = 1
                      OR d.event_type = '50/50')) AS contested
FROM ranked r
WHERE r.n = 1;


-- STEP 5. Second ball: who gets the ball under control when it is loose?
-- There is a second ball only if the first contact was contested, or did not
-- control the ball (a clearance, punch, block, save or miscontrol).
-- The winner is the team of the next event with is_control = 1 in the window.
-- We skip the first-contact player's own header or shot within 1 second,
-- because that IS the first contact.
DROP TABLE IF EXISTS second_ball;
CREATE TABLE second_ball AS
WITH ranked AS (
    SELECT ce.*, ROW_NUMBER() OVER (PARTITION BY ce.corner_id ORDER BY ce.event_index) AS n
    FROM corner_events ce
    JOIN first_contact f ON f.corner_id = ce.corner_id
    CROSS JOIN settings s
    WHERE (f.contested = 1 OR f.is_control = 0)
      AND ce.is_control = 1
      AND ce.event_index > f.event_index
      AND ce.seconds_after <= s.window_seconds
      AND NOT (ce.player = f.player AND ce.event_type IN ('Pass', 'Shot')
               AND ce.seconds_after - f.seconds_after <= 1)
)
SELECT corner_id, event_index, seconds_after, event_type, team, player, is_attack, att_x, att_y
FROM ranked
WHERE n = 1;


-- STEP 6. Add up what happened in each window.
-- Combined xG = the chance that at least one shot goes in:
--   1 - (1 - xg1) * (1 - xg2) * ...
-- so a shot and its rebounds can never add up to more than 1.
-- SQLite cannot multiply rows, so we add logarithms, which gives the same answer.
--
-- Counter-attack: the defending team has control in the other half (att_x < 60),
-- or carries the ball into it before the time is up.
DROP TABLE IF EXISTS window_results;
CREATE TABLE window_results AS
SELECT ce.corner_id,
       SUM(ce.is_attack = 1 AND ce.event_type = 'Shot' AND ce.seconds_after <= window_seconds) AS shots,
       COALESCE(1 - EXP(SUM(CASE WHEN ce.is_attack = 1 AND ce.event_type = 'Shot'
                                  AND ce.seconds_after <= window_seconds
                                 THEN LN(1 - shot_xg) END)), 0) AS xg,
       SUM(ce.is_attack = 1 AND ce.event_type = 'Shot' AND ce.outcome = 'Goal'
           AND ce.seconds_after <= window_seconds) AS goals,
       MAX(ce.is_attack = 0 AND ce.event_type = 'Own Goal Against'
           AND ce.seconds_after <= window_seconds) AS own_goal,
       MAX(ce.is_attack = 0 AND penalty_foul = 1
           AND ce.seconds_after <= window_seconds) AS penalty_won,
       SUM(ce.is_attack = 1 AND ce.event_type = 'Shot' AND ce.seconds_after <= window_seconds
           AND ce.event_index >= sb.event_index) AS shots_from_second_ball,
       MIN(CASE WHEN ce.is_attack = 0 AND ce.is_control = 1 THEN
               CASE WHEN ce.att_x < 60 THEN ce.seconds_after
                    WHEN ce.event_type = 'Carry' AND att_end_x < 60
                         AND ce.seconds_after + duration <= counter_seconds
                    THEN ce.seconds_after + duration END
           END) AS counter_after,
       SUM(ce.is_attack = 0 AND ce.event_type = 'Shot') AS counter_shots_20s
FROM corner_events ce
CROSS JOIN settings s
LEFT JOIN second_ball sb ON sb.corner_id = ce.corner_id
GROUP BY ce.corner_id;


-- STEP 7. Put it together: one row per corner.
DROP TABLE IF EXISTS corner_table;
CREATE TABLE corner_table AS
SELECT c.corner_id, c.tournament, c.match_id, c.event_index, c.period, c.minute, c.second,
       c.attacking_team, c.defending_team, c.taker,
       CASE WHEN c.corner_y < 40 THEN 'left' ELSE 'right' END AS side,
       c.delivery_type, c.pass_length, c.pass_height, c.pass_technique, c.end_x, c.end_y,

       -- Score just before the corner, from the attacking team's view
       (SELECT COALESCE(SUM(CASE WHEN g.team = c.attacking_team THEN 1 ELSE -1 END), 0)
        FROM events g
        WHERE g.match_id = c.match_id AND g.event_index < c.event_index AND g.period <= 4
          AND ((g.event_type = 'Shot' AND g.outcome = 'Goal') OR g.event_type = 'Own Goal For')
       ) AS goal_difference,

       CASE WHEN cs.stop_after <= s.window_seconds THEN cs.stop_after
            ELSE s.window_seconds END AS window_length,
       CASE WHEN cs.stop_after <= s.window_seconds THEN cs.stop_reason
            -- Nobody touched the ball again before the restart, so it was already dead
            WHEN NOT EXISTS (SELECT 1 FROM events t
                             WHERE t.match_id = c.match_id
                               AND t.event_index > c.event_index
                               AND t.event_index < cs.stop_index
                               AND t.period_seconds > c.period_seconds + s.window_seconds
                               AND t.event_type IN ('Pass', 'Ball Receipt*', 'Carry', 'Shot',
                                   'Clearance', 'Ball Recovery', 'Interception', 'Block',
                                   'Dribble', 'Miscontrol', 'Goal Keeper', 'Duel'))
            THEN 'time up: ball already dead'
            ELSE 'time up: ball in play' END AS window_end,

       CASE f.is_attack WHEN 1 THEN 'attack' WHEN 0 THEN 'defence' ELSE 'none' END AS first_contact,
       f.player AS first_contact_player, f.event_type AS first_contact_event,
       f.seconds_after AS first_contact_after, f.att_x AS first_contact_x, f.att_y AS first_contact_y,
       COALESCE(f.contested, 0) AS first_contact_contested,

       CASE WHEN f.corner_id IS NULL OR (f.contested = 0 AND f.is_control = 1) THEN 'no loose ball'
            WHEN sb.is_attack = 1 THEN 'attack'
            WHEN sb.is_attack = 0 THEN 'defence'
            ELSE 'nobody' END AS second_ball,
       sb.player AS second_ball_player, sb.event_type AS second_ball_event,
       sb.seconds_after AS second_ball_after,

       COALESCE(w.shots, 0) AS shots,
       COALESCE(w.shots, 0) > 0 AS has_shot,
       COALESCE(w.xg, 0) AS xg,
       COALESCE(w.goals, 0) AS goals,
       COALESCE(w.own_goal, 0) AS own_goal,
       COALESCE(w.penalty_won, 0) AS penalty_won,
       COALESCE(w.shots_from_second_ball, 0) > 0 AS shot_from_second_ball,
       COALESCE(w.counter_after <= s.window_seconds, 0) AS counter_10s,
       w.counter_after IS NOT NULL AS counter_20s,
       ROUND(w.counter_after, 1) AS counter_after,
       COALESCE(w.counter_shots_20s, 0) > 0 AS counter_shot_20s
FROM corners c
CROSS JOIN settings s
LEFT JOIN corner_stop cs    ON cs.corner_id = c.corner_id
LEFT JOIN first_contact f   ON f.corner_id  = c.corner_id
LEFT JOIN second_ball sb    ON sb.corner_id = c.corner_id
LEFT JOIN window_results w  ON w.corner_id  = c.corner_id;


-- RESULTS. The full table, then simple counts to check the rules make sense.

-- name: corner_table
SELECT * FROM corner_table ORDER BY corner_id;

-- name: totals
SELECT COUNT(*) AS corners, SUM(has_shot) AS corners_with_shot, SUM(shots) AS shots,
       ROUND(SUM(xg), 2) AS xg, ROUND(MAX(xg), 3) AS highest_xg, SUM(goals) AS goals,
       SUM(own_goal) AS own_goals, SUM(penalty_won) AS penalties_won,
       SUM(counter_10s) AS counters_10s, SUM(counter_20s) AS counters_20s,
       SUM(counter_shot_20s) AS counters_with_shot_20s
FROM corner_table;

-- name: count_delivery
SELECT delivery_type, COUNT(*) AS corners, ROUND(MIN(pass_length), 1) AS shortest,
       ROUND(MAX(pass_length), 1) AS longest
FROM corner_table GROUP BY 1 ORDER BY 2 DESC;

-- name: count_window_end
SELECT window_end, COUNT(*) AS corners, ROUND(AVG(window_length), 1) AS average_seconds
FROM corner_table GROUP BY 1 ORDER BY 2 DESC;

-- name: count_first_contact
SELECT first_contact, COALESCE(first_contact_event, '-') AS event, COUNT(*) AS corners,
       SUM(first_contact_contested) AS contested
FROM corner_table GROUP BY 1, 2 ORDER BY 1, 3 DESC;

-- name: count_second_ball
SELECT first_contact, second_ball, COUNT(*) AS corners
FROM corner_table GROUP BY 1, 2 ORDER BY 1, 3 DESC;

-- How many corners count as short with a different cut-off?
-- name: short_cutoff_options
WITH options(yards) AS (VALUES (10), (15), (20), (25), (30))
SELECT yards AS shorter_than, COUNT(*) AS short_corners,
       SUM(pass_height = 'Ground Pass') AS along_the_ground,
       SUM(pass_height <> 'Ground Pass') AS in_the_air
FROM options JOIN corners ON pass_length < yards
GROUP BY yards;

-- name: length_distribution
SELECT 2.5 * CAST(pass_length / 2.5 AS INTEGER) AS length_from, COUNT(*) AS corners
FROM corners WHERE pass_length IS NOT NULL GROUP BY 1 ORDER BY 1;

-- Is a 10-second window fair to short corners? When does the FIRST shot come?
-- name: first_shot_timing
WITH first_shot AS (
    SELECT corner_id, MIN(seconds_after) AS after
    FROM corner_events WHERE is_attack = 1 AND event_type = 'Shot' GROUP BY corner_id
)
SELECT CASE WHEN delivery_type = 'Short' THEN 'Short' ELSE 'All others' END AS delivery,
       COUNT(*) AS corners,
       SUM(after <= 10) AS first_shot_0_to_10s,
       SUM(after > 10)  AS first_shot_10_to_20s
FROM corner_table t LEFT JOIN first_shot f ON f.corner_id = t.corner_id
GROUP BY 1;

-- Would the second-ball winner change if a failed pass also counted as control?
-- name: second_ball_rule_check
WITH ranked AS (
    SELECT ce.corner_id, ce.is_attack,
           ROW_NUMBER() OVER (PARTITION BY ce.corner_id ORDER BY ce.event_index) AS n
    FROM corner_events ce
    JOIN first_contact f ON f.corner_id = ce.corner_id
    WHERE (f.contested = 1 OR f.is_control = 0)
      AND (ce.is_control = 1 OR ce.event_type = 'Pass')
      AND ce.event_index > f.event_index AND ce.seconds_after <= 10
      AND NOT (ce.player = f.player AND ce.event_type IN ('Pass', 'Shot')
               AND ce.seconds_after - f.seconds_after <= 1)
)
SELECT t.second_ball AS our_rule,
       CASE r.is_attack WHEN 1 THEN 'attack' WHEN 0 THEN 'defence' ELSE 'nobody' END
           AS if_failed_passes_count,
       COUNT(*) AS corners
FROM corner_table t LEFT JOIN ranked r ON r.corner_id = t.corner_id AND r.n = 1
WHERE t.second_ball <> 'no loose ball'
GROUP BY 1, 2;
