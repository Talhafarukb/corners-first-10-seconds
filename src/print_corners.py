"""Print 10 corners event by event, so the rules can be checked by hand.

One corner is picked at random for each situation below. The random seed is
fixed, so the same 10 corners appear every time.
"""
import sqlite3
import sys

import pandas as pd

from config import DB_PATH, OUTPUT_DIR

SITUATIONS = {
    "Short corner": "delivery_type = 'Short' AND has_shot = 0",
    "Inswinger, attack touches it first and shoots":
        "delivery_type = 'Inswinger' AND first_contact = 'attack' AND shots = 1",
    "Outswinger cleared, attack wins the second ball":
        "delivery_type = 'Outswinger' AND first_contact = 'defence' AND second_ball = 'attack'",
    "Cleared, defence wins the second ball":
        "first_contact = 'defence' AND second_ball = 'defence' AND counter_20s = 0",
    "Header duel won by the attack, then a second ball":
        "first_contact = 'attack' AND first_contact_contested = 1 AND second_ball <> 'nobody'",
    "Loose ball that nobody controls": "second_ball = 'nobody' AND first_contact = 'defence'",
    "Goal after more than one shot": "goals = 1 AND shots > 1",
    "Counter-attack": "counter_20s = 1 AND counter_10s = 0",
    "No first contact": "first_contact = 'none' AND delivery_type <> 'Direct shot'",
    "Corner hit straight at goal": "delivery_type = 'Direct shot'",
}


def describe(corner, events):
    """Return the text for one corner: our labels first, then the events."""
    lines = [
        f"{corner.attacking_team} corner v {corner.defending_team}, {corner.tournament}, "
        f"{corner.minute}:{corner.second:02d} on the match clock "
        f"(match {corner.match_id}, event {corner.event_index})",
        f"Taker: {corner.taker} | Delivery: {corner.delivery_type}",
        f"First contact: {corner.first_contact} ({corner.first_contact_player})"
        f" | Second ball: {corner.second_ball} ({corner.second_ball_player})",
        f"Shots: {corner.shots} | xG: {corner.xg:.3f} | Goals: {corner.goals}"
        f" | Counter in 10s: {bool(corner.counter_10s)}, in 20s: {bool(corner.counter_20s)}",
        f"Window ended: {corner.window_end}, after {corner.window_length:.1f}s",
        "",
        f"{'secs':>5}  {'team':<8}{'event':<38}{'player':<34}{'x':>5} {'y':>5}  notes",
    ]
    for e in events.itertuples():
        event = " / ".join(x for x in (e.event_type, e.sub_type, e.outcome) if x)
        notes = []
        if e.event_index == corner.first_index:
            notes.append("<- FIRST CONTACT")
        if e.event_index == corner.second_index:
            notes.append("<- SECOND BALL")
        if e.event_type == "Ball Recovery" and not e.is_control:
            notes.append("tried but failed to win the ball")
        if e.event_type == "Shot":
            notes.append(f"xG {e.shot_xg:.3f}")
        if e.seconds_after > 10:
            notes.append("(after 10s: counter-attacks only)")
        lines.append(f"{e.seconds_after:5.1f}  {'attack' if e.is_attack else 'defence':<8}"
                     f"{event:<38}{e.player or '':<34}{e.att_x:5.0f} {e.att_y:5.0f}  {' '.join(notes)}")
    if events.empty:
        lines.append("  (nobody touched the ball: the corner went straight out of play)")
    return "\n".join(line.rstrip() for line in lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    connection = sqlite3.connect(DB_PATH)
    parts = ["All positions use the attacking team's view: they attack towards x = 120, "
             "and halfway is x = 60.\n'Pressure' events are hidden because they are not touches."]
    for number, (title, condition) in enumerate(SITUATIONS.items(), start=1):
        options = pd.read_sql_query(f"""
            SELECT t.*, f.event_index AS first_index, s.event_index AS second_index
            FROM corner_table t
            LEFT JOIN first_contact f ON f.corner_id = t.corner_id
            LEFT JOIN second_ball s ON s.corner_id = t.corner_id
            WHERE {condition} ORDER BY t.corner_id""", connection)
        corner = options.sample(1, random_state=1).iloc[0]
        events = pd.read_sql_query("""
            SELECT * FROM corner_events
            WHERE corner_id = ? AND event_type <> 'Pressure' AND att_x IS NOT NULL
            ORDER BY event_index""", connection, params=(int(corner.corner_id),))
        parts.append(f"{'=' * 100}\n{number}. {title.upper()} "
                     f"(1 of {len(options)} like this)\n{describe(corner, events)}")
    connection.close()
    text = "\n\n".join(parts) + "\n"
    (OUTPUT_DIR / "stage2" / "ten_corners.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
