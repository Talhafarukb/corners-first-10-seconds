"""Tests for the corner rules, using small invented plays with a known answer.

Each test writes a few events into an empty database, runs the real SQL file,
and checks the row it produces. Run with:  python -m pytest
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import DB_PATH  # noqa: E402
from run_sql import build_tables  # noqa: E402

COLUMNS = ["match_id", "event_index", "period", "minute", "second", "period_seconds",
           "duration", "event_type", "team", "player", "x", "y", "end_x", "end_y",
           "sub_type", "outcome", "pass_length", "pass_height", "pass_technique",
           "shot_xg", "aerial_won", "recovery_failed", "penalty_foul"]


def ev(seconds, event_type, team, player, x=110, y=40, **extra):
    """One event. Team A takes the corner, team D defends it."""
    row = dict(period_seconds=seconds, event_type=event_type, team=team, player=player,
               x=x, y=y, duration=0, period=1, aerial_won=0, recovery_failed=0, penalty_foul=0)
    row.update(extra)
    return row


def corner(seconds=100, **extra):
    details = dict(sub_type="Corner", end_x=112, end_y=40, pass_length=41,
                   pass_height="High Pass", pass_technique="Inswinging")
    details.update(extra)
    return ev(seconds, "Pass", "A", "Taker", 120, 80, **details)


def run(*events):
    """Run the real SQL on these events. Return one row per corner."""
    connection = sqlite3.connect(":memory:")
    # Every test match ends with a Half End, long after the corner
    rows = list(events) + [ev(2700, "Half End", "A", None)]
    for number, row in enumerate(rows, start=1):
        row.update(match_id=1, event_index=number, minute=0, second=0)
    pd.DataFrame(rows, columns=COLUMNS).to_sql("events", connection, index=False)
    pd.DataFrame([dict(match_id=1, tournament="Test", match_date="2024-01-01",
                       home_team="A", away_team="D")]).to_sql("matches", connection, index=False)
    build_tables(connection, "02_build_corners.sql")
    build_tables(connection, "03_comparisons.sql")
    return pd.read_sql_query("SELECT * FROM analysis ORDER BY corner_id", connection)


def shot(seconds, xg=0.1, outcome="Saved", player="A9", team="A", **extra):
    return ev(seconds, "Shot", team, player, shot_xg=xg, outcome=outcome,
              sub_type=extra.pop("sub_type", "Open Play"), **extra)


# ---------- Window ----------

def test_shot_at_10_seconds_counts_but_later_does_not():
    assert run(corner(), shot(110.0)).loc[0, "shots"] == 1
    assert run(corner(), shot(110.1)).loc[0, "shots"] == 0


def test_window_ends_at_goal_and_goal_counts():
    row = run(corner(), shot(102, outcome="Goal"), shot(105)).loc[0]
    assert (row.window_end, row.shots, row.goals, row.window_length) == ("goal", 1, 1, 2)


def test_window_ends_at_restart():
    throw = ev(104, "Pass", "A", "A2", sub_type="Throw-in")
    row = run(corner(), throw, shot(106)).loc[0]
    assert (row.window_end, row.shots) == ("restart: throw-in", 0)


def test_new_corner_ends_window_and_shot_belongs_to_the_new_one():
    table = run(corner(100), corner(107), shot(109))
    assert list(table.shots) == [0, 1]
    assert table.loc[0, "window_end"] == "new corner"


def test_window_does_not_run_into_the_next_period():
    row = run(corner(2690), ev(2695, "Half End", "A", None), shot(3, period=2)).loc[0]
    assert (row.window_end, row.shots) == ("end of half", 0)


def test_direct_corner_shot_is_included_and_counts_as_a_shot():
    row = run(shot(100, player="Taker", sub_type="Corner")).loc[0]
    assert (row.delivery_type, row.shots) == ("Direct shot", 1)


# ---------- First contact ----------

def test_incomplete_receipt_is_not_a_touch():
    row = run(corner(), ev(101, "Ball Receipt*", "A", "A9", outcome="Incomplete"),
              ev(101.2, "Clearance", "D", "D4", 10, 40)).loc[0]
    assert (row.first_contact, row.first_contact_player) == ("defence", "D4")


def test_shot_faced_and_pressure_are_not_touches():
    row = run(corner(), ev(101, "Pressure", "D", "D1"),
              ev(101, "Goal Keeper", "D", "GK", sub_type="Shot Faced"),
              ev(101.5, "Ball Receipt*", "A", "A9")).loc[0]
    assert row.first_contact_player == "A9"


def test_the_taker_cannot_make_first_contact():
    row = run(corner(), ev(101, "Ball Recovery", "A", "Taker"),
              ev(102, "Clearance", "D", "D4", 10, 40)).loc[0]
    assert row.first_contact_player == "D4"


def test_no_first_contact():
    row = run(corner()).loc[0]
    assert (row.first_contact, row.second_ball) == ("none", "no loose ball")


# ---------- Second ball ----------

def test_second_ball_after_a_clearance():
    row = run(corner(), ev(101, "Clearance", "D", "D4", 10, 40),
              ev(103, "Ball Recovery", "A", "A6", 95, 40), shot(104, player="A6")).loc[0]
    assert (row.second_ball, row.second_ball_player) == ("attack", "A6")
    assert row.shot_from_second_ball == 1


def test_second_clearance_and_failed_recovery_are_not_control():
    row = run(corner(), ev(101, "Clearance", "D", "D4", 10, 40),
              ev(102, "Clearance", "D", "D5", 15, 40),
              ev(103, "Ball Recovery", "A", "A6", recovery_failed=1),
              ev(104, "Ball Recovery", "D", "D8", 30, 40)).loc[0]
    assert (row.second_ball, row.second_ball_player) == ("defence", "D8")


def test_contested_header_at_goal_is_first_contact_not_second_ball():
    row = run(corner(), ev(101, "Ball Receipt*", "A", "A9"),
              ev(101, "Duel", "D", "D4", 10, 40, sub_type="Aerial Lost"),
              shot(101.1, player="A9", aerial_won=1),
              ev(102, "Ball Recovery", "D", "D5", 5, 40)).loc[0]
    assert (row.first_contact, row.second_ball_player) == ("attack", "D5")
    assert (row.shots, row.shot_from_second_ball) == (1, 0)


def test_clean_control_has_no_second_ball():
    row = run(corner(pass_length=8), ev(101, "Ball Receipt*", "A", "A2"),
              ev(101, "Carry", "A", "A2", end_x=105, end_y=60)).loc[0]
    assert (row.delivery_type, row.second_ball) == ("Short", "no loose ball")


# ---------- xG ----------

def test_rebounds_are_combined():
    row = run(corner(), shot(101, xg=0.6), shot(102, xg=0.7)).loc[0]
    assert row.xg == pytest.approx(1 - 0.4 * 0.3)  # 0.88, not 1.3


# ---------- Splitting shots (stage 3) ----------

def test_header_at_goal_is_split_from_the_rebound():
    def play():
        return [corner(), ev(101, "Ball Receipt*", "A", "A9"), shot(101.1, player="A9")]
    row = run(*play()).loc[0]
    assert (row.first_contact_shot, row.later_shot) == (1, 0)
    row = run(*play(), shot(103, player="A7")).loc[0]
    assert (row.first_contact_shot, row.later_shot) == (1, 1)


def test_same_player_shooting_later_is_a_later_shot():
    row = run(corner(), ev(101, "Ball Receipt*", "A", "A9"), shot(104, player="A9")).loc[0]
    assert (row.first_contact_shot, row.later_shot) == (0, 1)


def test_defending_team_shot_is_counter_xg_only():
    row = run(corner(), shot(118, xg=0.3, team="D", player="D9")).loc[0]
    assert (row.has_shot, row.xg) == (0, 0)
    assert row.counter_xg_20s == pytest.approx(0.3)


# ---------- Coordinate flip and counter-attacks ----------

def test_defending_team_is_flipped():
    # D4 clears from (10, 30) in D's own view = (110, 50) in A's view
    row = run(corner(), ev(101, "Clearance", "D", "D4", 10, 30)).loc[0]
    assert (row.first_contact_x, row.first_contact_y) == (110, 50)


def test_counter_needs_the_other_half_and_control():
    win = ev(102, "Ball Recovery", "D", "D5", 20, 40)
    assert run(corner(), win, ev(108, "Ball Receipt*", "D", "D9", 59, 40)).loc[0, "counter_20s"] == 0
    assert run(corner(), win, ev(108, "Ball Receipt*", "D", "D9", 61, 40)).loc[0, "counter_10s"] == 1
    # A long clearance is not control
    assert run(corner(), ev(108, "Clearance", "D", "D4", 61, 40)).loc[0, "counter_20s"] == 0


def test_counter_after_10_seconds_only_counts_in_the_long_window():
    row = run(corner(), ev(115, "Ball Receipt*", "D", "D9", 70, 40)).loc[0]
    assert (row.counter_10s, row.counter_20s) == (0, 1)


def test_a_carry_into_the_other_half_counts_when_it_arrives():
    carry = ev(107, "Carry", "D", "D9", 40, 40, end_x=65, end_y=40, duration=5)
    row = run(corner(), carry).loc[0]
    assert (row.counter_10s, row.counter_20s, row.counter_after) == (0, 1, 12)


def test_goal_difference_before_the_corner():
    row = run(shot(50, outcome="Goal"), ev(70, "Own Goal For", "D", None), 
              shot(80, team="D", player="D9", outcome="Goal"), corner()).loc[0]
    assert row.goal_difference == -1


# ---------- Checks on the real data ----------

@pytest.fixture(scope="module")
def real():
    if not DB_PATH.exists():
        pytest.skip("Build the database first")
    connection = sqlite3.connect(DB_PATH)
    yield connection
    connection.close()


def test_one_row_per_real_corner(real):
    rows, ids = real.execute("SELECT COUNT(*), COUNT(DISTINCT corner_id) FROM corner_table").fetchone()
    corners = real.execute("SELECT COUNT(*) FROM events WHERE sub_type = 'Corner' "
                           "AND event_type IN ('Pass', 'Shot')").fetchone()[0]
    assert rows == ids == corners


def test_flip_puts_duel_opponents_in_the_same_place(real):
    # Two players in the same header duel must be close together after the flip
    pairs = pd.read_sql_query("""
        SELECT a.att_x - b.att_x AS dx, a.att_y - b.att_y AS dy
        FROM corner_events a
        JOIN corner_events b ON b.corner_id = a.corner_id AND b.team <> a.team
             AND b.event_index BETWEEN a.event_index + 1 AND a.event_index + 2
             AND ABS(b.seconds_after - a.seconds_after) < 0.1
        WHERE a.sub_type = 'Aerial Lost' AND b.aerial_won = 1""", real)
    distance = (pairs.dx ** 2 + pairs.dy ** 2) ** 0.5
    assert len(pairs) > 100
    assert distance.median() < 2
