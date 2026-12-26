"""Step 1b: turn the raw JSON files into two SQLite tables: matches and events.

Nothing is cleaned or removed here. Duplicates and gaps are kept on purpose,
so that the SQL checks in sql/01_data_checks.sql can find them.
"""
import json
import sqlite3
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from config import DB_PATH, TOURNAMENTS
from download_data import DATA_DIR


def read_json(relative_path):
    return json.loads((DATA_DIR / relative_path).read_text(encoding="utf-8"))


def name_of(item, key):
    """StatsBomb stores many fields as {"id": 1, "name": "Pass"}. Return the name."""
    value = item.get(key)
    return value["name"] if value else None


def seconds(timestamp):
    """'00:01:02.500' -> 62.5. The clock restarts at zero in every period."""
    hours, minutes, secs = timestamp.split(":")
    # Rounded to the millisecond StatsBomb gives us, to avoid tiny decimal errors
    return round(int(hours) * 3600 + int(minutes) * 60 + float(secs), 3)


def match_row(match, tournament):
    return {
        "match_id": match["match_id"],
        "tournament": tournament,
        "match_date": match["match_date"],
        "stage": name_of(match, "competition_stage"),
        "home_team": match["home_team"]["home_team_name"],
        "away_team": match["away_team"]["away_team_name"],
        "home_score": match["home_score"],
        "away_score": match["away_score"],
    }


def event_row(event, match_id):
    """Keep the fields this project needs, one flat row per event."""
    pass_ = event.get("pass", {})
    shot = event.get("shot", {})
    # Details such as outcome sit inside a block named after the event type,
    # for example "Goal Keeper" -> "goalkeeper", "Ball Receipt*" -> "ball_receipt"
    type_name = event["type"]["name"]
    block = {"Goal Keeper": "goalkeeper", "50/50": "50_50"}.get(
        type_name, type_name.lower().replace(" ", "_").replace("*", ""))
    details = event.get(block, {})
    x, y = (event.get("location") or [None, None])[:2]
    end_x, end_y = (details.get("end_location") or [None, None])[:2]
    return {
        "event_id": event["id"],
        "match_id": match_id,
        "event_index": event["index"],  # order of events within the match
        "period": event["period"],
        "period_seconds": seconds(event["timestamp"]),
        "minute": event["minute"],
        "second": event["second"],
        "duration": event.get("duration"),
        "event_type": type_name,
        "team": name_of(event, "team"),
        "player": name_of(event, "player"),
        "possession": event["possession"],
        "possession_team": name_of(event, "possession_team"),
        "play_pattern": name_of(event, "play_pattern"),
        "x": x,
        "y": y,
        "end_x": end_x,
        "end_y": end_y,
        "sub_type": name_of(details, "type"),      # e.g. Corner, Penalty, Punch
        "outcome": name_of(details, "outcome"),    # e.g. Incomplete, Goal, Won
        "body_part": name_of(details, "body_part"),
        "pass_height": name_of(pass_, "height"),
        "pass_length": pass_.get("length"),        # in StatsBomb units (yards)
        "pass_technique": name_of(pass_, "technique"),
        "pass_recipient": name_of(pass_, "recipient"),
        "shot_xg": shot.get("statsbomb_xg"),
        "is_out": int(event.get("out", False)),    # ball left the pitch
        "aerial_won": int(details.get("aerial_won", False)),  # won a header duel
        "recovery_failed": int(details.get("recovery_failure", False)),
        "penalty_foul": int(type_name == "Foul Committed" and details.get("penalty", False)),
        "related_events": json.dumps(event.get("related_events", [])),
    }


def match_events(match_id):
    return [event_row(event, match_id) for event in read_json(f"events/{match_id}.json")]


def main():
    matches = []
    for (competition_id, season_id), (_, _, label) in TOURNAMENTS.items():
        for match in read_json(f"matches/{competition_id}/{season_id}.json"):
            matches.append(match_row(match, label))

    # Read four files at a time. The results come back in the same order.
    with ProcessPoolExecutor(max_workers=4) as pool:
        per_match = pool.map(match_events, [m["match_id"] for m in matches], chunksize=8)
        events = [row for rows in per_match for row in rows]

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    pd.DataFrame(matches).to_sql("matches", connection, if_exists="replace", index=False)
    pd.DataFrame(events).to_sql("events", connection, if_exists="replace", index=False)
    connection.execute("CREATE INDEX idx_events_order ON events (match_id, event_index)")
    connection.execute("CREATE INDEX idx_events_type ON events (event_type, sub_type)")
    connection.commit()
    connection.close()
    print(f"Loaded {len(matches)} matches and {len(events):,} events into {DB_PATH.name}")


if __name__ == "__main__":
    main()
