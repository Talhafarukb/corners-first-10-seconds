"""Stage 4: how sure can we be? 95% intervals by resampling whole matches.

The idea (called a bootstrap):
1. Draw 147 matches at random from our 147, allowing repeats.
2. Work out the result again on that new set.
3. Do this 10,000 times. The middle 95% of the answers is the interval.

We draw whole matches, not single corners, because corners in the same match
share teams, tactics and referee, so they are not independent.

If the interval for a DIFFERENCE does not include 0, we call it "clear".
"""
import sqlite3
import sys

import numpy as np
import pandas as pd

from config import DB_PATH, OUTPUT_DIR

DRAWS = 10_000
SEED = 2024
TOO_SMALL = 50

IN_THE_AIR = ["Inswinger", "Outswinger", "Straight"]

# What we measure: column -> (label, unit). Everything is per 100 corners.
MEASURES = {
    "has_shot": "corners with a shot, %",
    "xg": "xG per 100 corners",
    "counter_20s": "counter-attack within 20s, %",
    "later_shot": "shot after the first contact, %",
    "shot_from_second_ball": "shot after the second ball, %",
    "has_shot_20s": "corners with a shot in 20s, %",
    "attack_first": "attack touches it first, %",
    "xg_20s": "xG per 100 corners in 20s",
}

# (name, column that defines the groups, group A, group B, measures). We test A minus B.
COMPARISONS = [
    ("delivery", "delivery_type", "Outswinger", "Inswinger",
     ["has_shot", "xg", "counter_20s", "has_shot_20s", "xg_20s", "attack_first"]),
    ("delivery", "delivery_type", "Short", "Inswinger",
     ["has_shot", "xg", "counter_20s", "has_shot_20s", "xg_20s"]),
    ("delivery", "delivery_type", "Short", "Outswinger",
     ["has_shot", "xg", "counter_20s", "has_shot_20s", "xg_20s"]),
    ("first contact", "first_contact", "attack", "defence",
     ["has_shot", "xg", "later_shot", "counter_20s"]),
    ("second ball", "second_ball", "attack", "defence",
     ["shot_from_second_ball", "counter_20s"]),
]


def draw_matches(number_of_matches, draws=DRAWS):
    """One row per draw. Each number says how often that match was picked."""
    rng = np.random.default_rng(SEED)
    return rng.multinomial(number_of_matches, np.full(number_of_matches, 1 / number_of_matches),
                           size=draws)


def resampled_rates(data, picks, matches, measure):
    """The average of `measure` (per 100 corners) in every draw."""
    totals = data.groupby("match_id")[measure].agg(["sum", "count"]).reindex(matches, fill_value=0)
    with np.errstate(invalid="ignore"):  # a tiny group can be empty in a draw
        return 100 * (picks @ totals["sum"].to_numpy()) / (picks @ totals["count"].to_numpy())


def interval(values):
    return np.nanpercentile(values, [2.5, 97.5])


def compare(data, column, group_a, group_b, measure, picks, matches):
    """Difference A minus B, with its 95% interval and a plain verdict."""
    a, b = data[data[column] == group_a], data[data[column] == group_b]
    result = {"measure": MEASURES[measure], "group_a": group_a, "group_b": group_b,
              "corners_a": len(a), "corners_b": len(b)}
    if min(len(a), len(b)) < TOO_SMALL:
        return {**result, "verdict": "too small"}
    low, high = interval(resampled_rates(a, picks, matches, measure)
                         - resampled_rates(b, picks, matches, measure))
    return {**result,
            "rate_a": 100 * a[measure].mean(), "rate_b": 100 * b[measure].mean(),
            "difference": 100 * (a[measure].mean() - b[measure].mean()),
            "low": low, "high": high,
            "verdict": "clear" if low > 0 or high < 0 else "not clear"}


def all_comparisons(data, picks, matches):
    rows = []
    for name, column, group_a, group_b, measures in COMPARISONS:
        # First contact and second ball use only corners in the air, as in stage 3
        subset = data if name == "delivery" else data[data.delivery_type.isin(IN_THE_AIR)]
        for measure in measures:
            rows.append({"comparison": name,
                         **compare(subset, column, group_a, group_b, measure, picks, matches)})
    return pd.DataFrame(rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    folder = OUTPUT_DIR / "stage4"
    folder.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    data = pd.read_sql_query("SELECT * FROM analysis", connection)
    matches = pd.read_sql_query("SELECT match_id FROM matches", connection).match_id.to_numpy()
    connection.close()
    data["score"] = np.select([data.goal_difference > 0, data.goal_difference < 0],
                              ["winning", "losing"], "drawing")
    data["attack_first"] = (data.first_contact == "attack").astype(int)
    picks = draw_matches(len(matches))

    def save(table, name):
        # Keep 4 decimals in the file: rounding a rounded number later can go wrong
        table.round(4).to_csv(folder / f"{name}.csv", index=False)
        print(f"\n=== {name} ===\n{table.round(2).to_string(index=False)}")

    # 1. The rate for each group, with its interval
    rows = []
    groups = [("delivery", "delivery_type", data, ["has_shot", "xg", "counter_20s"]),
              ("first contact", "first_contact", data[data.delivery_type.isin(IN_THE_AIR)],
               ["has_shot", "later_shot", "xg", "counter_20s"]),
              ("second ball", "second_ball", data[data.delivery_type.isin(IN_THE_AIR)],
               ["shot_from_second_ball", "counter_20s"])]
    for name, column, subset, measures in groups:
        for group, part in subset.groupby(column):
            for measure in measures:
                row = {"comparison": name, "group": group, "measure": MEASURES[measure],
                       "corners": len(part), "rate": 100 * part[measure].mean()}
                if len(part) < TOO_SMALL:
                    row["note"] = "too small"
                else:
                    row["low"], row["high"] = interval(
                        resampled_rates(part, picks, matches, measure))
                rows.append(row)
    save(pd.DataFrame(rows), "e1_rates_with_intervals")

    # 2. The differences
    save(all_comparisons(data, picks, matches), "e2_differences")

    # 3. The same differences inside each tournament and each score
    for column, name in [("tournament", "e3_differences_by_tournament"),
                         ("score", "e4_differences_by_score")]:
        parts = []
        for group, part in data.groupby(column):
            # Inside a tournament, draw only from that tournament's matches
            ids = np.sort(part.match_id.unique()) if column == "tournament" else matches
            table = all_comparisons(part, draw_matches(len(ids)), ids)
            table.insert(0, column, group)
            parts.append(table)
        save(pd.concat(parts), name)

    # 4. Does one team drive a delivery result? Remove each team in turn.
    rows = []
    for _, column, group_a, group_b, measures in COMPARISONS[:3]:
        for measure in measures[:3]:
            differences = {}
            for team in data.attacking_team.unique():
                rest = data[data.attacking_team != team]
                means = rest.groupby(column)[measure].mean()
                differences[team] = 100 * (means[group_a] - means[group_b])
            smallest = min(differences, key=differences.get)
            largest = max(differences, key=differences.get)
            rows.append({"measure": MEASURES[measure], "group_a": group_a, "group_b": group_b,
                         "lowest_difference": differences[smallest], "without_team_low": smallest,
                         "highest_difference": differences[largest], "without_team_high": largest})
    save(pd.DataFrame(rows), "e5_leave_one_team_out")


if __name__ == "__main__":
    main()
