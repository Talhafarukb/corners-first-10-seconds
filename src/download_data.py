"""Step 1a: download a fixed version of the StatsBomb open data.

Data source: StatsBomb (https://github.com/statsbomb/open-data)
"""
import json
from concurrent.futures import ThreadPoolExecutor

import requests

from config import BASE_URL, DATA_COMMIT, RAW_DIR, TOURNAMENTS

# Each data version has its own folder, so two versions can never be mixed.
DATA_DIR = RAW_DIR / DATA_COMMIT


def download(relative_path):
    """Download one JSON file, unless we already have it. Return its content."""
    path = DATA_DIR / relative_path
    if not path.exists():
        response = requests.get(f"{BASE_URL}/{relative_path}", timeout=60)
        response.raise_for_status()
        response.json()  # stops here if the file is cut short or broken
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary name first, so a stopped run never leaves half a file
        temporary = path.with_suffix(".part")
        temporary.write_bytes(response.content)
        temporary.replace(path)
    return json.loads(path.read_text(encoding="utf-8"))


def check_tournament_ids(competitions):
    """Stop if an ID in config.py is not the men's tournament we think it is."""
    for (competition_id, season_id), (name, season, label) in TOURNAMENTS.items():
        found = [
            c for c in competitions
            if c["competition_id"] == competition_id and c["season_id"] == season_id
        ]
        if len(found) != 1:
            raise ValueError(f"{label}: expected 1 entry, found {len(found)}")
        actual = (found[0]["competition_name"], found[0]["season_name"],
                  found[0]["competition_gender"])
        if actual != (name, season, "male"):
            raise ValueError(f"{label}: competitions.json says {actual}")
        print(f"ID check OK: {label} = competition {competition_id}, season {season_id}")


def main():
    check_tournament_ids(download("competitions.json"))
    event_files = []
    for (competition_id, season_id), (_, _, label) in TOURNAMENTS.items():
        matches = download(f"matches/{competition_id}/{season_id}.json")
        event_files += [f"events/{m['match_id']}.json" for m in matches]
        print(f"{label}: {len(matches)} matches listed")
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(download, event_files))
    print(f"{len(event_files)} event files ready in {DATA_DIR}")


if __name__ == "__main__":
    main()
