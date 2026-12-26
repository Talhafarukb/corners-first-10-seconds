"""Settings shared by every script."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "corners.db"
SQL_DIR = ROOT / "sql"
OUTPUT_DIR = ROOT / "outputs"

# A commit is a permanent snapshot of the StatsBomb repo.
# Using it means everyone who runs this project gets exactly the same data.
DATA_COMMIT = "4b73468fc5b0f1950f9f66fada70ad3a4f9327cb"
BASE_URL = f"https://raw.githubusercontent.com/statsbomb/open-data/{DATA_COMMIT}/data"

# (competition_id, season_id): (name in competitions.json, season, our label)
TOURNAMENTS = {
    (55, 282): ("UEFA Euro", "2024", "Euro 2024"),
    (223, 282): ("Copa America", "2024", "Copa America 2024"),
    (43, 106): ("FIFA World Cup", "2022", "World Cup 2022"),
}
